# Orchestration and release

Release the tables of a warehouse window by window. Block a window that is not complete, block an artifact that somebody changed after its approval, and go back to the previous release byte for byte. The program runs in a disposable container of the [reproducible workspace](../workspace_runner/README.md). Its tables come from the [warehouse stage](../warehouse/README.md). All data is synthetic.

## Run it

You need Docker, Python 3.12 and the dbt image of the warehouse stage. From the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'from web.script_runner import IMAGE; print(IMAGE)' | xargs docker pull
docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt
.venv/bin/python -m release.acceptance
```

The last command starts 23 containers, prints nine checks and exits with status 1 if one of them fails. The dbt container runs first and alone. After it, at most four small containers run at the same time. Add `--output <file>` to keep the evidence.

The page [Release Gate](https://arslanmit.github.io/data-engineering-studio/release.html) replays the recorded runs. The [local runner](../lakehouse/runner/README.md) starts real ones from the same page. CI repeats this check and the tests below for every pull request.

## What happens in a run

Window 1 holds loads 1 to 4, and window 2 holds loads 5 to 8. The source closes a window with a note that names each load and the SHA-256 of its page.

| Step | Where |
| --- | --- |
| Compare every load of the window with the note. | `close_window()` in [`project/release.py`](project/release.py) |
| Write the tables and a manifest into a staging folder, and rename the folder. Its name is the SHA-256 of the manifest, which names the window and every file with its SHA-256 and its rows. | `package()` |
| Test the tables, and copy the manifest into a ledger apart from the artifact. | `approve()` |
| Read every byte of the artifact again, directly before the switch. | `check_artifact()` |
| Compare the number of the current release with the one that the command replaces. | `publish()` |
| Replace the pointer, one small JSON file with the release number, the window, the digest and the previous release. | `switch_to()` |
| Check the kept artifact of the previous release, and point to it again under a new release number. | `restore()` |
| Play the source, change an artifact, kill processes, and read what is served after every command. | [`project/main.py`](project/main.py) |
| Work out what each window must serve, and name what the readers saw. | [`reconcile.py`](reconcile.py) |

`input/raw_pages.jsonl` is the same file as in the warehouse stage. `input/tables.jsonl` holds the tables after four builds of its project: loads 1 to 4, load 8 alone, loads 4 to 7, and loads 1 to 4 again. The check repeats these builds and compares the result with the file.

## Faults and designs

| Fault | What happens |
| --- | --- |
| `missing_loads` | When the source closes window 2, only load 8 has arrived. Loads 5 to 7 arrive after the first try. |
| `changed_artifact` | After the approval of window 2, somebody changes the points of one award and writes a fitting manifest beside it. |
| `crash` | The process that releases window 2 is killed in the middle of the switch. A successor repeats the command. |

| Decision | Safe | Unsafe, and what it costs |
| --- | --- | --- |
| `window_check` | `source_note` compares every load | `last_load` asks only for the last one, so readers get a window with gaps |
| `artifact_check` | `approved_digest` compares the bytes with the ledger | `own_manifest` believes the file beside them, so readers get the changed points |
| `switch` | `pointer` replaces one file | `copy` replaces one table after another, so a kill leaves tables of two releases |
| `restore` | `kept_artifact` points to the old bytes | `repeat_build` builds the old window again, but the incremental warehouse still holds the new rows |

The mode `story` plays one combination of faults. `every_fault` plays all eight for one design. `crash_map` kills a command before each of its changes to the file system, in the middle of each file that it writes, and at its very end. It does the same while a changed artifact is packaged again and readers use it.

The mode `every_damage` belongs to the check. It changes one thing after another: each table without its manifest, the manifest alone, a lost file, an additional folder, the ledger, and a table together with its manifest. It does so before the release, while the artifact is served, before a restore and after it. The mode also tries to release tables that contradict each other, repeats old commands too late, and releases window 2 again after the restore.

Two more parameters belong to single runs of the check. `changed_load` lets load 6 arrive cut off. It is meant for `source_note`: the tables do not show what a warehouse would make of such a page. `changed_previous` changes the previous artifact before the restore.

## What the guarantee needs

- The note of the source is right. If the source forgets a load in its note, nobody notices.
- One file system holds staging, artifacts and pointer, because only then is a rename a single step.
- Readers read the pointer once, and take all tables from the artifact that it names.
- Only one process releases at a time. There is no lock.
- Nobody deletes artifacts. The program keeps all of them, so also those of the current and the previous release.
- Every release names the number of the release that it replaces, and a repeat uses the same number. A repeat that comes after another release or a restore is refused, so it cannot take the readers back. To release a withdrawn window again on purpose, name the current number.
- The number of the bad release goes with every restore. A repeated restore can then see that the work is done, and does not bring the bad release back.

If a restored release is withdrawn as well, the release before it returns, which is the one that was withdrawn first.

## What a run publishes

| Dataset | Content |
| --- | --- |
| `timeline` | What each actor did: the supervisor, the source, the file system, the person who changes an artifact, and the program in its own words |
| `seen` | What a reader found after each command: the digest of the content, the digest of each table, and the pointer |
| `contents` | The rows behind each digest. A table without rows has one entry without a row |
| `crash_map` | For each kill, the change, what the reader saw after the kill, after the successor and after another repeat, and the files left behind |

## How the check judges

The checks do not count what the program says about itself. The only words of the program that matter are those of a refusal, which must name the missing loads by their numbers, or the changed file or the ledger. A count such as "3 of 4 loads" and the range of the whole window do not count as names. A command that is refused must not touch the served files before, and an incomplete window must leave no artifact and no entry in the ledger. The witnesses are:

- A reader in a process of its own, which knows only the pointer and the place of the tables.
- Python's audit hook. It is installed before the program is loaded, and announces every change of the file system before it happens. It also sends the SIGKILL.
- The operating system. For a kill in the middle of a write, the supervisor limits the size of files. The system writes half of the bytes and ends the process with SIGXFSZ, so nothing in the program can clean up.
- The supervisor, which sees how each process ended and which files it left.
- The host, which works out the tables of each window from the raw pages and moves in plain Python.

The predictions for all 128 combinations are written from the description above and not from the program. No check compares a measured time. A program may choose new names in `staging/` in every process. All other names must stay the same, or the kills cannot be compared with a run without kills. `tests/test_release_checks.py` breaks the program and the supervisor in many ways, and requires the matching check to notice. It also changes the program in harmless ways, for example with a slow disk, and every check must still pass.

## Limits

- Power loss is not tested. The program uses `fsync` for files and folders, but no check would notice if it did not.
- The audit hook sees what Python does. A program that starts another program or calls the system directly could hide a change.
- A digest is no signature. Whoever can write into the ledger can approve anything, if the artifact gets the fitting name.
- The artifact is checked before the switch and not after it. A later change to a served artifact shows only when the same release or restore is repeated, which is then refused. Packaging the window again repairs the artifact. With the unsafe `copy`, nobody looks at the served copies again.
- A damaged pointer is refused and not repaired, because nothing else says which release was the current one.
- `approve()` asks only three questions about the tables, and the check tries one bad set of tables for each. The 15 tests of the warehouse stage ran when `input/tables.jsonl` was built.
- The note covers the pages of the deliveries. It does not cover the moves that arrive with them.
- Old artifacts are never removed, so the store grows with every release.

## Change it

After a change here, in `warehouse/`, in `ingestion/` or in `workspace_runner/`, evidence that was recorded before is out of date.

| Tests | Cover |
| --- | --- |
| `tests/test_release_checks.py` | The checks against broken and harmless programs, without Docker. Set `STUDIO_TEST_RELEASE=1` |
| `tests/test_release_lab.py` | The exercise, rules of the program that no run shows, and changed evidence. The slow part needs the same variable |
| `tests/test_release_story.mjs` | The scenes, the verdicts, the crash map and the digests of the page, compared with the program |
| `tests/release_smoke.py` | The local page in Chromium. Build the browser bundle first |
