package messaging

// BH-10, AMQP transport half: the same idempotency rules the persistence
// slices already measured, driven through a real broker and the real consumer
// and relay of this service.
//
// The persistence slices proved the rows. They deliberately did not claim a
// broker delivery. These cases close that gap for this side of the contract:
// broker redelivery of one request, the stored-batch re-emit an operator
// re-dispatch triggers, a publication whose batch was rolled back, and a
// publication the broker refuses to route. Every case skips without the three
// isolated targets, and a skip is not a pass.
//
// The targets are guarded: only the disposable vhost, reached with the service
// identity (and, for the test's own peer, with the peer identity), on loopback
// or the compose alias, and only the disposable risk_test database with
// risk_app. Nothing here is aimed at the application vhost or database.

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	v1 "firewatch.local/contracts/events/v1"
	"firewatch.local/risk/internal/classify"
	"firewatch.local/risk/internal/repository"
	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgxpool"
	amqp "github.com/rabbitmq/amqp091-go"
)

const (
	// transportZone is a zone the migrations seed, so a publication referencing it
	// passes the batches_zone_id_fkey the store relies on.
	transportZone = "valparaiso-demo"
	// transportUnknownZone is well formed and absent from the catalogue: the
	// foreign key refuses it permanently, which is the induced mid-path failure
	// the rollback case needs.
	transportUnknownZone = "99999"
	// transportModelVersion is registered by migration 002 and never replaced by
	// 008 or 013, so a stored batch always references a real registry row.
	transportModelVersion = "academic-rule-v1"
)

// riskTransportFixture is one disposable database, the two broker identities and
// the store the consumer writes through.
type riskTransportFixture struct {
	ctx    context.Context
	db     *pgxpool.Pool
	store  repository.Store
	risk   string // the identity under test: the service being exercised
	peer   string // the peer identity: the test plays jobs' side of the contract
	broker *Broker
}

func newRiskTransportFixture(t *testing.T) riskTransportFixture {
	t.Helper()
	riskURL := isolatedAMQPURL(t, isolatedAMQPURLKey, isolatedRiskIdentity)
	peerURL := isolatedAMQPURL(t, isolatedAMQPPeerURLKey, isolatedJobsIdentity)
	pool, closePool := isolatedPool(t)
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	t.Cleanup(cancel)
	t.Cleanup(closePool)

	// The server must agree with the parsed target before anything is written.
	var database, role string
	if err := pool.QueryRow(ctx, `SELECT current_database(), current_user`).Scan(&database, &role); err != nil {
		t.Fatalf("verify the connected target: %v", err)
	}
	if database != isolatedRiskDatabase || role != isolatedRiskRole {
		t.Fatalf("connected to %q as %q, want %q as %q", database, role, isolatedRiskDatabase, isolatedRiskRole)
	}

	f := riskTransportFixture{ctx: ctx, db: pool, store: repository.Store{DB: pool}, risk: riskURL, peer: peerURL}
	// The outbox is shared with the repository package's tests, which store batches
	// without running a relay. Any pending row is the head of the relay, so a row
	// left by another suite would pin this session to it and turn every delivery
	// into a reconnect. Draining is a fixture action on a disposable database and
	// the count is reported, so it is never silent.
	if drained := f.drainPending(t); drained > 0 {
		t.Logf("drained %d pre-existing unpublished effects from the disposable outbox", drained)
	}
	// A previous case in this package may have left a message behind. Each queue is
	// purged with the identity that may configure it, so a stale delivery can never
	// be counted as this case's effect.
	f.purge(t, riskURL, v1.RiskQueue)
	f.purge(t, peerURL, v1.JobsQueue)
	return f
}

// drainPending marks every unpublished effect of the disposable outbox as
// published and reports how many were drained.
func (f *riskTransportFixture) drainPending(t *testing.T) int64 {
	t.Helper()
	tag, err := f.db.Exec(f.ctx, `UPDATE outbox SET published_at=now() WHERE published_at IS NULL`)
	if err != nil {
		t.Fatalf("drain the disposable outbox: %v", err)
	}
	return tag.RowsAffected()
}

