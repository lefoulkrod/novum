// Package page is the website where the user adds and removes secrets. Novum's page opens it in a window of its own.
//
// The agent can call it too, with any header it likes. So it never gives out a secret, and where a saved one goes cannot be changed: for another
// host, somebody has to enter the secret again.
package page

import (
	"embed"
	"encoding/json"
	"errors"
	"log"
	"net"
	"net/http"

	"novum/secrets/internal/connections"
)

const (
	most   = 64 << 10 // bytes of a new connection
	policy = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

//go:embed index.html secrets.js secrets.css
var files embed.FS

type page struct {
	store *connections.Store
	log   *log.Logger
}

type problem struct {
	Error string `json:"error"`
}

// New gives the website. look is the file novum.css, which it shares with novum's page. No other page can have it in a frame, because that page could take what the user types.
func New(store *connections.Store, look string, log *log.Logger) http.Handler {
	p := &page{store: store, log: log}
	mux := http.NewServeMux()
	for address, file := range map[string]string{"/{$}": "index.html", "/secrets.js": "secrets.js", "/secrets.css": "secrets.css"} {
		mux.HandleFunc("GET "+address, func(w http.ResponseWriter, r *http.Request) { http.ServeFileFS(w, r, files, file) })
	}
	mux.HandleFunc("GET /novum.css", func(w http.ResponseWriter, r *http.Request) { http.ServeFile(w, r, look) })
	mux.HandleFunc("GET /secrets", p.list)
	mux.HandleFunc("POST /secrets", p.add)
	mux.HandleFunc("PUT /secrets/{name}", p.replace)
	mux.HandleFunc("DELETE /secrets/{name}", p.remove)
	inside := http.NewCrossOriginProtection().Handler(mux) // other websites and the agent's views cannot change anything through the user's browser
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// Another name means that a website made its own name point here, to be taken for this one.
		if host, _, err := net.SplitHostPort(r.Host); err != nil || host != "localhost" && host != "127.0.0.1" {
			http.Error(w, "Open this at localhost.", http.StatusForbidden)
			return
		}
		w.Header().Set("Content-Security-Policy", policy)
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Cache-Control", "no-store")
		inside.ServeHTTP(w, r)
	})
}

func (p *page) list(w http.ResponseWriter, _ *http.Request) {
	shown, err := p.store.Shown()
	if err != nil {
		p.refuse(w, err)
		return
	}
	answer(w, http.StatusOK, shown)
}

func (p *page) add(w http.ResponseWriter, r *http.Request) { p.save(w, r, p.store.Add) }

// replace needs all of the new one, also its addresses. The saved ones can be from the agent, so they are never kept for a secret that is new.
func (p *page) replace(w http.ResponseWriter, r *http.Request) { p.save(w, r, p.store.Replace) }

func (p *page) save(w http.ResponseWriter, r *http.Request, how func(connections.Connection) (connections.Connection, error)) {
	var asked struct {
		Name   string   `json:"name"`
		Hosts  []string `json:"hosts"`
		Header string   `json:"header"`
		Secret string   `json:"secret"`
	}
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, most)).Decode(&asked); err != nil {
		answer(w, http.StatusBadRequest, problem{"this is not JSON, or it is too long"}) // the reason could quote a secret
		return
	}
	if name := r.PathValue("name"); name != "" {
		asked.Name = name
	}
	saved, err := how(connections.Connection{Name: asked.Name, Hosts: asked.Hosts, Header: asked.Header, Key: asked.Secret})
	if err != nil {
		p.refuse(w, err)
		return
	}
	answer(w, http.StatusOK, saved.Show())
}

func (p *page) remove(w http.ResponseWriter, r *http.Request) {
	if err := p.store.Remove(r.PathValue("name")); err != nil {
		p.refuse(w, err)
		return
	}
	answer(w, http.StatusOK, map[string]bool{"ok": true})
}

// refuse says what is wrong with what was asked, or that the store does not work.
func (p *page) refuse(w http.ResponseWriter, err error) {
	if wrong, ok := errors.AsType[connections.Mistake](err); ok {
		answer(w, http.StatusBadRequest, problem{wrong.Error()})
		return
	}
	p.log.Print(err)
	answer(w, http.StatusInternalServerError, problem{"the saved secrets cannot be read or changed"})
}

func answer(w http.ResponseWriter, code int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	json.NewEncoder(w).Encode(value)
}
