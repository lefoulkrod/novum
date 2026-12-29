// Package files writes files that other programs read at the same time.
package files

import (
	"errors"
	"os"
	"path/filepath"
)

// Write puts a file in the place of the one at path. Whoever reads it gets all of the old one or all of the new one, also after a crash.
func Write(path string, data []byte, mode os.FileMode) error {
	next, err := os.CreateTemp(filepath.Dir(path), "new-*") // only this user can read it, until it has its mode
	if err != nil {
		return err
	}
	defer os.Remove(next.Name())
	_, err = next.Write(data)
	if err = errors.Join(err, next.Chmod(mode), next.Sync(), next.Close()); err != nil {
		return err
	}
	return os.Rename(next.Name(), path)
}
