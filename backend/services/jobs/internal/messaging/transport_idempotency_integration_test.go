package messaging

// BH-10, AMQP transport half: duplicate and reordered completions driven through
// a real broker and this service's real consumer.
//
// The persistence slice measured Store.Complete directly. This one measures the
// same rules where the broker is involved: the same completion delivered twice,
// a completion that names a foreign batch after the job already reached its
// outcome, and a completion for a job this service never stored. Every case
// skips without the three isolated targets, and a skip is not a pass.
//
// The targets are guarded: only the disposable vhost, reached with the service
// identity (and, for the test's own peer, with the peer identity), on loopback
// or the compose alias, and only the disposable jobs_test database with
// jobs_app.

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	v1 "firewatch.local/contracts/events/v1"
	"firewatch.local/jobs/internal/repository"
	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgxpool"
	amqp "github.com/rabbitmq/amqp091-go"
)

const (
	// transportZone is the zone the existing repository fixtures use. Jobs does
	// not resolve it against a catalogue; the completion carries the stored zone.
	transportZone = "valparaiso-demo"
)

// jobsTransportFixture is one disposable database, the two broker identities and
// the store the consumer writes through.
type jobsTransportFixture struct {
	ctx   context.Context
	db    *pgxpool.Pool
	store repository.Store
	jobs  string // the identity under test: this service
	peer  string // the peer identity: the test plays risk's side of the contract
}

func newJobsTransportFixture(t *testing.T) jobsTransportFixture {
	t.Helper()
	jobsURL := isolatedAMQPURL(t, isolatedAMQPURLKey, isolatedJobsIdentity)
	peerURL := isolatedAMQPURL(t, isolatedAMQPPeerURLKey, isolatedRiskIdentity)
	pool, closePool := isolatedPool(t)
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	t.Cleanup(cancel)
	t.Cleanup(closePool)

	var database, role string
	if err := pool.QueryRow(ctx, `SELECT current_database(), current_user`).Scan(&database, &role); err != nil {
		t.Fatalf("verify the connected target: %v", err)
	}
	if database != isolatedJobsDatabase || role != isolatedJobsRole {
		t.Fatalf("connected to %q as %q, want %q as %q", database, role, isolatedJobsDatabase, isolatedJobsRole)
	}

	f := jobsTransportFixture{ctx: ctx, db: pool, store: repository.Store{DB: pool}, jobs: jobsURL, peer: peerURL}
	// Each queue is purged with the identity that may configure it, so a message
	// from an earlier case can never be counted as this case's effect.
	f.purge(t, jobsURL, v1.JobsQueue)
	f.purge(t, peerURL, v1.RiskQueue)
	return f
}

// runBroker starts the real consumer and relay and joins it on cleanup.
func (f *jobsTransportFixture) runBroker(t *testing.T) *Broker {
	t.Helper()
	broker := &Broker{DB: f.db, URL: f.jobs, Handle: f.store.Complete, Fail: f.store.Fail}
	ctx, cancel := context.WithCancel(f.ctx)
	done := make(chan struct{})
	go func() {
		defer close(done)
		broker.Run(ctx)
	}()
	t.Cleanup(func() {
		cancel()
		select {
		case <-done:
		case <-time.After(30 * time.Second):
			t.Error("the broker session did not stop within 30s")
		}
	})
	f.waitFor(t, "broker ready", 30*time.Second, func() bool { return broker.Ready.Load() })
	return broker
}

func (f *jobsTransportFixture) dial(t *testing.T, url string) *amqp.Connection {
	t.Helper()
	conn, err := amqp.Dial(url)
	if err != nil {
		t.Fatalf("dial the isolated broker: %v", err)
	}
	t.Cleanup(func() { conn.Close() })
	return conn
}

func (f *jobsTransportFixture) purge(t *testing.T, url, queue string) {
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

// publishCompletion delivers one completion the way risk would: to risk's own
// exchange, with risk's identity, durably.
func (f *jobsTransportFixture) publishCompletion(t *testing.T, event v1.Event) {
	t.Helper()
	body, err := json.Marshal(event)
	if err != nil {
		t.Fatalf("marshal the completion: %v", err)
	}
	conn := f.dial(t, f.peer)
	ch, err := conn.Channel()
	if err != nil {
		t.Fatalf("publish channel: %v", err)
	}
	defer ch.Close()
	if err = ch.PublishWithContext(f.ctx, v1.RiskExchange, v1.BatchPublishedType, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		MessageId:    event.ID,
		Type:         event.Type,
		Body:         body,
	}); err != nil {
		t.Fatalf("publish the completion: %v", err)
	}
}