// runBroker starts the real consumer and relay and returns once the session is
// ready to report a dead-letter depth. The goroutine is joined on cleanup, so a
// failing test cannot leave a consumer behind.
func (f *riskTransportFixture) runBroker(t *testing.T) *Broker {
	t.Helper()
	f.broker = &Broker{DB: f.db, URL: f.risk, Handle: func(ctx context.Context, event v1.Event) error {
		return f.store.Publish(ctx, event, repository.Assessment{
			ModelVersion: transportModelVersion,
			RiskLevel:    "alto",
			Factors:      []classify.Factor{},
			Rationale:    "transport idempotency case",
			Demo:         true,
		})
	}}
	ctx, cancel := context.WithCancel(f.ctx)
	done := make(chan struct{})
	go func() {
		defer close(done)
		f.broker.Run(ctx)
	}()
	t.Cleanup(func() {
		cancel()
		select {
		case <-done:
		case <-time.After(30 * time.Second):
			t.Error("the broker session did not stop within 30s")
		}
	})
	f.waitFor(t, "broker ready", 30*time.Second, func() bool { return f.broker.Ready.Load() })
	return f.broker
}

// dial opens one connection with the given identity and closes it when the test
// ends.
func (f *riskTransportFixture) dial(t *testing.T, url string) *amqp.Connection {
	t.Helper()
	conn, err := amqp.Dial(url)
	if err != nil {
		t.Fatalf("dial the isolated broker: %v", err)
	}
	t.Cleanup(func() { conn.Close() })
	return conn
}

func (f *riskTransportFixture) purge(t *testing.T, url, queue string) {
	t.Helper()
	conn := f.dial(t, url)
	ch, err := conn.Channel()
	if err != nil {
		t.Fatalf("channel to purge %q: %v", queue, err)
	}
	defer ch.Close()
	if _, err = ch.QueuePurge(queue, false); err != nil {
		t.Fatalf("purge %q: %v", queue, err)
	}
}

// publish delivers one event the way the peer service would: to the peer's own
// exchange, with the peer's identity.
func (f *riskTransportFixture) publish(t *testing.T, exchange, key string, event v1.Event) {
	t.Helper()
	body, err := json.Marshal(event)
	if err != nil {
		t.Fatalf("marshal the request: %v", err)
	}
	conn := f.dial(t, f.peer)
	ch, err := conn.Channel()
	if err != nil {
		t.Fatalf("publish channel: %v", err)
	}
	defer ch.Close()
	if err = ch.PublishWithContext(f.ctx, exchange, key, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		MessageId:    event.ID,
		Type:         key,
		Body:         body,
	}); err != nil {
		t.Fatalf("publish %s: %v", key, err)
	}
}

// collect reads the completions the broker delivered to the jobs queue until the
// expected count arrived and a short settle window passed, or until the timeout
// expires. The settle window makes "nothing more arrived" a measured interval
// rather than an assumption, so a duplicate publication is caught instead of
// being counted as the expected message.
func (f *riskTransportFixture) collect(t *testing.T, want int, timeout time.Duration) []v1.Event {
	t.Helper()
	conn := f.dial(t, f.peer)
	ch, err := conn.Channel()
	if err != nil {
		t.Fatalf("collect channel: %v", err)
	}
	defer ch.Close()
	deliveries, err := ch.Consume(v1.JobsQueue, "", true, false, false, false, nil)
	if err != nil {
		t.Fatalf("collect from %q: %v", v1.JobsQueue, err)
	}
	var events []v1.Event
	deadline := time.After(timeout)
	var settle <-chan time.Time
	for {
		select {
		case delivery := <-deliveries:
			var event v1.Event
			if err = json.Unmarshal(delivery.Body, &event); err != nil {
				t.Fatalf("decode a published event: %v", err)
			}
			events = append(events, event)
			if len(events) == want {
				settle = time.After(1500 * time.Millisecond)
			}
		case <-settle:
			return events
		case <-deadline:
			return events
		}
	}
}

// request builds one jobs.requested.v1 event for a fresh identity.
func (f *riskTransportFixture) request(zone string) v1.Event {
	now := time.Now().UTC()
	return v1.Event{
		ID:          uuid.NewString(),
		Type:        v1.JobRequestedType,
		OccurredAt:  now,
		TraceID:     uuid.NewString(),
		JobID:       uuid.NewString(),
		ActorID:     "transport-" + uuid.NewString(),
		ZoneID:      zone,
		RequestedAt: now.Add(-time.Minute),
		Demo:        true,
	}
}

