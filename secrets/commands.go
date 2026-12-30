package main

import (
	"bufio"
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"
	"time"

	"golang.org/x/sys/unix"
	"golang.org/x/term"

	"novum/secrets/internal/connections"
	"novum/secrets/internal/signin"
)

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

// commands is what you can do in a terminal, while the server runs. It asks questions there, or reads the answers from another program, one on each line.
type commands struct {
	store     *connections.Store
	signIns   *signin.SignIns
	returnURL string // where the browser goes after a sign-in
	listen    string // the same place, in this container
	in        *bufio.Reader
}

func (c *commands) run(command string, args []string) error {
	switch command {
	case "add":
		return c.add(args)
	case "login":
		return c.login(args)
	case "list":
		return c.list()
	case "remove":
		return c.remove(args)
	}
	fmt.Printf(help, c.returnURL)
	return nil
}

func (c *commands) add(args []string) error {
	flags := flag.NewFlagSet("add", flag.ExitOnError)
	header := flags.String("header", "", "another header for the secret")
	flags.Parse(args)
	asked, err := c.target(flags, *header)
	if err != nil {
		return err
	}
	asked.Key, err = c.hidden("The secret for " + asked.Name + ": ")
	if err != nil {
		return err
	}
	more, err := c.rest()
	if err != nil {
		return err
	}
	asked.Key += "\n" + more // so that a secret of many lines is refused, and not cut without a word
	return c.save(asked)
}

func (c *commands) login(args []string) error {
	flags := flag.NewFlagSet("login", flag.ExitOnError)
	auth := flags.String("auth", "", "the page where you sign in")
	token := flags.String("token", "", "where the service gives keys")
	scope := flags.String("scope", "", "what to ask for, with spaces between")
	flags.Parse(args)
	asked, err := c.target(flags, "")
	if err != nil {
		return err
	}
	id, err := c.line("The client ID of your app: ")
	if err != nil {
		return err
	}
	secret, err := c.hidden("Its client secret, or nothing if it has none: ")
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Minute)
	defer cancel()
	asked.Key, asked.SignIn, err = c.signIns.Ask(ctx, signin.Request{AuthURL: *auth, TokenURL: *token, ClientID: id, ClientSecret: secret, Scope: *scope, ReturnURL: c.returnURL},
		c.listen, func(link string) { fmt.Printf("Open this and sign in:\n\n%s\n\n", link) })
	if err != nil {
		return err
	}
	if asked.SignIn.Refresh == "" && !asked.SignIn.Expires.IsZero() {
		fmt.Printf("This sign-in cannot be renewed. It ends at %s.\n", asked.SignIn.Expires.Format(time.DateTime))
	}
	return c.save(asked)
}

func (c *commands) save(asked connections.Connection) error {
	saved, err := c.store.Add(asked)
	if err != nil {
		return err
	}
	fmt.Printf("Saved. The agent can use %s now, with this fake token:\n\n%s\n", saved.Name, saved.Fake)
	return nil
}

func (c *commands) list() error {
	all, err := c.store.Shown()
	if err != nil {
		return err
	}
	if len(all) == 0 {
		fmt.Println("There are no secrets yet.")
	}
	for _, s := range all {
		kind := "secret"
		if s.SignIn {
			kind = "sign-in"
		}
		fmt.Printf("%s  %s  %s\n    %s\n", s.Name, kind, strings.Join(s.Hosts, " "), s.Fake)
	}
	return nil
}

func (c *commands) remove(args []string) error {
	if len(args) != 1 {
		return errors.New("say which one: remove NAME")
	}
	if err := c.store.Remove(args[0]); err != nil {
		return err
	}
	fmt.Println("Removed. It still works at the service until you end it there.")
	return nil
}

// target gives the connection that was asked for, still without its key.
func (c *commands) target(flags *flag.FlagSet, header string) (connections.Connection, error) {
	if flags.NArg() < 2 {
		return connections.Connection{}, errors.New("give a name and at least one host, such as: github api.github.com")
	}
	asked := connections.Connection{Name: flags.Arg(0), Hosts: flags.Args()[1:], Header: header}
	return asked, c.store.Check(asked)
}

func (c *commands) line(question string) (string, error) {
	fmt.Print(question)
	text, err := c.in.ReadString('\n')
	if err != nil && !errors.Is(err, io.EOF) {
		return "", err
	}
	return strings.TrimSpace(text), nil
}

// hidden is line for what nobody may see on the screen.
func (c *commands) hidden(question string) (string, error) {
	in := int(os.Stdin.Fd())
	if !term.IsTerminal(in) {
		return c.line(question)
	}
	before, err := unix.IoctlGetTermios(in, unix.TCGETS)
	if err != nil {
		return "", err
	}
	quiet := *before
	quiet.Lflag &^= unix.ECHO
	if err := unix.IoctlSetTermios(in, unix.TCSETS, &quiet); err != nil { // before the question, because what is pasted at once would still be shown
		return "", err
	}
	defer unix.IoctlSetTermios(in, unix.TCSETS, before)
	fmt.Print(question)
	text, err := term.ReadPassword(in)
	fmt.Println()
	return strings.TrimSpace(string(text)), err
}

// rest gives what comes after the last answer: all that another program sends, or more lines that a person pasted in the terminal.
func (c *commands) rest() (string, error) {
	in := int(os.Stdin.Fd())
	if !term.IsTerminal(in) {
		text, err := io.ReadAll(c.in)
		return string(text), err
	}
	before, err := term.MakeRaw(in) // or a last line without an end would not be there yet
	if err != nil {
		return "", err
	}
	defer term.Restore(in, before)
	var text []byte
	for part := make([]byte, 4096); ; {
		if n, err := unix.Poll([]unix.PollFd{{Fd: int32(in), Events: unix.POLLIN}}, 100); n == 0 || err != nil { // nothing more was pasted
			return string(text), nil
		}
		n, err := os.Stdin.Read(part)
		if n == 0 || err != nil {
			return string(text), nil
		}
		text = append(text, part[:n]...)
	}
}
