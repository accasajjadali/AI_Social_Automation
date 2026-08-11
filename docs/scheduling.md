# Desktop publishing schedules

Desktop schedules are durable, local, one-time UTC intents with the original
IANA timezone retained for display. A local time must be future, unambiguous,
and use a valid IANA zone. Equal due times are ordered by schedule ID.

On each explicit composition-owned scheduler tick, pending due schedules are
claimed in a bounded batch and enqueue exactly one durable queue identity. A
future, cancelled, completed, failed, or already-dispatched schedule is never
enqueued again. Overdue pending work uses a one-time **catch-up** policy: the
next tick queues it once. A stale claim is returned to pending after five
minutes; queue identity makes recovery/restart idempotent.

The scheduler has no widget-owned thread or wall-clock sleep. Shutdown stops
new ticks and leaves claimed/pending state recoverable. Queue write failures
return the schedule to pending. Desktop composition currently supplies an
offline-failing preflight and disabled publishing adapters, so scheduling never
causes remote publication. No schedule record contains credentials, tokens,
raw adapter output, or post payload secrets.
