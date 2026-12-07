# Current data cutover

The runtime producer publishes to `seerapi-data-latest`. The verified digest
is `seerapi-data-verified.sha256`. Publication checks SQLite integrity, the
required tables and columns, schema fingerprint, and content digests. A runtime
schema version is no longer written.

Before enabling this on main, seed the current runtime release with the
verified predecessor and its portrait assets. Copy the verified pipeline
checkpoint to the `current` namespace and verify it against the published
database. Update all live consumers, Pages and the catch-up probe together.
Current consumer builds that require the old version field must be migrated
before the unnumbered database replaces their data source.

Keep the existing historical releases and period-bound maintenance snapshots
with their original checksums. Their original tags and metadata identify
historical inputs, not valid alternative runtime feeds. Do not delete an old
runtime release until production consumers have passed the cutover.

## History audit

- `54ac2d5` introduces database metadata and verification coverage.
- The change originating in `d91ff6d` adds structured effect icon references,
  models, and resolution tests.
- `09aac05` adds a structural-effect exclusion gate, while `65882c3` changes
  release verification and the weekly baseline workflow.
- `175fd9e` integrates effect artwork and release checks across both parents.

These are functional changes, not standalone version bumps. The candidate
keeps their ancestry and removes obsolete runtime version handling in a new
commit.