// createJob stores one queued job through the production writer.
func (f *jobsTransportFixture) createJob(t *testing.T) (repository.Job, string) {
	t.Helper()
	actor := "transport-" + uuid.NewString()
	job, err := f.store.Create(f.ctx, actor, uuid.NewString(), transportZone, uuid.NewString())
	if err != nil {
		t.Fatalf("create the job: %v", err)
	}
	return job, actor
}

// completion builds the risk.batch.published.v1 delivery from the stored row, the
// way the producer does, so the event and the row cannot drift inside the test.
func (f *jobsTransportFixture) completion(job repository.Job, actor, batchID string) v1.Event {
	event := v1.Event{
		ID:          uuid.NewString(),
		Type:        v1.BatchPublishedType,
		OccurredAt:  time.Now().UTC(),
		TraceID:     uuid.NewString(),
		JobID:       job.ID,
		ActorID:     actor,
		ZoneID:      job.ZoneID,
		BatchID:     batchID,
		RequestedAt: job.RequestedAt,
		Demo:        true,
	}
	if job.ScenarioID != nil {
		event.ScenarioID = *job.ScenarioID
	}
	if job.EvaluatedAt != nil {
		instant := *job.EvaluatedAt
		event.EvaluatedAt = &instant
	}
	return event
}

func (f *jobsTransportFixture) count(t *testing.T, query string, args ...any) int {
	t.Helper()
	var n int
	if err := f.db.QueryRow(f.ctx, query, args...).Scan(&n); err != nil {
		t.Fatalf("count: %v", err)
	}
	return n
}

// deadLetterDepth reads this consumer's dead-letter companion through a passive
// declare, the same observation the broker's readiness uses.
func (f *jobsTransportFixture) deadLetterDepth(t *testing.T) int64 {
	t.Helper()
	conn := f.dial(t, f.jobs)
	ch, err := conn.Channel()
	if err != nil {
		t.Fatalf("dead-letter channel: %v", err)
	}
	defer ch.Close()
	q, err := ch.QueueDeclarePassive(v1.JobsQueue+".dead", true, false, false, false, nil)
	if err != nil {
		t.Fatalf("read the dead-letter queue: %v", err)
	}
	return int64(q.Messages)
}

// mustPublished fails unless the stored row reached its terminal state with the
// expected batch.
func (f *jobsTransportFixture) mustPublished(t *testing.T, jobID, batchID string) {
	t.Helper()
	stored, err := f.store.Get(f.ctx, jobID)
	if err != nil {
		t.Fatalf("read the stored job: %v", err)
	}
	if stored.State != "published" {
		t.Fatalf("state = %q, want published", stored.State)
	}
	if stored.BatchID == nil || *stored.BatchID != batchID {
		t.Fatalf("batch_id = %v, want the completion's %s", stored.BatchID, batchID)
	}
}

// waitPublished waits for the delivery the broker handed the consumer to reach
// its terminal state. The publish call returns as soon as the broker accepted the
// message, so the effect is observed, never assumed from the send.
func (f *jobsTransportFixture) waitPublished(t *testing.T, jobID, batchID string) {
	t.Helper()
	f.waitFor(t, "the job to reach published", 30*time.Second, func() bool {
		stored, err := f.store.Get(f.ctx, jobID)
		return err == nil && stored.State == "published" && stored.BatchID != nil && *stored.BatchID == batchID
	})
}

