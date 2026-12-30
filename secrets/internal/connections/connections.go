// Package connections keeps the services the agent can use, with their keys. Nothing here shows a key to the agent.
package connections

import (
	"crypto/rand"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"net"
	"net/http"
	"os"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"

	"novum/secrets/internal/files"
)

const usual = "Authorization" // the header that a secret can always go in

// ErrEnded says that a service does not renew a sign-in any more, so the user has to sign in again.
var ErrEnded = errors.New("the sign-in has ended")

// Mistake is something wrong with what was asked, in words for who asked it. Any other error is a problem of the store.
type Mistake string

func (m Mistake) Error() string { return string(m) }

// SignIn is what is needed to keep a sign-in alive.
type SignIn struct {
	TokenURL     string    `json:"token_url"`
	ClientID     string    `json:"client_id"`
	ClientSecret string    `json:"client_secret,omitempty"`
	Refresh      string    `json:"refresh,omitempty"`
	Expires      time.Time `json:"expires,omitzero"` // zero when the service did not say
}

// Connection is one service. The agent has Fake, and the service gets Key.
type Connection struct {
	Name   string   `json:"name"`
	Hosts  []string `json:"hosts"`            // each with its port. The key goes nowhere else
	Header string   `json:"header,omitempty"` // where the key can go too, besides Authorization
	Fake   string   `json:"fake"`
	Key    string   `json:"key"`
	SignIn *SignIn  `json:"sign_in,omitempty"` // nil for a key that does not change
}

// Shown is what the agent may know of a connection. It has no field that can hold a real key.
type Shown struct {
	Name   string   `json:"name"`
	Hosts  []string `json:"hosts"` // without the port if it is the usual one
	Header string   `json:"header"`
	Fake   string   `json:"fake"`
	SignIn bool     `json:"sign_in,omitempty"` // it renews itself, and is not a secret that the user typed
}

// Show gives what the agent may know of the connection.
func (c Connection) Show() Shown {
	shown := Shown{Name: c.Name, Hosts: slices.Clone(c.Hosts), Header: c.Header, Fake: c.Fake, SignIn: c.SignIn != nil}
	for i, h := range shown.Hosts {
		shown.Hosts[i] = strings.TrimSuffix(h, ":443")
	}
	if shown.Header == "" {
		shown.Header = usual
	}
	return shown
}

// Headers are where the key can go.
func (c Connection) Headers() []string {
	if c.Header == "" {
		return []string{usual}
	}
	return []string{usual, c.Header}
}

// Store is a file with the connections. Commands and the running server use the same file at the same time.
type Store struct {
	path string

	mu   sync.Mutex
	seen fs.FileInfo
	list []Connection
}

// Open uses the file at path. It is made when something is added.
func Open(path string) *Store {
	return &Store{path: path}
}

