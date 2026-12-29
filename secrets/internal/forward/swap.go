package forward

import (
	"encoding/base64"
	"errors"
	"fmt"
	"net/http"
	"strings"

	"novum/secrets/internal/connections"
)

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
			p.unreadable(w, err)
			return
		}
		for _, c := range found {
			places := find(r.Header, c)
			if len(places) == 0 {
				continue
			}
			if r.Method == http.MethodTrace {
				http.Error(w, "TRACE sends a secret back, so it is not allowed.", http.StatusMethodNotAllowed)
				return
			}
			key, err := p.keys.Key(r.Context(), c)
			if err != nil {
				p.log.Printf("%s: %v", c.Name, err)
				why := "The sign-in for %s cannot be renewed now. Try again later."
				if errors.Is(err, connections.ErrEnded) {
					why = "The sign-in for %s has ended. Ask the user to sign in again."
				}
				http.Error(w, fmt.Sprintf(why, c.Name), http.StatusBadGateway)
				return
			}
			for _, put := range places {
				put(key)
			}
		}
		next.ServeHTTP(w, r)
	})
}

// find gives each place where the agent wrote the fake token of a connection, as a function that puts the key there.
func find(header http.Header, c connections.Connection) []func(key string) {
	var places []func(string)
	for _, name := range c.Headers() {
		values := header.Values(name)
		for i, value := range values {
			if with, ok := match(value, c.Fake); ok {
				places = append(places, func(key string) { values[i] = with(key) })
			}
		}
	}
	return places
}

// match looks for the fake token in a header: alone, after a word such as Bearer, or as the name or password of a Basic login. It gives the header
// with a key in its place.
func match(value, fake string) (with func(key string) string, ok bool) {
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
		name, password := name, password
		if name == fake {
			name = key
		}
		if password == fake {
			password = key
		}
		return kind + " " + base64.StdEncoding.EncodeToString([]byte(name+":"+password))
	}, true
}
