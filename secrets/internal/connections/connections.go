// Package connections keeps the services the agent can use, with their keys. Nothing here shows a key to the agent.
package connections

import (
	"crypto/rand"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"net"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"sync"
	"syscall"
	"time"
)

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
	Header string   `json:"header,omitempty"` // where the key goes besides Authorization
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
		shown.Header = "Authorization"
	}
	return shown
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
	if taken(list, c.Name) {
		return errTaken(c.Name)
	}
	return check(&c)
}

// Add saves a new connection and gives it a fake token.
func (s *Store) Add(c Connection) (Connection, error) {
	if err := complete(&c); err != nil {
		return c, err
	}
	c.Fake = "novum-" + c.Name + "-" + rand.Text()
	return c, s.change(func(list []Connection) ([]Connection, error) {
		if taken(list, c.Name) {
			return nil, errTaken(c.Name)
		}
		return append(list, c), nil
	})
}

// Replace puts a new connection in the place of the one with its name. Only the fake token stays, so that what the agent made with it still works.
func (s *Store) Replace(c Connection) (Connection, error) {
	if err := complete(&c); err != nil {
		return c, err
	}
	err := s.change(func(list []Connection) ([]Connection, error) {
		i := slices.IndexFunc(list, func(old Connection) bool { return old.Name == c.Name })
		if i < 0 {
			return nil, fmt.Errorf("there is no secret called %s", c.Name)
		}
		if list[i].SignIn != nil { // it may be renewed at this moment, which would undo this
			return nil, fmt.Errorf("%s is a sign-in. Remove it first", c.Name)
		}
		c.Fake = list[i].Fake
		list = slices.Clone(list)
		list[i] = c
		return list, nil
	})
	return c, err
}

// Remove forgets a connection and its key.
func (s *Store) Remove(name string) error {
	return s.change(func(list []Connection) ([]Connection, error) {
		left := slices.DeleteFunc(slices.Clone(list), func(c Connection) bool { return c.Name == name })
		if len(left) == len(list) {
			return nil, fmt.Errorf("there is no secret called %s", name)
		}
		return left, nil
	})
}

// Renew saves a new key for a sign-in. It does nothing if the connection was removed or replaced in the meantime.
func (s *Store) Renew(renewed Connection) error {
	return s.change(func(list []Connection) ([]Connection, error) {
		list = slices.Clone(list)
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

// change lets one program at a time read the file, change it and put a new one in its place.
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
	next, err := os.CreateTemp(filepath.Dir(s.path), "new-*") // only this user can read it
	if err != nil {
		return err
	}
	defer os.Remove(next.Name())
	_, err = next.Write(data)
	if err = errors.Join(err, next.Sync(), next.Close()); err != nil {
		return err
	}
	return os.Rename(next.Name(), s.path)
}

var (
	names   = regexp.MustCompile(`^[a-z0-9][a-z0-9-]*$`)
	ports   = regexp.MustCompile(`^[0-9]{1,5}$`)
	hosts   = regexp.MustCompile(`^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$`)
	headers = regexp.MustCompile(`^[A-Za-z0-9-]*$`)
	visible = regexp.MustCompile(`^[\x21-\x7e]+$`)
)

func taken(list []Connection, name string) bool {
	return slices.ContainsFunc(list, func(c Connection) bool { return c.Name == name })
}

func errTaken(name string) error {
	return fmt.Errorf("there is already a secret called %s. Replace it, or remove it first", name)
}

func complete(c *Connection) error {
	if err := check(c); err != nil {
		return err
	}
	if !visible.MatchString(c.Key) {
		return errors.New("the secret is empty, or has a space or another character in it that it cannot have")
	}
	return nil
}

func check(c *Connection) error {
	if !names.MatchString(c.Name) {
		return errors.New("a name has only small letters, digits and dashes")
	}
	if len(c.Hosts) == 0 {
		return errors.New("say which hosts the secret is for, such as api.github.com")
	}
	c.Hosts = slices.Clone(c.Hosts)
	for i, h := range c.Hosts {
		host, port, err := net.SplitHostPort(h)
		if err != nil {
			host, port = h, "443"
		}
		host = strings.ToLower(host)
		if !hosts.MatchString(host) || !ports.MatchString(port) {
			return fmt.Errorf("%q is not a host. Give only its name, such as api.github.com", h)
		}
		c.Hosts[i] = net.JoinHostPort(host, port)
	}
	if !headers.MatchString(c.Header) {
		return fmt.Errorf("%q is not the name of a header", c.Header)
	}
	return nil
}
