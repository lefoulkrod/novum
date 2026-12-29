// Package forward passes the agent's traffic on. It opens only what goes to a service with a saved key.
package forward

import (
	"bytes"
	"context"
	"crypto/tls"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"strings"
	"syscall"
	"time"

	"novum/secrets/internal/certs"
	"novum/secrets/internal/connections"
)

// Keys gives the key of a connection.
type Keys interface {
	Key(context.Context, connections.Connection) (string, error)
}

// Proxy is the handler for the agent's proxy setting.
type Proxy struct {
	self  string
	store *connections.Store
	keys  Keys
	log   *log.Logger

	dial   *net.Dialer
	opened chan net.Conn
	inside *http.Server
}

// New gives a proxy. self is its own address, as the agent's computer knows it. It writes problems to log, never a key.
func New(self string, store *connections.Store, keys Keys, authority *certs.Authority, log *log.Logger) *Proxy {
	p := &Proxy{self: self, store: store, keys: keys, log: log, opened: make(chan net.Conn),
		dial: &net.Dialer{Timeout: 15 * time.Second, Control: notItself}}
	pass := &httputil.ReverseProxy{
		Rewrite:       func(r *httputil.ProxyRequest) { r.Out.URL.RawQuery = r.In.URL.RawQuery },
		FlushInterval: -1, // send each part as it comes
		ErrorHandler:  p.failed,
		ErrorLog:      log,
		Transport: &http.Transport{
			DialContext: p.dial.DialContext, ForceAttemptHTTP2: true, DisableCompression: true,
			TLSHandshakeTimeout: 15 * time.Second, ExpectContinueTimeout: time.Second,
			MaxIdleConnsPerHost: 64, IdleConnTimeout: 90 * time.Second,
		},
	}
	p.inside = &http.Server{
		Handler:           p.swap(pass),
		ReadHeaderTimeout: 30 * time.Second, IdleTimeout: 5 * time.Minute,
		ErrorLog: log,
		ConnContext: func(ctx context.Context, c net.Conn) context.Context {
			return context.WithValue(ctx, targetKey{}, target(c))
		},
		TLSConfig: &tls.Config{GetCertificate: func(hello *tls.ClientHelloInfo) (*tls.Certificate, error) {
			host, _, err := net.SplitHostPort(target(hello.Conn))
			if err != nil {
				return nil, err
			}
			return authority.For(host)
		}},
	}
	go p.inside.ServeTLS(&listener{p.opened}, "", "")
	return p
}

// ServeHTTP answers a program that asks to be connected to a host, or for the list of fake tokens.
func (p *Proxy) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	// The right name shows that it is not a website that made its own name point here.
	if r.Method == http.MethodGet && r.Host == p.self && r.URL.Path == "/secrets" {
		p.show(w)
		return
	}
	if r.Method != http.MethodConnect {
		http.Error(w, "This proxy is only for https. Connect to http addresses directly.", http.StatusBadRequest)
		return
	}
	host := strings.ToLower(r.Host)
	found, err := p.store.For(host)
	if err != nil {
		p.log.Print(err)
		http.Error(w, "The saved secrets cannot be read.", http.StatusInternalServerError)
		return
	}
	var out net.Conn
	if len(found) == 0 {
		if out, err = p.dial.DialContext(r.Context(), "tcp", host); err != nil {
			http.Error(w, fmt.Sprintf("Cannot connect to %s: %v", host, err), http.StatusBadGateway)
			return
		}
	}
	in, early, err := http.NewResponseController(w).Hijack()
	if err != nil {
		p.log.Print(err)
		if out != nil {
			out.Close()
		}
		return
	}
	in.SetDeadline(time.Time{})
	first, _ := early.Reader.Peek(early.Reader.Buffered()) // what the program sent without waiting for the answer
	first = bytes.Clone(first)
	if _, err := io.WriteString(in, "HTTP/1.1 200 Connection established\r\n\r\n"); err != nil {
		in.Close()
		if out != nil {
			out.Close()
		}
		return
	}
	if out == nil {
		p.opened <- &conn{Conn: in, target: host, first: first}
		return
	}
	tunnel(in, out, first)
}

// show lists the connections with their fake tokens.
func (p *Proxy) show(w http.ResponseWriter) {
	list, err := p.store.List()
	if err != nil {
		p.log.Print(err)
		http.Error(w, "The saved secrets cannot be read.", http.StatusInternalServerError)
		return
	}
	shown := []connections.Shown{}
	for _, c := range list {
		shown = append(shown, c.Show())
	}
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(shown)
}

// swap puts the real key where the agent wrote the fake one.
func (p *Proxy) swap(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		host, _ := r.Context().Value(targetKey{}).(string)
		// One server can hold the sites of many people, and picks one by this name. It has to be the one the key is for.
		if strings.ToLower(r.Host) != host && strings.ToLower(r.Host)+":443" != host {
			http.Error(w, fmt.Sprintf("You connected to %s but asked for %s.", host, r.Host), http.StatusMisdirectedRequest)
			return
		}
		r.URL.Scheme, r.URL.Host = "https", host
		found, err := p.store.For(host)
		if err != nil {
			p.log.Print(err)
			http.Error(w, "The saved secrets cannot be read.", http.StatusInternalServerError)
			return
		}
		for _, c := range found {
			for _, name := range []string{"Authorization", c.Header} {
				for i, value := range r.Header.Values(name) {
					put, ok := place(value, c.Fake)
					if !ok {
						continue
					}
					if r.Method == http.MethodTrace {
						http.Error(w, "TRACE sends a secret back, so it is not allowed.", http.StatusMethodNotAllowed)
						return
					}
					key, err := p.keys.Key(r.Context(), c)
					if err != nil {
						p.log.Printf("%s: %v", c.Name, err)
						http.Error(w, fmt.Sprintf("The sign-in for %s has ended. Ask the user to sign in again.", c.Name), http.StatusBadGateway)
						return
					}
					r.Header.Values(name)[i] = put(key)
				}
			}
		}
		next.ServeHTTP(w, r)
	})
}

// place finds the fake token in a header: alone, after a word such as Bearer, or as the name or password of a Basic login.
func place(value, fake string) (func(key string) string, bool) {
	kind, token, two := strings.Cut(value, " ")
	switch {
	case value == fake:
		return func(key string) string { return key }, true
	case !two:
		return nil, false
	case token == fake:
		return func(key string) string { return kind + " " + key }, true
	case !strings.EqualFold(kind, "Basic"):
		return nil, false
	}
	login, err := base64.StdEncoding.DecodeString(token)
	name, password, _ := strings.Cut(string(login), ":")
	if err != nil || (name != fake && password != fake) {
		return nil, false
	}
	return func(key string) string {
		if name == fake {
			name = key
		}
		if password == fake {
			password = key
		}
		return kind + " " + base64.StdEncoding.EncodeToString([]byte(name+":"+password))
	}, true
}

func (p *Proxy) failed(w http.ResponseWriter, r *http.Request, err error) {
	if !errors.Is(err, context.Canceled) {
		p.log.Printf("%s: %v", r.URL.Host, err)
	}
	http.Error(w, fmt.Sprintf("The secrets container cannot reach %s.", r.URL.Host), http.StatusBadGateway)
}

// notItself keeps the agent from reaching what only the proxy's own container can reach.
func notItself(_, address string, _ syscall.RawConn) error {
	host, _, err := net.SplitHostPort(address)
	if ip := net.ParseIP(host); err != nil || ip == nil || ip.IsLoopback() || ip.IsUnspecified() {
		return errors.New("this address is the proxy itself")
	}
	return nil
}
