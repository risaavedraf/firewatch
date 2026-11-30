package messaging

// BH-10, event-infrastructure half: the fail-closed guard that keeps the live
// transport tests of this package away from any broker or database except the
// disposable ones, plus the test that drives it.
//
// The database half mirrors the guard the repository package already carries
// (jobs_test + jobs_app, loopback or the compose alias, every fallback checked
// before a connection exists). The broker half is what this slice adds: the
// application vhost also exists on the running stack, so a reachable broker
// proves nothing. Only the dedicated test vhost, reached with the identity whose
// role is under test, is accepted, and only on loopback or the compose alias.
//
// The guard rejects accidental configuration. It is not ownership proof, and
// nothing here claims arbitrary targets are safe.

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"strings"
	"testing"

	"github.com/jackc/pgx/v5/pgxpool"
)

const (
	// isolatedBrokerVHost is the only virtual host the transport tests accept. The
	// application vhost ("firewatch") is refused on purpose: it exists on the
	// running stack, and a loopback URL to it would point these tests at it.
	isolatedBrokerVHost = "firewatch_test"
	// The two service identities declared by the broker topology. The identity
	// under test and the peer that plays the other side of the contract are
	// separate variables, so neither can be silently substituted for the other.
	isolatedJobsIdentity = "firewatch-jobs"
	isolatedRiskIdentity = "firewatch-risk"
	// composeBrokerAlias is how the docker-compose test profile addresses the
	// broker. It is the one non-loopback name accepted, and it is exact.
	composeBrokerAlias = "rabbitmq"

	// The database half, scoped to this package's live tests.
	isolatedJobsDatabase   = "jobs_test"
	isolatedJobsRole       = "jobs_app"
	composeDatabaseAlias   = "postgres"
	isolatedDatabaseDSNKey = "TEST_DATABASE_URL"
	isolatedAMQPURLKey     = "TEST_AMQP_URL"
	isolatedAMQPPeerURLKey = "TEST_PEER_AMQP_URL"
)

// checkIsolatedAMQP is the fail-closed broker half. It refuses before a
// connection is opened: the vhost, the identity and the host are all checked, so
// neither a mistyped variable nor an inherited one can point a live test at the
// application broker. The vhost is compared exactly and the host must be loopback
// or the compose alias, because the application vhost exists on the running stack
// and a loopback URL to it would point these tests at it.
func checkIsolatedAMQP(parsed *url.URL, wantUser string) error {
	if vhost := strings.TrimPrefix(parsed.Path, "/"); vhost != isolatedBrokerVHost {
		return fmt.Errorf("refusing vhost %q: these tests require the disposable %q vhost", vhost, isolatedBrokerVHost)
	}
	if user := parsed.User.Username(); user != wantUser {
		return fmt.Errorf("refusing identity %q: this test requires the %q identity", user, wantUser)
	}
	switch host := parsed.Hostname(); host {
	case "127.0.0.1", "::1", "localhost", composeBrokerAlias:
		return nil
	default:
		return fmt.Errorf("refusing host %q: only loopback or the compose alias %q is disposable here", host, composeBrokerAlias)
	}
}

// parseIsolatedAMQP parses one broker URL and validates it. A malformed URL gets
// a fixed message: the parser's own error can quote the raw string, password
// included, so it is never forwarded.
func parseIsolatedAMQP(raw, wantUser string) (*url.URL, error) {
	parsed, err := url.Parse(raw)
	if err != nil || parsed.Hostname() == "" {
		return nil, errors.New("the broker URL is not a usable AMQP URL")
	}
	if parsed.Scheme != "amqp" && parsed.Scheme != "amqps" {
		return nil, errors.New("the broker URL is not a usable AMQP URL")
	}
	if err = checkIsolatedAMQP(parsed, wantUser); err != nil {
		return nil, err
	}
	return parsed, nil
}

// checkIsolatedDatabase is the database half, with the same rules the repository
// package applies: the disposable database and the application role, on loopback
// or the compose alias and nowhere else.
func checkIsolatedDatabase(host, database, user string) error {
	if database != isolatedJobsDatabase {
		return fmt.Errorf("refusing database %q: these tests require the disposable %q database", database, isolatedJobsDatabase)
	}
	if user != isolatedJobsRole {
		return fmt.Errorf("refusing role %q: these tests require the application role %q", user, isolatedJobsRole)
	}
	switch host {
	case "127.0.0.1", "::1", "localhost", composeDatabaseAlias:
		return nil
	default:
		return fmt.Errorf("refusing host %q: only loopback or the compose alias %q is disposable here", host, composeDatabaseAlias)
	}
}

