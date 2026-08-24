# Reference scheduler comparison

Reference reviewed: [Anil-matcha/Free-AI-Social-Media-Scheduler](https://github.com/Anil-matcha/Free-AI-Social-Media-Scheduler) (MIT).

## Useful ideas carried into AI Media Studio

- Explicit YouTube audience classification ("made for kids") is now persisted,
  validated, exposed by the CLI, and sent to the official YouTube transport.
- Publishing history now surfaces the sanitized remote publication identifier
  after success or the existing safe failure reason after failure.
- Existing retry, cancellation, schedule, multi-account, status, and published
  result records were retained because AI Media Studio already implements them.

## Deliberately not imported

The reference project's live publishing currently relies on MuAPI and includes
Stripe credits and PostgreSQL/Prisma infrastructure. Its Facebook and Instagram
publishing are marked as future work. AI Media Studio keeps its direct guarded
YouTube, Meta, and TikTok transports and therefore adds no MuAPI, Stripe, or
hosted database dependency.

No source file from the reference repository was copied. The implemented
changes are independent adaptations of product-level ideas. Existing safety
rules remain unchanged: source videos are preserved, exact-account checks
remain mandatory, and no upload or publication starts without the applicable
approval and platform gates.
