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

The last command starts 28 containers, prints nine checks and exits with status 1 if one of them fails. The dbt container runs first and alone. After it, at most four small containers run at the same time. Add `--output <file>` to keep the evidence.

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
| Replace the pointer, one small JSON file with the release number, the window, the digest, the previous release, the release that it withdrew and a seal. | `switch_to()` |
| Refuse a pointer that does not fit its seal, the digest of its other fields. Only a missing file means an empty store. | `read_pointer()` |
| Check the kept artifact of the previous release, and point to it again under a new release number. | `restore()` |
| Play the source, change an artifact, kill processes, and read what is served after every command. | [`project/main.py`](project/main.py) |
| Work out what each window must serve, and name what the readers saw. | [`reconcile.py`](reconcile.py) |
| Work out which recorded rows follow from others, for the releases and for the dbt run. | [`recorded.py`](recorded.py) |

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

The mode `story` plays one combination of faults. `every_fault` plays all eight for one design. `crash_map` kills a command before each of its changes to the file system, in the middle of each file that it writes, and at its very end. It does the same while a changed artifact is packaged again and readers use it. The map goes on after the first restore: window 2 is released again, and two releases are withdrawn. `error_map` goes the same way, but the process stays alive: each change or write fails once, as on a full disk. The command must then end with status 1 and not with a refusal. Readers must see what they saw before it, or what it brings, and never a part. While packaging repairs a changed artifact, this holds for each table. A repeat must finish the work.

The other modes belong to the check. `every_damage` changes one thing after another: each table without its manifest, the manifest alone, each file that gets lost, an additional folder or file, the ledger, the ledger together with a changed table that fits it, and each table together with a fitting manifest. It also changes bytes without changing a row: CRLF at the end of the lines, a last line without its end, another order of the keys, an additional space, an empty line at the end, and a manifest or an entry in the ledger with another space at its end. It puts a folder in the place of a table, and a link in the place of a table, the ledger or the whole artifact, also one that leads to the right bytes. It does so before the release, while the artifact is served, and before a restore. It also damages the pointer: JSON `null`, an empty file, half a file, one field missing, one field changed under the old seal, or a folder or a link in its place. Half a file ends with a byte that is no text. It expects a refusal each time, and then puts the old bytes back. A refused command must leave everything where it is, also the changed artifact, because readers may be using it. The mode also packages a window without awards, which must pass. At the very end it is released, and window 1 once more after it, because the program keeps every artifact. The mode also names wrong releases in `publish()` and `restore()`: older ones, some that have never been there, and none.

`every_return` begins with a restore. It damages the restored artifact and the pointer in the same ways, repeats old commands too late, releases window 2 again, and withdraws one restored release after another. It damages the artifact before it returns. Before the last switch, it damages the current release instead, which must not stop anybody from leaving it.

`every_retry` makes changes that hardly show. It writes other bytes into a file that keeps its size, its mode and its times. It changes the order of the rows, repeats a row, adds a byte that is no text or a mark before the first row, changes a table together with its manifest, and puts a link to another artifact in the place of this one or inside it. It begins before the very first release, and tries each refused command twice, because a scheduler repeats what was refused. At the end, it damages the release that readers see again and again: its entry in the ledger, its manifest, a table or the whole artifact. The next release and a restore must still be able to leave it.

`every_load` closes both windows with whole, missing and edited loads in all combinations, and with each load alone without its last byte. An edited page has as many bytes as before, but other points. The program must refuse each case, name exactly the bad loads, and leave no artifact, no entry in the ledger and no change under `served/`. It also packages eight sets of tables that contradict each other, each of them twice. Then the complete window must pass. After its release, the mode tries single bad loads, each of them twice, and all contradictory tables once more: a window that has passed must not open the door for the next one. With `last_load`, only a window without its last load is refused.

In all modes the last load arrives first. In the phases that only repeat a finished window, and wherever the long stories and the maps repair an artifact, the loads, the rows and their columns come in another order. The repair in `story` and `every_fault` keeps the first order.

Two more parameters belong to single runs of the check. `changed_load` lets load 6 arrive without its last byte. It is meant for `source_note`: the tables do not show what a warehouse would make of such a page. `changed_previous` changes the previous artifact before the restore.

## What the guarantee needs

