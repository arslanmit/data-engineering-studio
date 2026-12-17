# Local Presenter View verification

On December 16, 2026, Chromium verified the opt-in Presenter View. The default server returns 404 for the presenter route. After enabling it, 3-, 10-, and 30-minute selections exposed one, three, and seven ordered demo links. The timer supported start, pause, resume, and reset using the browser clock. Challenge Mode opened SQL and Python exercise links with challenge mode enabled. The SQL exercise test verified that its challenge response omitted expected output and the UI kept that output hidden. Practice mode still showed the expected result.

The 59 Python tests and ten local studio Chromium tests passed. Run `python -m web.server --presenter` and open `http://127.0.0.1:18765/presenter`. Controls apply locally in the current tab. Challenge Mode is a demonstration setting; the repository exercises and fixtures are public. Remote guest requests, access roles, private tests, and protected remote execution remain pending.

## Local guest proposal rehearsal

On December 16, 2026 at 05:14 UTC, two isolated Chromium contexts exercised invitation, guest proposal, presenter approval, and guest status. Only the presenter received the approved scenario link. Unit tests rejected guest keys on presenter actions, blocked a second proposal, and covered expiry, replacement and rejection.

Start with `python -m web.server --interview-key-file demo-output/presenter.key` after creating the parent directory. Use a new key-file path for every server process. The key file is created with owner-only permissions. Enter its contents on the presenter page, create an invitation, and open the guest link in a separate browser profile. The invitation expires after 15 minutes and allows one proposal. The service binds to loopback, keeps session state in memory, and exposes only the proposal and approval flow under these roles. The existing local demo routes are independent of these permissions.

The first browser run found a name collision between scripts. Loading the guest controls as a JavaScript module resolved it. On retest, 62 Python tests and 11 Chromium studio tests passed. This is a same-computer rehearsal. Network guest access and protected execution on another device remain open.

## Guest-only LAN preview

On December 16, 2026, a temporary process served a guest listener on the Mac's private IPv4 address and a presenter listener on loopback at the same port. An HTTP probe from the host reached the private address, submitted a proposal, and read its approved status. Approval sent to the LAN address returned 404 even with the presenter key. The actual approval succeeded through loopback. The temporary process was stopped afterward.

The Chromium suite used separate browser contexts and separate listeners. The guest listener exposed the guest page and only the proposal and status actions. Presenter UI, database fixtures, SQL execution, approval and visitor ingestion probes returned 404 on that listener. All 62 Python and 11 studio Chromium tests passed locally. A separate physical device was unavailable for verification.

Enable for a trusted local network with `python -m web.server --interview-key-file NEW_KEY_FILE --guest-lan-host LAN_IPV4`. Presenter View stays on `127.0.0.1`; generated guest links use the private address and the same port by default. This preview uses HTTP and the invite expires after 15 minutes. Public internet hosting and protected remote execution are outside this preview.

## Protected remote exercises

On December 17, 2026, Chromium at 320 px dispatched Scala and Terraform from the loopback Presenter panel to fresh hosted Ubuntu runners. Each run checked out the public repository, copied the fixed exercises into a disposable directory, and verified removal after execution. The web tests returned HTTP 403 for guest attempts to start, read or cancel a run. The guest-only LAN listener returned HTTP 404 for its dispatch route.

| Case | Observed result |
| --- | --- |
| [Scala](https://github.com/arslanmit/data-engineering-studio/actions/runs/50082859601) | Passed. All seven packet decisions matched Python and the workspace was removed. |
| [Terraform](https://github.com/arslanmit/data-engineering-studio/actions/runs/50083104367) | Passed. Local lifecycle checks passed and the workspace was removed. |
| [Deadline rehearsal](https://github.com/arslanmit/data-engineering-studio/actions/runs/50082621845) | The fixed sleep exceeded its two-second limit. The run failed as expected and workspace removal passed. |
| [Cancellation rehearsal](https://github.com/arslanmit/data-engineering-studio/actions/runs/50082621536) | Cancellation was requested during the running step. GitHub marked it cancelled and workspace removal passed. |

The timeout and cancellation rehearsals use a fixed wait command in the same workflow to exercise those paths. Only the two standard exercise profiles are available through the Presenter panel. The first dispatch exposed a workflow context error. After correcting the scratch path, the first Scala run reported an unavailable sbt artifact at one Maven Central endpoint. Adding the alternate endpoint enabled the passing Scala run.
