// Secrets holds what the agent may use but never see. The agent has a fake token for each. All that the agent sends goes through
// here, as a proxy, and when a fake token is on its way to the service it belongs to, the real one is put in its place.
//
// This file reads the settings and connects the packages in internal/. They read no settings themselves. What you do in a terminal is in commands.go.
package main

import (
	"bufio"
	"context"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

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
	look      = "/ui/novum.css"  // of novum's page, so that the window looks the same. The agent cannot change it either
)

func main() {
	command, rest := "help", []string(nil)
	if len(os.Args) > 1 {
		command, rest = os.Args[1], os.Args[2:]
	}
	store := connections.Open(saved)
	client := &http.Client{Timeout: 30 * time.Second, // a key must not follow a redirect to another address
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	signIns := signin.New(store, client)

	var err error
	if command == "serve" {
		err = serve(store, signIns)
	} else {
		c := &commands{store: store, signIns: signIns, returnURL: os.Getenv("RETURN_URL"), listen: returns, in: bufio.NewReader(os.Stdin)}
		err = c.run(command, rest)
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
		{Addr: window, Handler: page.New(store, look, logger)},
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