- The note of the source is right. If the source forgets a load in its note, nobody notices.
- The tables come from a build that has read exactly the loads in `arrived`. The program compares the loads with the note, but it cannot see from the tables which loads they hold. When late loads arrive, build again before the next try.
- Each load is in `arrived` only once. If a changed copy comes before the right one, nobody notices the copy.
- The windows are closed in their order. The gate looks only at the loads of its own window, so window 2 passes while window 1 still has a gap.
- Nobody changes an artifact between its check and the switch. The program cannot prevent it, unless it gets a user account of its own and nobody else may write into the store.
- One file system holds staging, artifacts and pointer, because only then is a rename a single step.
- Readers read the pointer once, and take all tables from the artifact that it names.
- Only one process releases at a time. There is no lock.
- Nobody deletes artifacts. The program keeps all of them, so also those of the current and the previous release.
- Every release names the number of the release that it replaces, and a repeat uses the same number. A repeat that comes after another release or a restore is refused, or changes nothing if the readers already see that artifact. So it cannot take the readers back. To release a withdrawn window again on purpose, name the current number.
- The number of the bad release goes with every restore. A repeated restore can then see that the work is done, and does not bring the bad release back.

If a restored release is withdrawn as well, the release before it returns, which is the one that was withdrawn first.

## What a run publishes

| Dataset | Content |
| --- | --- |
| `timeline` | What each actor did: the supervisor, the source, the file system, the person who changes an artifact, the scheduler that names a wrong release, and the program in its own words |
| `seen` | What a reader found after each command: the digest of the content, the digest and the number of lines of each table, the pointer, and the digests of the manifest and of the entry in the ledger that belong to it |
| `texts` | Each pointer, each manifest and each entry in the ledger, byte for byte as the reader read it, with its digest |
| `contents` | Every line behind each digest, also one that is no row. If a line is not written like all others, `text` holds it as the reader read it. A table without lines has no entry here, and `seen` names it with 0 lines |
| `crash_map` | For each kill, the change, what the reader saw after the kill, after the successor and after another repeat, how each command ended, and the files left behind |

## How the check judges

The checks do not count what the program says about itself. The only words of the program that matter are the names in a refusal. `Refused` takes a text for people and a list of names: the numbers of the loads that are missing or have changed, the names of the changed files, `"ledger"` or `"pointer"`. The supervisor records them, and the checks compare them with what is really wrong. If both the ledger and a table have changed, `"ledger"` is enough. Nobody judges the text. A command that is refused must not touch the served files before, and an incomplete window must leave no artifact and no entry in the ledger. The witnesses are:

- A reader in a process of its own, which knows only the pointer and the place of the tables. It publishes every line that it reads, and a line that is no JSON object makes the content "something else". It also publishes the manifest as it read it, and the host compares its window, digests and numbers of rows with what the reader found.
- Python's audit hook. It is installed before the program is loaded, and announces every change of the file system before it happens. An attempt that changes nothing does not count, for example to create a folder that is there already, or to set the mode that a file already has. The times of a file do not count either. The hook also sends the SIGKILL.
- The operating system. For a kill in the middle of a write, the supervisor limits the size of files. The system writes half of the bytes and ends the process with SIGXFSZ, so nothing in the program can clean up.
- The supervisor, which sees how each process ended and which files it left. The program must write each file in `staging/` and move it when it is finished. A folder that moves to its place must already hold all of its files, also the manifest. The supervisor notes the size of each file or folder at its move, because a dead process takes along what is still in a buffer. Every artifact must stay in its place, because readers may be using it. What somebody else has put there, or in the place of one of its files, may go only when the right one is finished, and the next change must move that one there. An artifact that was moved there as a whole may go too, if its tables have just failed their tests. Under `served/`, only the pointer may change. With `copy`, the tables change there too, and the program writes them in their place.
- The host, which works out the tables of each window from the raw pages and moves in plain Python. It also requires that the key of each award belongs to the version of the same player that was valid at the time of the award.

The predictions for all 128 combinations and for the single runs are written from the description above and not from the program. No check compares a measured time. A program may choose new names in `staging/` in every process, and rename files there. It may also make its files read-only, set their times, and write a row, a manifest or a pointer with other spaces. All other names must stay the same, or the kills cannot be compared with a run without kills. `tests/test_release_checks.py` breaks the program and the supervisor in many ways, and requires the matching check to notice. It also changes the program in harmless ways, for example with a slow disk, and every check must still pass.