// List gives all connections. What it returns must not be changed.
func (s *Store) List() ([]Connection, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	info, err := os.Stat(s.path)
	if errors.Is(err, fs.ErrNotExist) {
		s.seen, s.list = nil, nil
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	// A change always makes a new file, so an equal one has not changed.
	if s.seen != nil && os.SameFile(s.seen, info) && s.seen.ModTime().Equal(info.ModTime()) {
		return s.list, nil
	}
	list, err := s.read()
	if err != nil {
		return nil, err
	}
	s.seen, s.list = info, list
	return list, nil
}

// Shown gives what the agent may know of all connections.
func (s *Store) Shown() ([]Shown, error) {
	list, err := s.List()
	shown := []Shown{}
	for _, c := range list {
		shown = append(shown, c.Show())
	}
	return shown, err
}

// For gives the connections that use a host. It has its port, as in Connection.Hosts.
func (s *Store) For(host string) ([]Connection, error) {
	list, err := s.List()
	var found []Connection
	for _, c := range list {
		if slices.Contains(c.Hosts, host) {
			found = append(found, c)
		}
	}
	return found, err
}

// Check says what is wrong with a new connection, before you are asked for its key.
func (s *Store) Check(c Connection) error {
	list, err := s.List()
	if err != nil {
		return err
	}
	if find(list, c.Name) >= 0 {
		return errTaken(c.Name)
	}
	_, err = tidy(c)
	return err
}

// Add saves a new connection and gives it a fake token.
func (s *Store) Add(c Connection) (Connection, error) {
	c, err := complete(c)
	if err != nil {
		return c, err
	}
	c.Fake = "novum-" + c.Name + "-" + rand.Text()
	return c, s.change(func(list []Connection) ([]Connection, error) {
		if find(list, c.Name) >= 0 {
			return nil, errTaken(c.Name)
		}
		return append(list, c), nil
	})
}

// Replace puts a new connection in the place of the one with its name. Only the fake token stays, so that what the agent made with it still works.
func (s *Store) Replace(c Connection) (Connection, error) {
	c, err := complete(c)
	if err != nil {
		return c, err
	}
	err = s.change(func(list []Connection) ([]Connection, error) {
		i := find(list, c.Name)
		if i < 0 {
			return nil, errNone(c.Name)
		}
		if list[i].SignIn != nil { // it may be renewed at this moment, which would undo this
			return nil, Mistake(c.Name + " is a sign-in. Remove it first")
		}
		c.Fake = list[i].Fake
		list[i] = c
		return list, nil
	})
	return c, err
}

// Remove forgets a connection and its key.
func (s *Store) Remove(name string) error {
	return s.change(func(list []Connection) ([]Connection, error) {
		i := find(list, name)
		if i < 0 {
			return nil, errNone(name)
		}
		return slices.Delete(list, i, i+1), nil
	})
}

// Renew saves a new key for a sign-in. It does nothing if the connection was removed or replaced in the meantime.
func (s *Store) Renew(renewed Connection) error {
	return s.change(func(list []Connection) ([]Connection, error) {
		for i, c := range list {
			if c.Fake == renewed.Fake {
				list[i] = renewed
			}
		}
		return list, nil
	})
}

func (s *Store) read() ([]Connection, error) {
	data, err := os.ReadFile(s.path)
	if errors.Is(err, fs.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var list []Connection
	if err := json.Unmarshal(data, &list); err != nil {
		return nil, fmt.Errorf("cannot read %s", s.path) // the reason could quote a key
	}
	return list, nil
}

// change lets one program at a time read the file, change it and put a new one in its place. What edit gets is its own, so it can change that.
func (s *Store) change(edit func([]Connection) ([]Connection, error)) error {
	lock, err := os.OpenFile(s.path+".lock", os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return err
	}
	defer lock.Close()
	if err := syscall.Flock(int(lock.Fd()), syscall.LOCK_EX); err != nil {
		return err
	}
	list, err := s.read()
	if err != nil {
		return err
	}
	if list, err = edit(list); err != nil {
		return err
	}
	data, err := json.MarshalIndent(list, "", "  ")
	if err != nil {
		return err
	}
	return files.Write(s.path, data, 0o600)
}

var (
	names   = regexp.MustCompile(`^[a-z0-9][a-z0-9-]*$`)
	hosts   = regexp.MustCompile(`^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$`)
	headers = regexp.MustCompile(`^[A-Za-z0-9_-]*$`)
	control = regexp.MustCompile(`[\x00-\x08\x0a-\x1f\x7f]`)
)

// find gives the place of a connection in the list, or -1.
func find(list []Connection, name string) int {
	return slices.IndexFunc(list, func(c Connection) bool { return c.Name == name })
}

func errTaken(name string) error {
	return Mistake("there is already a secret called " + name + ". Replace it, or remove it first")
}

func errNone(name string) error {
	return Mistake("there is no secret called " + name)
}

// complete is tidy for a connection that has its key. The key can be any text that can be sent in a header. Spaces and line breaks around it come from
// copying it, so they are left out.
func complete(c Connection) (Connection, error) {
	c, err := tidy(c)
	if err != nil {
		return c, err
	}
	c.Key = strings.TrimSpace(c.Key)
	switch {
	case c.Key == "":
		return c, Mistake("the secret is empty")
	case control.MatchString(c.Key):
		return c, Mistake("the secret has a line break or another control character in it, and that cannot be sent")
	case !utf8.ValidString(c.Key):
		return c, Mistake("the secret is not text in UTF-8")
	}
	return c, nil
}

// tidy gives a new connection in the form that it is saved in, or says what is wrong with it.
func tidy(c Connection) (Connection, error) {
	if !names.MatchString(c.Name) {
		return c, Mistake("a name has only small letters, digits and dashes")
	}
	if len(c.Hosts) == 0 {
		return c, Mistake("say which hosts the secret is for, such as api.github.com")
	}
	var each []string
	for _, h := range c.Hosts {
		host, port, err := net.SplitHostPort(h)
		if err != nil {
			host, port = h, "443"
		}
		host = strings.ToLower(host)
		number, err := strconv.ParseUint(port, 10, 16)
		if err != nil || number == 0 || !hosts.MatchString(host) {
			return c, Mistake(fmt.Sprintf("%q is not a host. Give only its name, such as api.github.com", h))
		}
		if h = net.JoinHostPort(host, strconv.FormatUint(number, 10)); !slices.Contains(each, h) {
			each = append(each, h)
		}
	}
	c.Hosts = each
	if !headers.MatchString(c.Header) {
		return c, Mistake(fmt.Sprintf("%q is not the name of a header", c.Header))
	}
	if http.CanonicalHeaderKey(c.Header) == usual {
		c.Header = "" // it goes there anyway
	}
	return c, nil
}
