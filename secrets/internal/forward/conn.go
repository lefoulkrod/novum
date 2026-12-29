package forward

import (
	"crypto/tls"
	"io"
	"net"
)

type targetKey struct{}

// conn is a connection from the agent that the proxy opens. It remembers where the agent wanted to go.
type conn struct {
	net.Conn
	target string
	first  []byte // already read from it
}

func (c *conn) Read(b []byte) (int, error) {
	if len(c.first) > 0 {
		n := copy(b, c.first)
		c.first = c.first[n:]
		return n, nil
	}
	return c.Conn.Read(b)
}

func target(c net.Conn) string {
	if t, ok := c.(*tls.Conn); ok {
		c = t.NetConn()
	}
	if o, ok := c.(*conn); ok {
		return o.target
	}
	return ""
}

// listener hands the opened connections to a web server.
type listener struct{ opened <-chan net.Conn }

func (l *listener) Accept() (net.Conn, error) { return <-l.opened, nil }
func (l *listener) Close() error              { return nil }
func (l *listener) Addr() net.Addr            { return &net.TCPAddr{} }

// tunnel passes everything between two connections, unopened. Linux moves it without a copy through this program.
func tunnel(in, out net.Conn, first []byte) {
	defer in.Close()
	defer out.Close()
	if _, err := out.Write(first); err != nil {
		return
	}
	done := make(chan struct{})
	go func() {
		pipe(out, in)
		close(done)
	}()
	pipe(in, out)
	<-done
}

// pipe copies until from ends, and then tells to that nothing more comes.
func pipe(to, from net.Conn) {
	_, err := io.Copy(to, from)
	if half, ok := to.(interface{ CloseWrite() error }); ok && err == nil {
		half.CloseWrite()
		return
	}
	to.Close()
	from.Close()
}
