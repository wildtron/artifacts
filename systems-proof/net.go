// Go claims. go run net.go <name>
package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"os"
	"time"
)

func check(err error) {
	if err != nil {
		panic(err)
	}
}

func pair() (a, b net.Conn) {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	check(err)
	defer l.Close()
	a, err = net.Dial("tcp", l.Addr().String())
	check(err)
	b, err = l.Accept()
	check(err)
	return
}

// One Read may return part of a message; io.ReadFull waits for all of it.
func readfull() (bool, string) {
	got := [2]int{}
	for i := range 2 {
		a, b := pair()
		go func() { a.Write([]byte("len")); time.Sleep(100 * time.Millisecond); a.Write([]byte("gth")) }()
		buf := make([]byte, 6)
		if i == 0 {
			got[i], _ = b.Read(buf)
		} else {
			got[i], _ = io.ReadFull(b, buf)
		}
	}
	return got[0] == 3 && got[1] == 6, fmt.Sprintf("6 bytes sent in two parts: Read returned %d, io.ReadFull returned %d", got[0], got[1])
}

// A read with no deadline waits for as long as the peer stays silent.
func deadline() (bool, string) {
	_, b := pair()
	done := make(chan error, 1)
	go func() { _, err := b.Read(make([]byte, 1)); done <- err }()
	stuck := false
	select {
	case <-done:
	case <-time.After(300 * time.Millisecond):
		stuck = true
	}
	b.SetReadDeadline(time.Now().Add(50 * time.Millisecond)) // also wakes the read that is already waiting
	var err error
	select {
	case err = <-done:
	case <-time.After(2 * time.Second):
	}
	return stuck && errors.Is(err, os.ErrDeadlineExceeded), "a read from a silent peer hung; setting a deadline woke it with a timeout error"
}

func cert(name string, ca *x509.Certificate, caKey *ecdsa.PrivateKey) (tls.Certificate, *x509.Certificate, *ecdsa.PrivateKey) {
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	check(err)
	t := &x509.Certificate{SerialNumber: big.NewInt(time.Now().UnixNano()), Subject: pkix.Name{CommonName: name}, DNSNames: []string{name},
		NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour), BasicConstraintsValid: true, IsCA: ca == nil,
		KeyUsage: x509.KeyUsageDigitalSignature | x509.KeyUsageCertSign, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth, x509.ExtKeyUsageClientAuth}}
	if ca == nil {
		ca, caKey = t, key
	}
	der, err := x509.CreateCertificate(rand.Reader, t, ca, &key.PublicKey, caKey)
	check(err)
	c, err := x509.ParseCertificate(der)
	check(err)
	return tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key}, c, key
}

// RequireAndVerifyClientCert: no certificate, or one from another authority, is turned away.
func mtls() (bool, string) {
	_, ca, caKey := cert("ca", nil, nil)
	_, other, otherKey := cert("other", nil, nil)
	server, _, _ := cert("node", ca, caKey)
	good, _, _ := cert("client", ca, caKey)
	bad, _, _ := cert("client", other, otherKey)
	pool := x509.NewCertPool()
	pool.AddCert(ca)
	try := func(certs ...tls.Certificate) bool {
		a, b := pair()
		a.SetDeadline(time.Now().Add(3 * time.Second))
		b.SetDeadline(time.Now().Add(3 * time.Second))
		go func() {
			s := tls.Server(b, &tls.Config{Certificates: []tls.Certificate{server}, ClientCAs: pool, ClientAuth: tls.RequireAndVerifyClientCert})
			if s.Handshake() == nil {
				s.Write([]byte("k"))
			}
			s.Close()
		}()
		c := tls.Client(a, &tls.Config{RootCAs: pool, ServerName: "node", GetClientCertificate: func(*tls.CertificateRequestInfo) (*tls.Certificate, error) {
			if len(certs) == 0 {
				return &tls.Certificate{}, nil
			}
			return &certs[0], nil
		}})
		_, err := io.ReadFull(c, make([]byte, 1))
		return err == nil
	}
	ok, none, wrong := try(good), try(), try(bad)
	return ok && !none && !wrong, fmt.Sprintf("accepted: our certificate %v, no certificate %v, another authority's %v", ok, none, wrong)
}

func main() {
	ok, detail := map[string]func() (bool, string){"readfull": readfull, "deadline": deadline, "mtls": mtls}[os.Args[1]]()
	fmt.Println(detail)
	if !ok {
		os.Exit(1)
	}
}
