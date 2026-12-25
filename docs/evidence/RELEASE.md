# Orchestration and Release · S4

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/release.html) · [Recorded JSON](release.json) · [Program and guarantee](../../release/README.md)

Status: passed on 2026-12-25 (UTC). All nine checks pass for the final code at `6566668`, here and on GitHub Actions. The stage reviewer, Codex, failed two earlier versions. Its quota ended before it could repeat its review for the final code. The owner of the repository decided to close the stage without it. Claude agents that had not written the code did the [closing review](#closing-review).

## Acceptance check

```sh
.venv/bin/python -m release.acceptance
```

[Install the requirements and build the image](../../release/README.md#run-it) first. The command performs 28 runs in real containers with original synthetic data and a temporary directory. It took between 23 and 46 seconds here. The runs used Python 3.12.16 and dbt 1.11.7 on a local arm64 Docker engine. A run had 96 MB of memory, and the one with dbt 512 MB.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Incomplete window | Close both windows with whole, missing and edited loads in all 80 faulty combinations, and with each load alone without its last byte. Then deliver everything | 168 commands were refused. Each named exactly the bad loads and changed nothing in the artifacts, the ledger or the served files. Both windows passed afterwards. After that, 16 more bad deliveries were refused as well, each of them twice |
| Changed artifact | Change an approved artifact in 36 ways: its tables, its manifest, both so that they fit each other, the ledger, a lost or additional file, bytes that do not change a row, and a folder or a link in the place of a file. Do so at seven moments: before a release, while readers use it, and before a way back | All 252 changes were refused by name before a served file changed, and packaging again repaired each of them |
| Hidden change | Change it in eight ways that hardly show, for example with the old size and the old times, or with the rows in another order. Do so at four moments, also before the very first release, and try each command twice | All 32 changes were refused by name, also on the second try, and packaging again repaired each of them |
| Contradictory tables | Package eight sets of tables that contradict each other, for example with an award that counts twice. Try each set twice, before and after the right tables of its window | All 64 commands were refused, and the ledger stayed as it was |
| Damaged pointer | Damage the pointer in 17 ways, for example with JSON `null`, a link or another number, and try the next commands | All 102 commands were refused, and nothing changed |
| Previous artifact | Release windows 1 and 2, and go back. Release window 2 again, and withdraw three releases one after another. Damage the last of them before its withdrawal | Each time, the pointer named the release before, and readers got the bytes of its first release |
| Damaged current release | Damage or lose the entry in the ledger, the manifest, a table or the whole artifact of the release that readers see. Leave it with the next release, and with a restore | All 10 commands succeeded, and packaging again repaired what was damaged |
| Output | Work out the tables of each window from the raw pages and moves in plain Python. Compare them with every line that a separate reader found, with the manifest and with the pointer | 43 rows for window 1 and 48 for window 2, both right. The key of each award belongs to its own player at that time |
| Killed process | Kill each command before each of its changes to the file system, in the middle of each file that it writes, and at its end. Then repeat it twice | With one pointer, none of the 74 kills left a mixture. Each successor finished the release, and another repeat changed nothing |
| Failed write | Let each of these changes and writes fail once, as on a full disk | All 74 commands ended with an error. After 44 of them readers saw one whole release, and after 24 there was no release yet. The other 6 stopped the repair of a changed artifact: three before its first table was right again, and three before its second one. A repeat finished the work each time |
| Designs | Run all 16 designs with all 8 combinations of three faults. Compare each command, its status and what readers see with a prediction on paper | All 128 ended as predicted. 27 showed only whole, right releases, and 101 did not |
| Repeated and late commands | Repeat each finished command. Send old commands after a newer release. Name wrong releases in `publish` and `restore` | No file changed. Every command with a wrong number was refused |
| Input | Build the tables again with the dbt project of [stage S3](WAREHOUSE.md) | The four builds gave exactly the rows of `input/tables.jsonl`, and all 15 tests of the project passed each time |

The checks do not believe what the program says about itself. [How the check judges](../../release/README.md#how-the-check-judges) lists the witnesses.

### When an unsafe design looks right

19 of the 27 right combinations contain an unsafe choice. No fault had put that choice to the test. Only the safe design was right in all 8 combinations. One quiet run therefore says little about a design.

### What a dead switch leaves behind

Both switches release the same windows in the same order. The table counts what readers saw directly after each kill. The pointer map also repairs a damaged artifact, which the copies do not need. Those 11 kills are left out here.

| Switch | Kills | One whole release | Nothing yet | A part of the first release | Two releases mixed | A table cut off |
| --- | --- | --- | --- | --- | --- | --- |
| One pointer | 63 | 39 | 24 | 0 | 0 | 0 |
| Copied tables | 120 | 52 | 22 | 8 | 23 | 15 |

In 18 of the 52 kills, the copied tables were whole, but the pointer still named the release before them, or there was no pointer yet.

## Review outcome

### Stage review by Codex

Codex CLI 0.172.0 with `gpt-6.3-astra` reviewed two versions on 2026-12-24, with `gpt-6.2-sol` for some of the experiments. Claude started the sessions and wrote their tasks. They ran on the same Mac, each in a fresh clone with a new Python 3.12 environment, and Codex could write only inside that clone.

| Reviewed revision | Verdict |
| --- | --- |
| `4f358bc` | Fail, with seven findings that block the stage and three that do not |
| `a9d9130` | Fail, with five findings that block the stage and five that do not |
| `f638b5e` | None. The session stopped after its first steps, because the quota of the reviewer had ended |

All nine checks passed in each review, and Codex reproduced the acceptance text with its own code each time. The findings concern what happens beside that path.

In the first review, two findings were faults of the program. A pointer with JSON `null` counted as an empty store, so the next release became the first one. A pointer that named the current artifact as the previous one made a restore keep the withdrawn tables. The pointer now has a seal, the digest of its other fields. Three broken programs passed all checks: one added lines without a row, one compared only load 6 with the note, and one failed at the second way back. Edited evidence passed as well. The other findings: somebody could change an artifact between its check and the switch, which the README now excludes, the checks blamed two correct programs, and one promise about late commands was too strong.

In the second review, all ten findings were fixed or documented. Three more broken programs passed: one that reads CRLF as LF, one that gives an award the key of another player with the same team and date, and one that counts one row in an empty table. The validation of the evidence performed the program again in memory. It blamed two correct programs, and it cleaned up where a killed process cannot. It is gone. The validation now works out what follows from the recorded rows. The page ignored a pointer that did not fit its tables, compared a run with other faults, and read the wording of a refusal.

The third review never took place. Only the [automated review on GitHub](#automated-reviews-on-github) has read the later changes.

### Attacks by other agents

Six Claude agents tried to break the stage. They belong to the same model family as the owner, so they do not replace Codex. Each one had to reproduce what it reported.

- The first one read the first version before Codex and found 12 defects. A repeated command could take the readers back to an older window, which is why every command now names the release that it replaces. Most of the others were broken programs that passed. The check also blamed two correct programs, and one sentence in the README was wrong.
- The second one attacked the fixes of the first review and found 10. Most were broken programs that passed: one that never compared a page with its digest, one that accepted a window with a missing and a changed load together, one that checked an artifact only before its first release, one that tested only the tables of window 1, one that accepted numbers of future releases, and one that wrote the pointer in place after a restore.
- The third one used the page in a browser and found 14 problems. The most important ones: a part of the first release was called a mixture, an old verdict could stand under new choices because the story did not name its faults, and on a low window a click on the map of kills changed nothing in sight.
- The last three got the task of the third review, one for the program and its checks, one for the evidence and one for the page. They found no fault in the program, and 22 around it. They rated eight of them as serious.

These eight were:

- Tables that the tests had refused were approved on the second try.
- A window was no longer compared once it had passed.
- A restore was refused because the current release was the damaged one, so going back failed exactly when it was needed.
- A refused command deleted the artifact that readers were using.
- Files were written in their final place, where a kill leaves a part of them.
- A correct program was blamed, because Python also announces an attempt to create a folder that is there already.
- Edited evidence of the two maps could say that a finished restore showed the wrong tables.
- The page believed a command that reported success and did nothing.

The first five are mistakes in programs that passed every check. All 22 findings are fixed or named in the README. The reviewer's own programs were then tried again. Its broken ones are noticed, apart from one that does no harm. Of its 18 correct ones, 14 pass, and the README names the reasons for the other four.

### Closing review

On 2026-12-25, the owner of the repository decided to go on without Codex, as in [stage S2](INGESTION.md#closing-review). Three new Claude agents got the task of the third review for `18ef825`, which holds the program and the checks of `5b2729f`: one for the acceptance check, one for the checks, and one for the evidence and the page. A fourth agent repeated each of their 49 findings and tried to refute it. None of them had written any of the code. They belong to the same model family as the owner, so they do not replace Codex.

The first agent repeated the acceptance text with code of its own. Incomplete windows and changed artifacts were refused, and window 1 came back byte for byte. As long as nobody had damaged the served artifact, readers saw only whole releases after 4,125 placed kills, 1,534 kills at random moments and 9,411 random commands. The program was right. Its checks were not, so the agents failed the stage. 15 findings blocked it:

- Nine kinds of broken programs passed every check. They trusted a file because of its times, ignored the order of the rows or a row that was there twice, accepted on the second try what they had refused, could not leave a damaged release, gave the same rows another name in another order, removed an artifact that was still needed, wrote a file in its place, emptied another artifact through a link, or moved a file while its bytes were still in a buffer.
- Five kinds of correct programs were blamed: one that writes with `NamedTemporaryFile`, one that reports a time or `true` in its own words, one that sets the mode of its files again, one that names a changed table beside the changed ledger, and one that looks at an artifact before it compares the number of the release.
- The README promised more about edited evidence than the validation could see.

The checks now notice the programs behind these findings, and they accept these five kinds of correct ones. Other broken programs that the review had tried still pass. For example, one accepts two loads with swapped pages, one reads CRLF in a page as LF, one overlooks a hidden file in an artifact, and one does not read a restored artifact again when its release is repeated. Some correct habits are still blamed, and the README names them. The new run `every_retry` tries what nobody had tried. The review also found one small fault of the program: packaging took a link in the place of the served artifact away before the new folder was complete. Now it goes directly before the rename. The other findings are fixed too, or the README and the open gaps name them.

A fifth agent then checked these fixes. The new checks blamed three correct programs. Of twelve new variants of broken programs, ten passed, five of them with a realistic mistake. One sentence here and one in the README said too much. The three correct programs are accepted now, eight of the ten broken ones are noticed, and the sentences are corrected.

Two more agents looked at the final code. One of them reviewed `6566668` as a whole. In a fresh clone with a new Python 3.12 environment and real containers, all nine checks passed. The 28 runs took 23 seconds and gave the output digests of the published evidence. With code of its own, the agent worked out both windows from the raw pages, and readers got every byte of them. It tried 141 deliveries with missing or changed loads, 157 changed artifacts, 10 late or wrong commands and 12,355 changes of a single byte, and the program refused all of them. It killed the program 5,630 times on macOS and Linux. Readers never saw a mixture of two releases, and each successor finished the work. Three kills left readers without tables until then, because they hit the one step that the [limits](../../release/README.md#limits) name. The agent passed the stage.

The other one checked the last fixes and this record. The README allowed three habits of correct programs that the checks blame, and this record claimed too much about the checks. A further agent could not refute that. Both texts are corrected, and the code has not changed since the container run.

### Experiments of the owner

A script changed one place of `release.py` at a time: conditions, operators, constants, names, statements, their order and the handling of errors. It gave 4,426 different programs. 506 of them passed all checks at first, and 28 stopped the run. Most of the 506 do no harm, because they change only words, the order of files that nobody reads yet, or what happens after a power loss. The others showed gaps that two reviews had missed: programs that hide a failed write, follow a link in the place of a file or an artifact, keep unfinished files beside finished ones, remove old artifacts, or depend on the order in which loads and rows arrive. The checks now notice those that the script had found. The closing review found others.

`tests/test_release_checks.py` breaks the program 150 times and the supervisor 17 times. The check that is meant to notice did so each time. Twenty-seven changes that work in another way pass every check, for example read-only files, other names in the staging folder, a slow disk, and other words in a refusal.

One flaw of the tests came from outside this stage. Some browser tests hung on a busy computer. The local server let only five connections wait, and a page that lost one of its files waited for ever. The runner and the servers of the browser tests now let 64 wait.

### Automated reviews on GitHub

Codex also reviews pull requests on GitHub, with a quota of its own. It reads a change and runs nothing. In `4f358bc` it found the pointer with JSON `null`, which was already fixed by then. It had no finding for `f638b5e`. In the closing pull request it read `71c2ac3`, which holds the final code, and had no finding either. That is no stage review, because it repeats no check. Graphify did not review the first pull request.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S4. Owner: Claude (AI agent). Reviewer: Codex (AI agent) for two earlier versions, and other Claude agents for the closing review |
| Branch and base revision | `claude/s4-orchestration-release`, based on `f74a4cf`. For the closing review: `claude/build-plan-goster-59389c`, based on `18ef825` |
| New files | `release/`, `site/release*`, `tests/test_release_*`, `tests/release_*.py`, `docs/evidence/release.json` and this record |
| Changed files | `lakehouse/runner/server.py`, `scripts/build_site.py`, `.github/workflows/ci.yml`, the links in four pages and the number of jobs in five scripts of `site/`, the servers of the browser tests, two README files and the build plan |
| Interfaces affected | The local runner gains `/api/release` routes and lets 64 connections wait. A release now waits for a seventh job, `gate`, and the warehouse job also runs the acceptance check of this stage. No program of an earlier stage has changed, so its evidence stays valid |
| Reproduction | The command above. [Setup and environment](../../release/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](release.json) hold the code, input and output digests |
| Rollback | Revert the merge. The older runner ignores `.workspaces/projects/rewards-release/`, so delete that folder only if you no longer need it |
| Commit and CI | [First pull request](https://github.com/arslanmit/data-engineering-studio/pull/8) and [closing pull request](https://github.com/arslanmit/data-engineering-studio/pull/9), with the results of GitHub Actions on Ubuntu 24.04 |
| Next action | None for this stage. S5 can run this program in a cluster, where a worker restart takes the place of the kill and an account of its own protects the store. S6 can release the output of a stream through the same gate. S8 can version its documents like these artifacts and go back in the same way |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m release.acceptance`, from a clean clone of `6566668` with its own environment | 9 of 9 passed, 28 runs recorded |
| `STUDIO_TEST_RELEASE=1 python -m unittest discover -s tests -p 'test_release_*.py'` | 36 passed, with 167 broken programs and 27 harmless changes |
| `STUDIO_TEST_DOCKER=1 python -m unittest discover -s tests` | 346 tests without a failure. 30 were skipped, because they need dbt or belong to the slow tests above |
| `site_smoke.py`, the public pages in Chromium | 31 passed |
| `release_smoke.py`, `warehouse_smoke.py`, `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 12, 10, 13 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| `node --test` for page logic and planning formulas | 78 passed |
| GitHub Actions on Ubuntu 24.04 | The [closing pull request](https://github.com/arslanmit/data-engineering-studio/pull/9) shows the results of the last commit |

## Open gaps

- Codex has not repeated its stage review for the final code. The changes since its second review are large: harder checks, another validation of the evidence and a more careful page. The program itself has changed in two places since then: it compares the bytes of an entry in the ledger with its name, and it removes a link only when the new artifact is complete.
- The gate compares loads and not tables. A scheduler that repeats only the refused command, with the tables of the older build, gets a window without its late loads. It must build again.
- After a kill, the checks let only the same command follow.
- The checks notice only what their cases show. Some broken programs that the reviews have tried still pass, and a new variant may pass too.
- For an edited program, the local page can be imprecise. It calls a broken first release a mixture, still says that all is right when an edited gate accepts the load that was cut off, marks each load that a refusal names as changed, and keeps an artifact on the shelf that the program has renamed away.
- Power loss and a lost container are untested. The checks kill processes. A full disk is only imitated: one change or write fails at a time.
- Two releases at the same time are untested. The program has no lock and expects one.
- Whoever can write into the store can change an artifact between its check and the switch, or write a ledger and a pointer that fit. A user account of its own would prevent it. That belongs to S5.
- The gate compares the loads with the note of the source. If the note forgets a load, nobody notices.
- Old artifacts are never removed, so the store grows with every release.
- The scheduler is a supervisor that repeats commands. No real scheduler such as Airflow starts them here.
- The store is a folder on one disk. A rename in an object store is no single step, so a pointer there needs a conditional write.
- The checks try many programs and many edits of the evidence, but not all. [Limits](../../release/README.md#limits) names what they cannot see.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
