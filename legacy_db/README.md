# legacy_db: a stored procedure from the old system

Lab material for the stored-procedure exercise. Nothing in this folder runs: there is no database to connect to, and no Docker. Python 3.11 and the app's `requirements.txt` are all the exercise needs.

The story: before this app, profile changes came from a nightly member directory export. A SQL Server stored procedure loaded them into the `user` table. The logic now has to move into the app, and nobody wrote tests for it.

| File | What it is |
| ---- | ---------- |
| `procs/dbo.usp_SyncUserProfiles.sql` | The procedure, as it ran every night |
| `schema.sql` | The tables it reads and writes, and the database's collation |
| `fixtures/set01.json` to `set04.json` | Four runs of the procedure: the tables before the run, and what the procedure produced |

## Fixture format

Each `fixtures/setNN.json` has:

- `as_of`: the time of the run (the procedure's `@AsOf`).
- `given.user`: the `user` table before the run (`id`, `username`, `email`, `about_me`).
- `given.outbound_notification`: notices already sent or queued (`user_id`, `status`, `queued_at`).
- `given.staging`: the rows in `staging.UserProfileUpdate`, in `stage_id` order.
- `expected.result`: the one row the procedure returns.
- `expected.user`: the `user` table after the run, by `id`.
- `expected.rejects`: rows written to `dbo.UserProfileReject`, by `stage_id`.
- `expected.history`: rows written to `dbo.UserProfileHistory`, by `user_id`, then `field`.
- `expected.notifications`: notices the run queued, by `user_id`.

Run IDs and timestamps written by the procedure are left out, because they change on every run.
