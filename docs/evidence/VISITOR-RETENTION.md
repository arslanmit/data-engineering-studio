# Local visitor retention verification

Verified on December 16, 2026 at 04:45 UTC with disposable SQLite stores.

| Policy | Verified behavior |
| --- | --- |
| After processing | Acknowledgement removes raw payload. An identical resend after opening a new connection is recognized. A modified resend conflicts. An unacknowledged payload expires after 24 hours when purged. |
| 24 hours | The default uses first acceptance time. Older databases migrate in place to this policy and preserve existing events. |
| Seven days | An expired grant rejects replay after 24 hours. Raw data is removed by purge at seven days after acceptance. |

A processed receipt holds only the consent-token hash, event ID, and payload digest until the grant expires or is revoked. It is metadata associated with the local grant. Expiry cleanup requires explicit purge. Revocation removes both raw records and processed receipts for that grant.

Run `python -m unittest discover -s tests -v`, `python -m pipeline.visitor --retention after_processing`, or `python -m pipeline.visitor --retention 7d`. The 51-test suite passed, including policy boundaries, migration, replay after deletion, receipt purge, and withdrawal. The local CLI can purge an existing visitor file with `python -m pipeline.visitor --purge-db FILE`. Browser consent, scheduled cleanup, backups, and public intake remain outside this verification.
