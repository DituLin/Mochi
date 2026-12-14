package main

import "testing"

func TestTarget(t *testing.T) {
	for _, good := range []string{"100.78.12.123:18792", "mac.example.ts.net:443"} {
		if !allowed(good) {
			t.Error(good)
		}
	}
	for _, bad := range []string{"127.0.0.1:4000", "100.63.1.1:18792", "example.com:443", "my.ts.net.evil:444", "100.95.4.1:0"} {
		if allowed(bad) {
			t.Error(bad)
		}
	}
}