// parseIsolatedDatabase validates every parsed target, fallbacks included, before
// any connection is opened. A malformed DSN gets a fixed message for the same
// reason the broker parser does.
func parseIsolatedDatabase(dsn string) (*pgxpool.Config, error) {
	cfg, err := pgxpool.ParseConfig(dsn)
	if err != nil {
		return nil, errors.New("TEST_DATABASE_URL is not a usable PostgreSQL URL")
	}
	hosts := []string{cfg.ConnConfig.Host}
	for _, fallback := range cfg.ConnConfig.Fallbacks {
		hosts = append(hosts, fallback.Host)
	}
	for _, host := range hosts {
		if err = checkIsolatedDatabase(host, cfg.ConnConfig.Database, cfg.ConnConfig.User); err != nil {
			return nil, err
		}
	}
	return cfg, nil
}

// TestIsolatedTargetsFailClosed drives both halves of the guard through the real
// parsers, the way the fixtures reach them; everything asserted here happens
// before a connection exists. Every row carries a canary password and every
// refusal is checked for it, so a rejected target can never print the URL.
func TestIsolatedTargetsFailClosed(t *testing.T) {
	const canary = "canary-password-must-not-be-printed"
	for _, tc := range []struct {
		name, raw, wantUser, wantText, wantVHost string
	}{
		{name: "accepts a loopback broker", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@127.0.0.1:5673/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantVHost: isolatedBrokerVHost},
		{name: "accepts ipv6 loopback", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@[::1]:5673/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantVHost: isolatedBrokerVHost},
		{name: "accepts localhost", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@localhost:5673/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantVHost: isolatedBrokerVHost},
		{name: "accepts the compose alias", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@" + composeBrokerAlias + ":5672/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantVHost: isolatedBrokerVHost},
		{name: "refuses the application vhost", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@127.0.0.1:5673/firewatch", wantUser: isolatedJobsIdentity, wantText: `"` + isolatedBrokerVHost + `"`},
		{name: "refuses the application vhost on the compose alias", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@" + composeBrokerAlias + ":5672/firewatch", wantUser: isolatedJobsIdentity, wantText: `"` + isolatedBrokerVHost + `"`},
		{name: "refuses the default vhost", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@127.0.0.1:5673/", wantUser: isolatedJobsIdentity, wantText: `"` + isolatedBrokerVHost + `"`},
		{name: "refuses a network host", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@192.0.2.1:5672/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantText: `"192.0.2.1"`},
		{name: "refuses the peer identity", raw: "amqp://" + isolatedRiskIdentity + ":" + canary + "@127.0.0.1:5673/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantText: `"` + isolatedJobsIdentity + `"`},
		{name: "refuses the bootstrap user", raw: "amqp://guest:" + canary + "@127.0.0.1:5672/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantText: `"` + isolatedJobsIdentity + `"`},
		{name: "refuses a non-amqp scheme", raw: "http://" + isolatedJobsIdentity + ":" + canary + "@127.0.0.1:15672/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantText: "not a usable AMQP URL"},
		{name: "refuses a malformed port", raw: "amqp://" + isolatedJobsIdentity + ":" + canary + "@127.0.0.1:not-a-port/" + isolatedBrokerVHost, wantUser: isolatedJobsIdentity, wantText: "not a usable AMQP URL"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			parsed, err := parseIsolatedAMQP(tc.raw, tc.wantUser)
			if tc.wantText == "" {
				if err != nil {
					t.Fatalf("guard refused an isolated broker: %v", err)
				}
				// The parsed values prove the URL was really parsed, so the refused
				// cases below are not rejected for an unrelated reason.
				if vhost := strings.TrimPrefix(parsed.Path, "/"); vhost != tc.wantVHost || parsed.User.Username() != tc.wantUser {
					t.Fatalf("parsed vhost=%q user=%q, want %q/%q", vhost, parsed.User.Username(), tc.wantVHost, tc.wantUser)
				}
				return
			}
			if err == nil {
				t.Fatalf("guard accepted a broker it must refuse: host=%q vhost=%q user=%q", parsed.Hostname(), parsed.Path, parsed.User.Username())
			}
			if strings.Contains(err.Error(), canary) {
				t.Fatalf("guard leaked the broker password in its error: %v", err)
			}
			if !strings.Contains(err.Error(), tc.wantText) {
				t.Fatalf("refusal = %q, want it to contain %q", err, tc.wantText)
			}
		})
	}

	for _, tc := range []struct {
		name, dsn, wantText, wantDatabase string
		fallbacks                         int
	}{
		{name: "accepts a loopback database", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@127.0.0.1:59692/" + isolatedJobsDatabase + "?sslmode=disable", wantDatabase: isolatedJobsDatabase},
		{name: "accepts ipv6 loopback", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@[::1]:59692/" + isolatedJobsDatabase + "?sslmode=disable", wantDatabase: isolatedJobsDatabase},
		{name: "accepts localhost", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@localhost:59692/" + isolatedJobsDatabase + "?sslmode=disable", wantDatabase: isolatedJobsDatabase},
		{name: "accepts the compose alias", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@" + composeDatabaseAlias + ":5432/" + isolatedJobsDatabase + "?sslmode=disable", wantDatabase: isolatedJobsDatabase},
		{name: "accepts a loopback fallback", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@" + composeDatabaseAlias + ":5432,127.0.0.1:5432/" + isolatedJobsDatabase + "?sslmode=disable", wantDatabase: isolatedJobsDatabase, fallbacks: 1},
		{name: "refuses the application database", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@127.0.0.1:59692/jobs?sslmode=disable", wantText: `"` + isolatedJobsDatabase + `"`},
		{name: "refuses a network host", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@192.0.2.1:5432/" + isolatedJobsDatabase + "?sslmode=disable", wantText: `"192.0.2.1"`},
		{name: "refuses the owner role", dsn: "postgres://postgres:" + canary + "@127.0.0.1:59692/" + isolatedJobsDatabase + "?sslmode=disable", wantText: `"` + isolatedJobsRole + `"`},
		{name: "refuses a network host in a fallback", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@127.0.0.1:59692,192.0.2.1:5432/" + isolatedJobsDatabase + "?sslmode=disable", wantText: `"192.0.2.1"`},
		{name: "refuses a malformed port", dsn: "postgres://" + isolatedJobsRole + ":" + canary + "@127.0.0.1:not-a-port/" + isolatedJobsDatabase, wantText: "not a usable PostgreSQL URL"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := parseIsolatedDatabase(tc.dsn)
			if tc.wantText == "" {
				if err != nil {
					t.Fatalf("guard refused an isolated database: %v", err)
				}
				if cfg.ConnConfig.Database != tc.wantDatabase || len(cfg.ConnConfig.Fallbacks) != tc.fallbacks {
					t.Fatalf("parsed database=%q fallbacks=%d, want %q/%d", cfg.ConnConfig.Database, len(cfg.ConnConfig.Fallbacks), tc.wantDatabase, tc.fallbacks)
				}
				return
			}
			if err == nil {
				t.Fatalf("guard accepted a database it must refuse: host=%q database=%q", cfg.ConnConfig.Host, cfg.ConnConfig.Database)
			}
			if strings.Contains(err.Error(), canary) {
				t.Fatalf("guard leaked the database password in its error: %v", err)
			}
			if !strings.Contains(err.Error(), tc.wantText) {
				t.Fatalf("refusal = %q, want it to contain %q", err, tc.wantText)
			}
		})
	}
}

// isolatedAMQPURL reads one broker URL through the guard, or skips. A skip is not
// a pass: without the variable the transport is not exercised at all.
func isolatedAMQPURL(t *testing.T, key, wantUser string) string {
	t.Helper()
	raw := os.Getenv(key)
	if raw == "" {
		t.Skipf("%s not set: broker transport idempotency is not exercised", key)
	}
	if _, err := parseIsolatedAMQP(raw, wantUser); err != nil {
		t.Fatalf("%s: %v", key, err)
	}
	return raw
}

// isolatedPool opens the disposable database through the guard, or skips.
func isolatedPool(t *testing.T) (*pgxpool.Pool, func()) {
	t.Helper()
	dsn := os.Getenv(isolatedDatabaseDSNKey)
	if testing.Short() || dsn == "" {
		t.Skipf("%s not set: the transport effect is not exercised", isolatedDatabaseDSNKey)
	}
	cfg, err := parseIsolatedDatabase(dsn)
	if err != nil {
		t.Fatal(err)
	}
	pool, err := pgxpool.NewWithConfig(t.Context(), cfg)
	if err != nil {
		t.Fatalf("connect to the isolated target: %v", err)
	}
	return pool, pool.Close
}
