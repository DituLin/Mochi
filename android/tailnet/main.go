//go:build android

package main

/*
#include <stdlib.h>
*/
import "C"

import (
	"context"
	"io"
	"net"
	"os"
	"sync"
	"time"

	"tailscale.com/tsnet"
)

// One app-private node and one fixed TCP destination. The bytes remain TLS encrypted.
var mu sync.Mutex
var node *tsnet.Server
var listener net.Listener
var target string

func pipe(l net.Listener, s *tsnet.Server, destination string) {
	for {
		c, err := l.Accept()
		if err != nil {
			return
		}
		go func() {
			defer c.Close()
			ctx, cancel := context.WithTimeout(context.Background(), 6*time.Second)
			defer cancel()
			remote, err := s.Dial(ctx, "tcp", destination)
			if err != nil {
				return
			}
			defer remote.Close()
			c.SetDeadline(time.Now().Add(2 * time.Minute))
			go func() { io.Copy(remote, c); remote.Close() }()
			io.Copy(c, remote)
		}()
	}
}

func update(dir, address string) string {
	mu.Lock()
	defer mu.Unlock()
	if address == "" {
		if listener != nil {
			listener.Close()
			listener = nil
		}
		if node != nil {
			node.Close()
			node = nil
		}
		return "off"
	}
	if !allowed(address) {
		return "invalid"
	}
	if node == nil {
		if err := os.MkdirAll(dir, 0700); err != nil {
			return "error"
		}
		os.Setenv("HOME", dir)
		s := &tsnet.Server{Dir: dir, Hostname: "mochi-android", UserLogf: func(string, ...any) {}}
		if s.Start() != nil {
			return "error"
		}
		node = s
	}
	client, err := node.LocalClient()
	if err != nil {
		return "error"
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	status, err := client.StatusWithoutPeers(ctx)
	if err != nil {
		return "error"
	}
	if status.AuthURL != "" {
		return status.AuthURL
	}
	if status.BackendState != "Running" {
		return status.BackendState
	}
	if target != address && listener != nil {
		listener.Close()
		listener = nil
	}
	if listener == nil {
		listener, err = net.Listen("tcp4", "127.0.0.1:0")
		if err != nil {
			return "error"
		}
		target = address
		go pipe(listener, node, target)
	}
	return listener.Addr().String()
}

//export MochiRoute
func MochiRoute(folder, endpoint *C.char) (result *C.char) {
	defer func() {
		if recover() != nil {
			result = C.CString("error")
		}
	}()
	return C.CString(update(C.GoString(folder), C.GoString(endpoint)))
}

func main() {}
