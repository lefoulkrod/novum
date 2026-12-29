// Package signin signs you in to a service with OAuth, and keeps the sign-in alive.
package signin

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"

	"novum/secrets/internal/connections"
)

// errRefused is a service that understood what it was asked, and said no.
var errRefused = errors.New("the service said no")

const early = 2 * time.Minute // how long before its end a key is renewed

// SignIns gets keys from services, and saves the renewed ones in a store.
type SignIns struct {
	store  *connections.Store
	client *http.Client

	mu   sync.Mutex
	busy map[string]*sync.Mutex // one renewal at a time for each connection
}

// New uses client to talk to the services.
func New(store *connections.Store, client *http.Client) *SignIns {
	return &SignIns{store: store, client: client, busy: map[string]*sync.Mutex{}}
}

// Request is what a service needs to know to sign you in.
type Request struct {
	AuthURL, TokenURL      string
	ClientID, ClientSecret string
	Scope                  string
	ReturnURL              string // where the browser goes after it, on your own computer
}

// Ask gives a link to show, and waits at listen until you have signed in with it. It returns the key and how to renew it.
func (s *SignIns) Ask(ctx context.Context, r Request, listen string, show func(link string)) (string, *connections.SignIn, error) {
	link, err := url.Parse(r.AuthURL)
	if err != nil || !secure(r.AuthURL) || !secure(r.TokenURL) {
		return "", nil, errors.New("the addresses for signing in have to start with https://")
	}
	back, err := url.Parse(r.ReturnURL)
	if err != nil {
		return "", nil, err
	}
	state, verifier := rand.Text(), rand.Text()+rand.Text()
	challenge := sha256.Sum256([]byte(verifier))
	q := link.Query()
	q.Set("response_type", "code")
	q.Set("client_id", r.ClientID)
	q.Set("redirect_uri", r.ReturnURL)
	q.Set("state", state)
	q.Set("code_challenge", base64.RawURLEncoding.EncodeToString(challenge[:]))
	q.Set("code_challenge_method", "S256")
	if r.Scope != "" {
		q.Set("scope", r.Scope)
	}
	link.RawQuery = q.Encode()

	answers := make(chan url.Values, 1)
	mux := http.NewServeMux()
	mux.HandleFunc("GET "+back.Path, func(w http.ResponseWriter, req *http.Request) {
		if req.FormValue("state") != state { // it does not come from the link we gave
			http.Error(w, "This is not the sign-in that novum is waiting for.", http.StatusForbidden)
			return
		}
		fmt.Fprintln(w, "novum has your answer. You can close this page and look in the terminal.")
		select {
		case answers <- req.Form:
		default:
		}
	})
	at, err := net.Listen("tcp", listen)
	if err != nil {
		return "", nil, fmt.Errorf("another sign-in is waiting: %w", err)
	}
	server := &http.Server{Handler: mux, ReadHeaderTimeout: 10 * time.Second}
	go server.Serve(at)
	defer func() {
		end, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		defer cancel()
		server.Shutdown(end) // it lets the last page be sent
	}()
	show(link.String())

	select {
	case <-ctx.Done():
		return "", nil, errors.New("nobody signed in")
	case a := <-answers:
		if a.Get("code") == "" {
			return "", nil, fmt.Errorf("%w: %q %q", errRefused, a.Get("error"), a.Get("error_description"))
		}
		in := connections.SignIn{TokenURL: r.TokenURL, ClientID: r.ClientID, ClientSecret: r.ClientSecret}
		return s.fetch(ctx, in, url.Values{"grant_type": {"authorization_code"}, "code": {a.Get("code")},
			"redirect_uri": {r.ReturnURL}, "code_verifier": {verifier}})
	}
}

// Key gives the key of a connection. It renews a sign-in that is about to end. The error is connections.ErrEnded if only signing in again helps.
func (s *SignIns) Key(ctx context.Context, c connections.Connection) (string, error) {
	if !ending(c) {
		return c.Key, nil
	}
	s.mu.Lock()
	if s.busy[c.Fake] == nil {
		s.busy[c.Fake] = &sync.Mutex{}
	}
	busy := s.busy[c.Fake]
	s.mu.Unlock()
	busy.Lock()
	defer busy.Unlock()

	list, err := s.store.List() // another request may have renewed it while this one waited
	if err != nil {
		return "", err
	}
	for _, now := range list {
		if now.Fake == c.Fake {
			c = now
		}
	}
	if !ending(c) {
		return c.Key, nil
	}
	// The service may forget the old key at once, so the new one is saved even if the agent has stopped waiting.
	ctx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 30*time.Second)
	defer cancel()
	key, in, err := s.fetch(ctx, *c.SignIn, url.Values{"grant_type": {"refresh_token"}, "refresh_token": {c.SignIn.Refresh}})
	if err != nil {
		if time.Now().Before(c.SignIn.Expires) {
			return c.Key, nil
		}
		if errors.Is(err, errRefused) {
			err = fmt.Errorf("%w: %w", connections.ErrEnded, err)
		}
		return "", err
	}
	c.Key, c.SignIn = key, in
	return key, s.store.Renew(c)
}

func ending(c connections.Connection) bool {
	return c.SignIn != nil && c.SignIn.Refresh != "" && !c.SignIn.Expires.IsZero() && time.Until(c.SignIn.Expires) < early
}

// fetch asks a service for a key.
func (s *SignIns) fetch(ctx context.Context, in connections.SignIn, form url.Values) (string, *connections.SignIn, error) {
	form.Set("client_id", in.ClientID)
	if in.ClientSecret != "" {
		form.Set("client_secret", in.ClientSecret)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, in.TokenURL, strings.NewReader(form.Encode()))
	if err != nil {
		return "", nil, err
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	req.Header.Set("Accept", "application/json")
	res, err := s.client.Do(req)
	if err != nil {
		return "", nil, err
	}
	defer res.Body.Close()
	var answer struct {
		Key     string  `json:"access_token"`
		Refresh string  `json:"refresh_token"`
		Expires float64 `json:"expires_in"`
		Error   string  `json:"error"`
	}
	err = json.NewDecoder(http.MaxBytesReader(nil, res.Body, 1<<20)).Decode(&answer)
	if err != nil || answer.Key == "" {
		if answer.Error != "" && res.StatusCode < 500 && res.StatusCode != http.StatusTooManyRequests {
			return "", nil, fmt.Errorf("%w: status %d %q", errRefused, res.StatusCode, answer.Error)
		}
		return "", nil, fmt.Errorf("the service gave no key: status %d %q", res.StatusCode, answer.Error)
	}
	if answer.Refresh != "" {
		in.Refresh = answer.Refresh
	}
	in.Expires = time.Time{}
	if answer.Expires > 0 {
		in.Expires = time.Now().Add(time.Duration(answer.Expires) * time.Second)
	}
	return answer.Key, &in, nil
}

func secure(address string) bool {
	return strings.HasPrefix(address, "https://")
}
