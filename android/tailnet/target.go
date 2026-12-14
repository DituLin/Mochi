package main

import (
	"net"
	"net/netip"
	"regexp"
	"strconv"
)

var tail = netip.MustParsePrefix("100.64.0.0/10")
var dns = regexp.MustCompile("^[a-zA-Z0-9-]+[.][a-zA-Z0-9-]+[.]ts[.]net$")

func allowed(target string) bool {
	host, port, err := net.SplitHostPort(target)
	if err != nil {
		return false
	}
	n, err := strconv.Atoi(port)
	if err != nil || n < 1 || n > 65535 {
		return false
	}
	ip, _ := netip.ParseAddr(host)
	return tail.Contains(ip) || dns.MatchString(host)
}