// waitFor polls a condition whose false answer is expected until it turns true
// or the deadline expires. It is the only synchronisation these cases use: no
// sleep is trusted as evidence.
func (f *riskTransportFixture) waitFor(t *testing.T, what string, timeout time.Duration, condition func() bool) {
	t.Helper()
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if condition() {
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatalf("timed out after %s waiting for %s", timeout, what)
}

func (f *riskTransportFixture) count(t *testing.T, query string, args ...any) int {
	t.Helper()
	var n int
	if err := f.db.QueryRow(f.ctx, query, args...).Scan(&n); err != nil {
		t.Fatalf("count: %v", err)
	}
	return n
}

// pendingOutbox counts this job's effects that the broker has not accepted yet.
func (f *riskTransportFixture) pendingOutbox(t *testing.T, jobID string) int {
	t.Helper()
	return f.count(t, `SELECT count(*) FROM outbox WHERE (payload->>'job_id')::uuid=$1 AND published_at IS NULL`, jobID)
}

// deadLetterDepth reads the consumer's dead-letter companion through a passive
// declare, which is the same observation the broker's own readiness uses.
func (f *riskTransportFixture) deadLetterDepth(t *testing.T) int64 {
	t.Helper()
	conn := f.dial(t, f.risk)
	ch, err := conn.Channel()
	if err != nil {
		t.Fatalf("dead-letter channel: %v", err)
	}
	defer ch.Close()
	q, err := ch.QueueDeclarePassive(v1.RiskQueue+".dead", true, false, false, false, nil)
	if err != nil {
		t.Fatalf("read the dead-letter queue: %v", err)
	}
	return int64(q.Messages)
}

// TestTransportRedeliveryAppliesOneEffect is the broker-driven form of the
// duplicate delivery rule: the same event id handed to the consumer twice, which
// is exactly what a redelivery after a lost acknowledgement looks like. The inbox
// gate must absorb the second delivery before any write, so one batch and one
// completion exist and only one of them reaches the broker.
func TestTransportRedeliveryAppliesOneEffect(t *testing.T) {
	f := newRiskTransportFixture(t)
	f.runBroker(t)
	event := f.request(transportZone)

	f.publish(t, v1.JobsExchange, v1.JobRequestedType, event)
	f.publish(t, v1.JobsExchange, v1.JobRequestedType, event)

	f.waitFor(t, "the stored batch and its published completion", 30*time.Second, func() bool {
		return f.count(t, `SELECT count(*) FROM batches WHERE job_id=$1`, event.JobID) == 1 &&
			f.count(t, `SELECT count(*) FROM outbox WHERE (payload->>'job_id')::uuid=$1 AND published_at IS NOT NULL`, event.JobID) == 1
	})
	if n := f.count(t, `SELECT count(*) FROM inbox WHERE id=$1`, event.ID); n != 1 {
		t.Fatalf("inbox rows for the redelivered event = %d, want exactly one", n)
	}
	if n := f.count(t, `SELECT count(*) FROM outbox WHERE (payload->>'job_id')::uuid=$1`, event.JobID); n != 1 {
		t.Fatalf("effects for the job = %d, want one: a redelivery must add nothing", n)
	}
	if n := f.pendingOutbox(t, event.JobID); n != 0 {
		t.Fatalf("pending effects for the job = %d, want none", n)
	}
	var storedBatchID string
	if err := f.db.QueryRow(f.ctx, `SELECT id::text FROM batches WHERE job_id=$1`, event.JobID).Scan(&storedBatchID); err != nil {
		t.Fatalf("read the stored batch: %v", err)
	}

	published := f.collect(t, 1, 20*time.Second)
	if len(published) != 1 {
		t.Fatalf("completions published for the job = %d, want exactly one under a redelivery", len(published))
	}
	if published[0].BatchID != storedBatchID {
		t.Fatalf("completion names batch %q, want the stored %q", published[0].BatchID, storedBatchID)
	}
	if published[0].Type != v1.BatchPublishedType || published[0].JobID != event.JobID || published[0].TraceID != event.TraceID {
		t.Fatalf("completion does not carry the request contract: %+v", published[0])
	}
}

// TestTransportRedispatchReemitsTheStoredCompletion is the redispatchCompletion
// branch driven through the transport: an operator re-dispatch arrives with a
// fresh event id, the inbox gate cannot recognise it, the batch insert conflicts,
// and the delivery must still emit a completion naming the STORED batch instead
// of being swallowed. Two deliveries therefore produce two wire messages naming
// one batch, and never a second batch.
func TestTransportRedispatchReemitsTheStoredCompletion(t *testing.T) {
	f := newRiskTransportFixture(t)
	f.runBroker(t)
	first := f.request(transportZone)

	f.publish(t, v1.JobsExchange, v1.JobRequestedType, first)
	f.waitFor(t, "the first stored batch", 30*time.Second, func() bool {
		return f.count(t, `SELECT count(*) FROM batches WHERE job_id=$1`, first.JobID) == 1
	})

	// The re-dispatch: same job, actor and zone, a fresh event id and occurrence,
	// exactly what jobs' ReplayAs enqueues from the stored row.
	redispatch := first
	redispatch.ID = uuid.NewString()
	redispatch.OccurredAt = time.Now().UTC()

	f.publish(t, v1.JobsExchange, v1.JobRequestedType, redispatch)
	f.waitFor(t, "the re-emitted completion", 30*time.Second, func() bool {
		return f.count(t, `SELECT count(*) FROM outbox WHERE (payload->>'job_id')::uuid=$1 AND published_at IS NOT NULL`, first.JobID) == 2
	})

	if n := f.count(t, `SELECT count(*) FROM batches WHERE job_id=$1`, first.JobID); n != 1 {
		t.Fatalf("batches for the job = %d, want exactly one: a re-dispatch must never create a batch", n)
	}
	var storedBatchID string
	if err := f.db.QueryRow(f.ctx, `SELECT id::text FROM batches WHERE job_id=$1`, first.JobID).Scan(&storedBatchID); err != nil {
		t.Fatalf("read the stored batch: %v", err)
	}

	published := f.collect(t, 2, 20*time.Second)
	if len(published) != 2 {
		t.Fatalf("completions published = %d, want two: the re-dispatch must not be swallowed", len(published))
	}
	seen := map[string]bool{}
	for _, event := range published {
		if event.BatchID != storedBatchID {
			t.Fatalf("completion names batch %q, want the stored %q", event.BatchID, storedBatchID)
		}
		if event.Type != v1.BatchPublishedType || event.JobID != first.JobID || event.ActorID != first.ActorID || event.ZoneID != first.ZoneID {
			t.Fatalf("completion does not copy the request envelope: %+v", event)
		}
		if event.TraceID != first.TraceID {
			t.Fatalf("completion lost the request trace: %+v", event)
		}
		seen[event.ID] = true
	}
	if len(seen) != 2 {
		t.Fatalf("completions carry %d distinct event ids, want two", len(seen))
	}
}

// TestTransportPublicationRollsBackWithTheBatch is the ordering half: the
// completion and the batch commit together, so a publication that fails inside
// the transaction leaves no effect on the wire, and the event is dead-lettered as
// permanent instead of being retried into a second effect.
func TestTransportPublicationRollsBackWithTheBatch(t *testing.T) {
	f := newRiskTransportFixture(t)
	f.runBroker(t)
	baseline := f.deadLetterDepth(t)
	failed := f.request(transportUnknownZone)

	f.publish(t, v1.JobsExchange, v1.JobRequestedType, failed)

	f.waitFor(t, "the refused delivery to be dead-lettered", 30*time.Second, func() bool {
		return f.deadLetterDepth(t) == baseline+1
	})
	if n := f.count(t, `SELECT count(*) FROM batches WHERE job_id=$1`, failed.JobID); n != 0 {
		t.Fatalf("batches for the refused job = %d, want none", n)
	}
	if n := f.count(t, `SELECT count(*) FROM outbox WHERE (payload->>'job_id')::uuid=$1`, failed.JobID); n != 0 {
		t.Fatalf("effects for the refused job = %d, want none", n)
	}
	if n := f.count(t, `SELECT count(*) FROM inbox WHERE id=$1`, failed.ID); n != 0 {
		t.Fatalf("inbox rows for the refused event = %d, want none: the gate row is rolled back", n)
	}
	if events := f.collect(t, 1, 2*time.Second); len(events) != 0 {
		t.Fatalf("the broker received %d completions for a transaction that failed, want none", len(events))
	}

	// Positive control: with the same consumer and relay, a valid publication does
	// reach the wire, so the zero above is a rollback rather than a dead consumer.
	accepted := failed
	accepted.ID = uuid.NewString()
	accepted.ZoneID = transportZone
	f.publish(t, v1.JobsExchange, v1.JobRequestedType, accepted)
	f.waitFor(t, "the control completion", 30*time.Second, func() bool {
		return f.count(t, `SELECT count(*) FROM outbox WHERE (payload->>'job_id')::uuid=$1 AND published_at IS NOT NULL`, accepted.JobID) == 1
	})
	if events := f.collect(t, 1, 20*time.Second); len(events) != 1 || events[0].JobID != accepted.JobID {
		t.Fatalf("the control completion did not arrive: %+v", events)
	}
}

// TestTransportPublishRollsBackWhenTheBrokerRefuses is the publication half of
// the rollback rule, observed where it happens: an outbox row the broker refuses
// to route must stay pending and unmarked, the relay must not skip it in favour
// of a later row, and once the routing is fixed the same row must be published.
// No effect is lost and none is claimed before the broker accepted it.
func TestTransportPublishRollsBackWhenTheBrokerRefuses(t *testing.T) {
	f := newRiskTransportFixture(t)
	broker := &Broker{DB: f.db, URL: f.risk}
	conn, err := amqp.DialConfig(f.risk, broker.dialConfig())
	if err != nil {
		t.Fatalf("dial the isolated broker: %v", err)
	}
	defer conn.Close()

	// An unroutable key: the risk exchange has no binding for it, so the broker
	// returns the message under mandatory routing.
	unroutable := transportOutboxEvent(f.request(transportZone))
	f.insertOutbox(t, unroutable, v1.BatchPublishedType+".unroutable")
	routable := transportOutboxEvent(f.request(transportZone))
	t.Cleanup(func() {
		// Leave the disposable outbox as it was found. A row still pending after a
		// failure would block the head of every later session, so this cleanup is part
		// of the repeatability the unit requires, not a convenience.
		for _, id := range []string{unroutable.ID, routable.ID} {
			if _, err := f.db.Exec(f.ctx, `UPDATE outbox SET published_at=now() WHERE id=$1 AND published_at IS NULL`, id); err != nil {
				t.Errorf("clear the fixture's pending effect: %v", err)
			}
		}
	})
	if _, err := broker.publishOne(f.ctx, conn); err == nil {
		t.Fatal("publishing an unroutable effect was not refused by the broker")
	}
	if n := f.pendingOutbox(t, unroutable.JobID); n != 1 {
		t.Fatalf("pending effects = %d, want the refused one to stay pending", n)
	}
	if published := broker.Published.Load(); published != 0 {
		t.Fatalf("published counter = %d after a refused publication, want 0", published)
	}

	// A routable row queued behind it must not overtake it: the head of the outbox
	// stays the head until it is published.
	f.insertOutbox(t, routable, v1.BatchPublishedType)
	if _, err = broker.publishOne(f.ctx, conn); err == nil {
		t.Fatal("the relay skipped the refused head of the outbox and published a later row")
	}
	if n := f.pendingOutbox(t, routable.JobID); n != 1 {
		t.Fatalf("the later effect was published while the refused head was pending (pending=%d)", n)
	}

	// Fix the routing exactly as an operator would after the misconfiguration, and
	// the same rows publish in creation order.
	if _, err = f.db.Exec(f.ctx, `UPDATE outbox SET routing_key=$2 WHERE id=$1`, unroutable.ID, v1.BatchPublishedType); err != nil {
		t.Fatalf("fix the routing key: %v", err)
	}
	for i := 0; i < 2; i++ {
		found, publishErr := broker.publishOne(f.ctx, conn)
		if !found || publishErr != nil {
			t.Fatalf("publication %d after the fix: found=%v err=%v", i+1, found, publishErr)
		}
	}
	if published := broker.Published.Load(); published != 2 {
		t.Fatalf("published counter = %d, want 2", published)
	}
	if found, err := broker.publishOne(f.ctx, conn); found || err != nil {
		t.Fatalf("an empty outbox returned found=%v err=%v, want no work", found, err)
	}

	events := f.collect(t, 2, 20*time.Second)
	if len(events) != 2 {
		t.Fatalf("wire messages = %d, want the two effects in order", len(events))
	}
	if events[0].ID != unroutable.ID || events[1].ID != routable.ID {
		t.Fatalf("wire order = %q then %q, want the outbox order %q then %q", events[0].ID, events[1].ID, unroutable.ID, routable.ID)
	}
}

// transportOutboxEvent turns a request into the completion the relay would
// publish for it. Only the identity fields matter here: these cases assert
// publication bookkeeping, not the assessment.
func transportOutboxEvent(request v1.Event) v1.Event {
	event := request
	event.Type = v1.BatchPublishedType
	event.BatchID = uuid.NewString()
	event.OccurredAt = time.Now().UTC()
	return event
}

func (f *riskTransportFixture) insertOutbox(t *testing.T, event v1.Event, routingKey string) {
	t.Helper()
	body, err := json.Marshal(event)
	if err != nil {
		t.Fatalf("marshal the outbox payload: %v", err)
	}
	if _, err = f.db.Exec(f.ctx, `INSERT INTO outbox(id,routing_key,payload) VALUES($1,$2,$3)`, event.ID, routingKey, body); err != nil {
		t.Fatalf("insert the outbox row: %v", err)
	}
}
