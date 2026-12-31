# 3. The queue lives in PostgreSQL, with a doorbell

Date: 2026-12-31. Status: accepted.

## Context

One desktop at home does the heavy work. It is often off, and its owner plays on it. It may never open a port, so it
has to come and ask. Jobs take a quarter of an hour, there will be a handful a day, and none may be lost or done twice.

## Decision

**A `jobs` table, taken with `FOR UPDATE SKIP LOCKED`.** No Redis or Celery to run and back up.

- **A job is lent, not given.** Each loan has a random id and lasts 120 s. The worker renews it every 20 s, and says how
  far it is. If the worker dies, the loan runs out and the job goes back to the queue. An answer that carries an old
  loan is refused, so two workers cannot finish the same job.
- **Giving a job back is free.** When a game starts, memory runs short or somebody runs `dentro pause`, the worker
  returns the job, and it does not count as a try. Failures of ours count, up to three. A bad recording fails at once,
  because trying again would give the same result.
- **The computer belongs to whoever is sitting at it.** The worker only starts with 8 GB of memory free, and leaves if
  1.5 are left. If memory runs out all the same, Linux closes the containers of the worker first.
- **Work resumes where it was.** Each step writes to a folder of its own and is renamed when it ends. The next try finds
  the finished steps. The folder goes when the job ends, or when the owner deletes the place.

**A doorbell in the storage.** Databases with a free plan charge by the hour they are awake, and a worker that asks every
ten seconds would never let them sleep. So the API changes a small object, `queue/bell`, whenever there may be work. The
worker says which bell it heard last. If it is still the same one, the API answers without waking the database. Once an
hour it looks anyway, which also runs the clean-up.

## Consequences

- With nothing to do, ten seconds of delay cost one request to the storage.
- If the bell cannot be rung, a job waits up to an hour. It is never lost.
- The queue is as durable as the rest of the data, and a job and its place change in the same transaction.
- Checked against a real PostgreSQL: with six workers asking at once for four jobs, each job went to one of them.
