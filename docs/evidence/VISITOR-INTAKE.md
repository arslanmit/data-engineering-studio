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
