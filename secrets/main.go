// Secrets holds what the agent may use but never see. The agent has a fake token for each. All that the agent sends goes through
// here, as a proxy, and when a fake token is on its way to the service it belongs to, the real one is put in its place.
//
// This file reads the settings and connects the packages in internal/. They read no settings themselves.
package main

import (
	"bufio"
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	"golang.org/x/term"

	"novum/secrets/internal/certs"
	"novum/secrets/internal/connections"
	"novum/secrets/internal/forward"
	"novum/secrets/internal/page"
	"novum/secrets/internal/signin"
)

const (
	saved     = "/data/connections.json"
	authority = "/data/authority.pem"
	public    = "/public/certificate.pem" // the agent's computer can read this one
	port      = ":8080"
	self      = "secrets" + port // its address in compose.yaml
	returns   = ":4110"          // open only while you sign in
	window    = ":4111"          // the Secrets window of novum
	core      = "/core/"         // of novum. The agent cannot change it either
)

// What the Secrets window is made of.
var files = map[string]string{
	"/{$}": core + "secrets/index.html", "/secrets.js": core + "secrets/secrets.js", "/secrets.css": core + "secrets/secrets.css",
	"/novum.css": core + "novum.css",
}

const help = `This holds secrets for the agent. The agent gets a list with a fake token for each.

  add [--header NAME] NAME HOST...
      Save a secret, such as a key or a password. It works only for these hosts. Most services take it in the Authorization header.
      --header names another one, such as X-Api-Key.
        add github api.github.com github.com uploads.github.com

  login --auth URL --token URL [--scope SCOPES] NAME HOST...
      Sign in to a service with OAuth. Make an app at the service first. Its return address is
        %s
      It asks for the app's client ID and secret.

  list
      Show the connections and their fake tokens.

  remove NAME
      Forget a connection and its secret.
`

func main() {
	command, rest := "help", []string(nil)
	if len(os.Args) > 1 {
		command, rest = os.Args[1], os.Args[2:]
	}
	store := connections.Open(saved)
	client := &http.Client{Timeout: 30 * time.Second, // a key must not follow a redirect to another address
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	signIns := signin.New(store, client)
	returnURL := os.Getenv("RETURN_URL")
	ask := &asker{in: bufio.NewReader(os.Stdin)}

	var err error
	switch command {
	case "serve":
		err = serve(store, signIns)
	case "add":
		err = add(store, ask, rest)
	case "login":
		err = login(store, signIns, ask, returnURL, rest)
	case "list":
		err = list(store)
	case "remove":
		err = remove(store, rest)
	default:
		fmt.Printf(help, returnURL)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func serve(store *connections.Store, signIns *signin.SignIns) error {
	certificates, err := certs.Open(authority, public)
	if err != nil {
		return err
	}
	logger := log.New(os.Stdout, "", log.LstdFlags)
	logger.Print("secrets is on port ", port[1:])
	servers := []*http.Server{
		{Addr: port, Handler: forward.New(self, store, signIns, certificates, logger)},
		{Addr: window, Handler: page.New(store, files, logger)},
	}
	stop, done := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer done()
	ended := make(chan error, len(servers))
	for _, s := range servers {
		s.ReadHeaderTimeout, s.ErrorLog = 30*time.Second, logger
		defer s.Close()
		go func() { ended <- s.ListenAndServe() }()
	}
	select {
	case <-stop.Done():
		return nil
	case err := <-ended: // it needs both
		return err
	}
}

func add(store *connections.Store, ask *asker, args []string) error {
	flags := flag.NewFlagSet("add", flag.ExitOnError)
	header := flags.String("header", "", "another header for the secret")
	flags.Parse(args)
	c, err := target(store, flags, *header)
	if err != nil {
		return err
	}
	c.Key, err = ask.hidden("The secret for " + c.Name + ": ")
	if err != nil {
		return err
	}
	return save(store, c)
}

func login(store *connections.Store, signIns *signin.SignIns, ask *asker, returnURL string, args []string) error {
	flags := flag.NewFlagSet("login", flag.ExitOnError)
	auth := flags.String("auth", "", "the page where you sign in")
	token := flags.String("token", "", "where the service gives keys")
	scope := flags.String("scope", "", "what to ask for, with spaces between")
	flags.Parse(args)
	c, err := target(store, flags, "")
	if err != nil {
		return err
	}
	id, err := ask.line("The client ID of your app: ")
	if err != nil {
		return err
	}
	secret, err := ask.hidden("Its client secret, or nothing if it has none: ")
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Minute)
	defer cancel()
	c.Key, c.SignIn, err = signIns.Ask(ctx, signin.Request{AuthURL: *auth, TokenURL: *token, ClientID: id, ClientSecret: secret, Scope: *scope, ReturnURL: returnURL},
		returns, func(link string) { fmt.Printf("Open this and sign in:\n\n%s\n\n", link) })
	if err != nil {
		return err
	}
	if c.SignIn.Refresh == "" && !c.SignIn.Expires.IsZero() {
		fmt.Printf("This sign-in cannot be renewed. It ends at %s.\n", c.SignIn.Expires.Format(time.DateTime))
	}
	return save(store, c)
}

func save(store *connections.Store, c connections.Connection) error {
	c, err := store.Add(c)
	if err != nil {
		return err
	}
	fmt.Printf("Saved. The agent can use %s now, with this fake token:\n\n%s\n", c.Name, c.Fake)
	return nil
}

func list(store *connections.Store) error {
	all, err := store.List()
	if err != nil {
		return err
	}
	if len(all) == 0 {
		fmt.Println("There are no secrets yet.")
	}
	for _, c := range all {
		kind := "secret"
		if c.SignIn != nil {
			kind = "sign-in"
		}
		shown := c.Show()
		fmt.Printf("%s  %s  %s\n    %s\n", shown.Name, kind, strings.Join(shown.Hosts, " "), shown.Fake)
	}
	return nil
}

func remove(store *connections.Store, args []string) error {
	if len(args) != 1 {
		return errors.New("say which one: remove NAME")
	}
	if err := store.Remove(args[0]); err != nil {
		return err
	}
	fmt.Println("Removed. It still works at the service until you end it there.")
	return nil
}

func target(store *connections.Store, flags *flag.FlagSet, header string) (connections.Connection, error) {
	if flags.NArg() < 2 {
		return connections.Connection{}, errors.New("give a name and at least one host, such as: github api.github.com")
	}
	c := connections.Connection{Name: flags.Arg(0), Hosts: flags.Args()[1:], Header: header}
	return c, store.Check(c)
}

// asker asks questions in the terminal, or reads the answers from another program, one on each line.
type asker struct{ in *bufio.Reader }

func (a *asker) line(question string) (string, error) {
	fmt.Print(question)
	text, err := a.in.ReadString('\n')
	if err != nil && !errors.Is(err, io.EOF) {
		return "", err
	}
	return strings.TrimSpace(text), nil
}

func (a *asker) hidden(question string) (string, error) {
	in := int(os.Stdin.Fd())
	if !term.IsTerminal(in) {
		return a.line(question)
	}
	fmt.Print(question)
	text, err := term.ReadPassword(in)
	fmt.Println()
	return strings.TrimSpace(string(text)), err
}