func (f *jobsTransportFixture) waitFor(t *testing.T, what string, timeout time.Duration, condition func() bool) {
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

// TestTransportRedeliveryAppliesOneEffect is the broker-driven duplicate: the
// same completion handed to the consumer twice. The inbox primary key must absorb
// the second delivery, and the job must end with one audit row and one state
// change, not two.
func TestTransportRedeliveryAppliesOneEffect(t *testing.T) {
	f := newJobsTransportFixture(t)
	f.runBroker(t)
	baseline := f.deadLetterDepth(t)
	job, actor := f.createJob(t)
	event := f.completion(job, actor, uuid.NewString())

	f.publishCompletion(t, event)
	f.publishCompletion(t, event)

	f.waitPublished(t, job.ID, event.BatchID)
	// A bounded settle window: everything the consumer needed to do must already be
	// done, and a second delivery must add nothing.
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		if n := f.count(t, `SELECT count(*) FROM audit WHERE job_id=$1 AND action='batch.published'`, job.ID); n != 1 {
			t.Fatalf("batch.published audit rows = %d, want exactly one for two deliveries of one event id", n)
		}
		time.Sleep(50 * time.Millisecond)
	}
	if n := f.count(t, `SELECT count(*) FROM inbox WHERE id=$1`, event.ID); n != 1 {
		t.Fatalf("inbox rows for the redelivered completion = %d, want exactly one", n)
	}
	if n := f.count(t, `SELECT count(*) FROM jobs WHERE id=$1 AND state='published'`, job.ID); n != 1 {
		t.Fatalf("published rows for the job = %d, want one", n)
	}
	if depth := f.deadLetterDepth(t); depth != baseline {
		t.Fatalf("dead-letter depth = %d, want the baseline %d: a duplicate is absorbed, never dead-lettered", depth, baseline)
	}
}

// TestTransportReorderedCompletionIsPermanentAndLeavesNoPartialState is the
// reordered delivery the inbox cannot stop: a completion that names a batch the
// job does not carry, arriving after the job reached its outcome. It must be
// refused permanently, leave the stored row and its audit untouched, and leave no
// inbox gate row behind - the gate is written first, so its absence is the
// rollback evidence.
func TestTransportReorderedCompletionIsPermanentAndLeavesNoPartialState(t *testing.T) {
	f := newJobsTransportFixture(t)
	f.runBroker(t)
	baseline := f.deadLetterDepth(t)
	job, actor := f.createJob(t)
	first := f.completion(job, actor, uuid.NewString())
	f.publishCompletion(t, first)
	f.waitPublished(t, job.ID, first.BatchID)

	reordered := f.completion(job, actor, uuid.NewString())
	f.publishCompletion(t, reordered)

	f.waitFor(t, "the reordered completion to be dead-lettered", 30*time.Second, func() bool {
		return f.deadLetterDepth(t) == baseline+1
	})
	f.mustPublished(t, job.ID, first.BatchID)
	if n := f.count(t, `SELECT count(*) FROM audit WHERE job_id=$1 AND action='batch.published'`, job.ID); n != 1 {
		t.Fatalf("batch.published audit rows = %d, want the stored one only", n)
	}
	if n := f.count(t, `SELECT count(*) FROM inbox WHERE id=$1`, reordered.ID); n != 0 {
		t.Fatalf("inbox rows for the refused completion = %d, want none: the gate row must roll back", n)
	}
}

// TestTransportCompletionForAnUnknownJobLeavesNoPartialState covers the other
// permanent refusal a reordered stream produces: a completion for a job this
// service never stored. It is dead-lettered once and leaves neither a gate row nor
// a job row.
func TestTransportCompletionForAnUnknownJobLeavesNoPartialState(t *testing.T) {
	f := newJobsTransportFixture(t)
	f.runBroker(t)
	baseline := f.deadLetterDepth(t)
	unknown := repository.Job{ID: uuid.NewString(), ZoneID: transportZone, RequestedAt: time.Now().UTC()}
	event := f.completion(unknown, "transport-"+uuid.NewString(), uuid.NewString())

	f.publishCompletion(t, event)

	f.waitFor(t, "the unknown job's completion to be dead-lettered", 30*time.Second, func() bool {
		return f.deadLetterDepth(t) == baseline+1
	})
	if n := f.count(t, `SELECT count(*) FROM inbox WHERE id=$1`, event.ID); n != 0 {
		t.Fatalf("inbox rows for the unknown job's completion = %d, want none", n)
	}
	if n := f.count(t, `SELECT count(*) FROM jobs WHERE id=$1`, event.JobID); n != 0 {
		t.Fatalf("job rows for an unknown job = %d, want none", n)
	}
	if n := f.count(t, `SELECT count(*) FROM audit WHERE job_id=$1`, event.JobID); n != 0 {
		t.Fatalf("audit rows for an unknown job = %d, want none", n)
	}
}
