// Package forward passes the agent's traffic on. It opens only what goes to a service with a saved key.
package forward

import (
	"bytes"
	"context"
	"crypto/tls"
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
	switch {
	case r.Method == http.MethodConnect:
		p.connect(w, r)
	case r.Method == http.MethodGet && r.Host == p.self && r.URL.Path == "/secrets": // the right name shows that it is not a website that made its own name point here
		p.show(w)
	default:
		http.Error(w, "This proxy is only for https. Connect to http addresses directly.", http.StatusBadRequest)
	}
}

// show lists the connections with their fake tokens.
func (p *Proxy) show(w http.ResponseWriter) {
	shown, err := p.store.Shown()
	if err != nil {
		p.unreadable(w, err)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(shown)
}

// connect opens the connection to a host with a saved key, and passes any other on as it is.
func (p *Proxy) connect(w http.ResponseWriter, r *http.Request) {
	host := strings.ToLower(r.Host)
	found, err := p.store.For(host)
	if err != nil {
		p.unreadable(w, err)
		return
	}
	if len(found) > 0 {
		if in, first, err := accept(w); err == nil {
			p.opened <- &conn{Conn: in, target: host, first: first}
		}
		return
	}
	out, err := p.dial.DialContext(r.Context(), "tcp", host)
	if err != nil {
		http.Error(w, fmt.Sprintf("Cannot connect to %s: %v", host, err), http.StatusBadGateway)
		return
	}
	in, first, err := accept(w)
	if err != nil {
		out.Close()
		return
	}
	tunnel(in, out, first)
}

// accept tells the program that it is connected. It gives the connection, and what the program sent already, without waiting for that answer.
func accept(w http.ResponseWriter) (net.Conn, []byte, error) {
	in, early, err := http.NewResponseController(w).Hijack()
	if err != nil {
		return nil, nil, err
	}
	in.SetDeadline(time.Time{})
	first, _ := early.Reader.Peek(early.Reader.Buffered())
	first = bytes.Clone(first)
	if _, err := io.WriteString(in, "HTTP/1.1 200 Connection established\r\n\r\n"); err != nil {
		in.Close()
		return nil, nil, err
	}
	return in, first, nil
}

// unreadable answers when the store does not work.
func (p *Proxy) unreadable(w http.ResponseWriter, err error) {
	p.log.Print(err)
	http.Error(w, "The saved secrets cannot be read.", http.StatusInternalServerError)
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