Before evidence is published, `validate_evidence()` works out what follows from the recorded rows, and refuses the evidence if anything differs. That is the digest and the number of lines of each table, the digest of each content, the manifest and the name of each artifact, the ledger and the seal of each pointer that a finished command left, the output files and the output digest of every run, and the plan with its requests and limits. It also compares the notes of the supervisor and the source with the commands that ran and with the phases of each story, repeats all nine checks, and requires that all runs name the same revision, or none, and the images that the project pins. It never performs the program again, so it also accepts a correct program that works in another way. It compares what JSON says, so `true` is not 1, and it refuses unknown fields and rows that no run refers to. This needs no container and takes a few seconds.

Nothing in the evidence can confirm the texts and the order of the timeline, the kinds, names and sizes of the changes that a process announced, the files that it left behind, what readers found while an artifact or the pointer was damaged, or after a kill in the map of `copy`, the revision, the times, the random numbers, and the versions that a container reported, so the evidence is trusted for them. The seal of the evidence shows an accident, such as a bad merge. It is no signature: whoever edits everything that belongs together and computes the digests again is not noticed.

## Limits

- Power loss is not tested. The program uses `fsync` for files and folders, but no check would notice if it did not. The error map cannot let `fsync` or a read fail either. It covers the safe `pointer`, whose commands remove nothing there, so a program may hide that it could not remove a file. An artifact that is still wrong is refused before the next switch.
- The audit hook sees what Python does. A program that starts another program or calls the system directly could hide a change. Files that are removed through a handle of their folder, as `shutil.rmtree` does, are not announced one by one.
- A digest is no signature. Whoever can write into the ledger can approve anything, if the artifact gets the fitting name. Whoever can write the pointer can also compute a fitting seal.
- The artifact is checked before the switch and not after it. A later change to a served artifact shows only when the same release or restore is repeated, which is then refused. Packaging the window again repairs the artifact. If a file or a link stands in the place of the whole artifact, it goes one step before the new folder arrives. A reader finds no tables in that moment, and a kill there leaves none until the next command. With the unsafe `copy`, nobody looks at the served copies again.
- A damaged pointer is refused and not repaired, because nothing else says which release was the current one.
- `approve()` asks only three questions about the tables, and the check tries eight bad sets of tables for each window. The 15 tests of the warehouse stage ran when `input/tables.jsonl` was built.
- The unsafe choices only show what they cost, so they are tried with the faults of the table above, and `last_load` with all loads. How `own_manifest` treats a manifest that is lost or says nothing is tested only in `tests/test_release_lab.py`.
- The dbt image is built on each computer, so the evidence can name only its tag and its ID. The check compares the tag and the packages, but not the ID.
- The checks try many cases, but not all. For example, an edited page has other points and nothing else, at most twelve releases follow each other, after a kill only the same command follows, and the changes that hardly show are not tried when a restore is repeated. A program that treats other cases in another way passes. A supervisor that sees less than it should is noticed only in the ways that the tests try.
- The check expects some things that a right program could also do in another way. A repeat changes nothing, not even for a moment in `staging/`. The program opens no lock file, because that counts as a change. It adds no field to the entries of the files in a manifest. It names each file by its path, and does not open a finished one for writing again. It writes one file after the other, each from its beginning and without reserving its space first, because each kill needs the same changes in the same order. It does not change many more files than it must, because a run may record only one megabyte.
- The supervisor changes files in the folders of artifacts. A program that makes these folders read-only cannot be judged.
- The note covers the pages of the deliveries. It does not cover the moves that arrive with them.
- Old artifacts are never removed, so the store grows with every release.

## Change it

After a change here, in `warehouse/`, in `ingestion/` or in `workspace_runner/`, evidence that was recorded before is out of date.

| Tests | Cover |
| --- | --- |
| `tests/test_release_checks.py` | The checks against broken and harmless programs, without Docker. Set `STUDIO_TEST_RELEASE=1` |
| `tests/test_release_lab.py` | The exercise, rules of the program that no run shows, and an edit of every kind of field that can be worked out. The slow part needs the same variable |
| `tests/test_release_story.mjs` | The scenes, the verdicts, the crash map and the digests of the page, compared with the program |
| `tests/release_smoke.py` | The local page in Chromium. Build the browser bundle first |
