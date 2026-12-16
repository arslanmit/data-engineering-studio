# Local visitor intake verification

Verified on December 15, 2026 at 21:57–21:58 UTC using local SQLite and fictional events.

Run `python -m pipeline.visitor`. The example opens a disposable visitor database, attempts ingestion without a grant, creates an explicit grant, accepts one event, and reopens the database to exercise replay.

| Case | Observed result |
| --- | --- |
| No grant or unknown token | Consent required, zero rows |
| Explicit grant plus valid event | Accepted, one row labeled visitor |
| Identical event after reopening SQLite | Duplicate, original row and acceptance timestamp preserved |
| Same event ID with a changed outcome | Conflict, one original row preserved |
| Withdrawal | Grant closed and its rows removed atomically |
| Replay after withdrawal | Consent required |
| Purge at first acceptance plus 24 hours | One expired raw row removed |
| Check separate synthetic database | Three records, source synthetic |

The 47-test suite covers five new consent and replay cases, including missing consent, malformed payload, future and pre-consent capture, stable replay, isolated withdrawal, and expiration. The local library stores a hash of the disposable grant token. The event payload is restricted to a random event ID, mission, outcome, and capture timestamp.

The 24-hour grant is an initial local policy. Raw retention is counted from first acceptance. Replay does not extend it. Expiry cleanup requires an explicit purge call. This is a database-level deletion check. Browser consent, a scheduled purge, alternative retention durations, and public or live ingestion require separate work.

## Browser consent lab

On December 16, 2026 at 04:51 UTC, Chromium at 320 and 1366 px verified that send is disabled before opt-in. Explicit consent persisted the selected seven-day policy. Two submissions left one visitor row, and withdrawal reduced it to zero. Direct checks confirmed a disabled backend returns 404 and a request from a different origin returns 403 before opening the database.

Start `python -m web.server --visitor-db demo-output/visitors.sqlite3` and open `http://127.0.0.1:18765/consent`. The example is a separate English-language lab for a fictional event. The grant is held in the current tab, so withdraw consent before reloading or closing it. Purge and processing acknowledgement remain separate operations. Public Pages still have no intake connection.

## Retry after a connection interruption

On December 16, 2026 at 04:57 UTC, Chromium queued an explicitly submitted sample while offline. The first reconnect wrote one row, but the test dropped the response. The next reconnect retried the same ID and got a duplicate result. A pending withdrawal replaced the queued sample, blocked additional sends, and removed the existing row on reconnect. With the browser clock moved forward beyond 24 hours, reconnect cleared the expired sample without inserting a row.

The demo stores one pending action in the current tab. Reloading or closing the tab clears it. The public Pages site remains disconnected from local intake.
