# Reproducible workspace

Save a project, interrupt a run while it is writing, and show that readers still see the last complete result. Everything runs locally with Docker and original synthetic data.

## Run it

You need Docker and Python 3.12. From the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'from web.script_runner import IMAGE; print(IMAGE)' | xargs docker pull
.venv/bin/python -m workspace_runner.acceptance
```

The last command prints nine checks, records the 24 choices shown on the page, and exits with status 1 if a check fails. It works in a temporary directory. Add `--output <file>` to keep the evidence.

To use the page with real containers, build the site, start the [local runner](../lakehouse/runner/README.md) and open `/workspace.html`. The [public page](https://arslanmit.github.io/data-engineering-studio/workspace.html) replays recorded results.

The command line manages projects of your own under `.workspaces/`, which Git ignores:

```sh
.venv/bin/python -m workspace_runner create rewards-demo
.venv/bin/python -m workspace_runner run rewards-demo
.venv/bin/python -m workspace_runner show rewards-demo
```

Edit `.workspaces/projects/rewards-demo/source/parameters.json` between runs. Set `dedupe_key` to `event_id`, `player_points` or `none` and predict the total first. Press Ctrl+C to cancel a run. Use `runs` for the full history, `restore` to return to a snapshot and `recover` to clean up after a killed process. `recover` also lists runs whose container removal Docker has not confirmed yet. Repeat it a minute later.

## Write your own program

A project needs `main.py`. It can import its own modules and read files under `input/`, including binary ones.

```python
from workspace_io import parameters, read_rows, seed, write_rows

rows = read_rows("input/deliveries.jsonl")
write_rows("awards/part-00000.jsonl", rows)
```

`write_rows` streams each row to the host as it is produced. Prints and tracebacks go to the program log.

A program can use the standard library of Python. A project that contains a `dbt_project.yml` runs in [a second image](images/dbt/Dockerfile) with dbt and DuckDB, which the [warehouse exercise](../warehouse/README.md) uses. Build it once:

```sh
docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt
```

Hidden files, `__pycache__` and editor backups such as `main.py~` never enter a run or a snapshot. Other names may contain letters, digits, dots, hyphens and underscores, with up to 128 characters per name, six levels and 200 characters for the whole path. A project can hold 64 files and 256 KB. A run can write 32 files, 10,000 rows, 1 MB in total and 64 KB per row.

Each run gets 96 MB of memory, half a CPU, 32 processes and 20 seconds. One of the processes supervises the program and ends it if the host is gone. To change this for one project, edit `limits` in its `project.json`. Delete the file to get the original limits back. The highest values are 512 MB, two CPUs, 64 processes and 120 seconds.

## How a run commits

1. Lock the project, settle anything a killed run left behind, and record the attempt as `running`.
2. Copy the working files into `staging/<run>` and send them to a new container on standard input.
3. Write each row to staging as it arrives. The host recomputes every file digest.
4. Remove the container. Discard staging if the run failed, timed out or was cancelled.
5. Move complete output to `snapshots/<run>`, verify it, then atomically replace `CURRENT`.

Replacing `CURRENT` is the only commit point. A reader follows it and checks every digest before returning rows. A crash before the replacement keeps the old snapshot. A crash after it keeps the new one, and recovery finishes the record.

Every run first recovers its own project. When the page's server starts, it also recovers the page's two projects in the background. Recovery removes containers that a killed host left behind. Such a container also ends itself ten seconds after its deadline. If Docker cannot confirm a removal, the attempt says so and the next recovery tries again.

Stopping the page's server cancels the active run and waits until its container is removed and its record is closed. That usually takes a moment. If Docker hangs, it can take up to a minute. A run that has not begun, because it waits for a locked file or for the cleanup of an earlier run, leaves no record. The next start or run finishes that cleanup.

The sorted digest hashes rows in a fixed order, so it ignores arrival order and partition count but keeps duplicates. File digests still change with layout.

Restore replaces the working files and keeps the replaced version in a new `source.replaced-<time>/` folder. Hidden files at the top of the project, such as `.git`, stay in place. Restore deletes nothing and never changes a published result.

## Run manifest, version 1

| Field | Content |
| --- | --- |
| `project_id`, `run_id`, `status` | Identity and `running`, `succeeded`, `failed`, `cancelled`, `timed_out` or `interrupted` |
| `code` | Studio Git revision, whether the checkout had changes, and digests of the loaded runner and the project code |
| `input` | Digest per input file and one combined digest |
| `seed`, `parameters` | Values from the project's `parameters.json` |
| `dependencies` | Image digest, plus Python, architecture and package versions reported by the container. An image that was built here has no digest in a registry, so its ID takes that place |
| `limits` | Memory, CPU, processes and deadline |
| `timestamps` | Created, started and finished in UTC |
| `output` | Sorted digest, file digests and row counts. Present only after success |

Validation rejects unknown fields. Environment variables are never read into a manifest, and parameter names that look like credentials are refused. Do not put secrets in project files, because snapshots copy them.

## Boundaries reused from the Studio

| Existing part | Decision |
| --- | --- |
| Python script runner | Reuse its pinned image and container restrictions. Its request returns one text result, so streaming rows and cancellation live in `container.py`. |
| Notebook runner | Reuse its loopback server, origin checks, single execution slot and local Docker check. Existing routes keep their requests and results, and the notebook still starts if the workspace cannot be opened. |
| Spark execution explorer | Keep its recorded evidence separate. Follow the same rule that recorded and live results carry different labels. |

## Change the runner

[The evidence record](../docs/evidence/WORKSPACE.md) lists each check, its result and the open gaps. The page shows that evidence beside this source, so a test and the site build reject evidence recorded with other code, input or a different image. After editing a Python file here or the exercise, record it again:

```sh
.venv/bin/python -m workspace_runner.acceptance --output docs/evidence/workspace.json
```

| Tests | Cover |
| --- | --- |
| `tests/test_workspace_store.py` | Manifests, snapshots, concurrent readers and crash recovery |
| `tests/test_workspace_runs.py` | Container lifecycle with a scripted Docker client, guest program, command line and server process |
| `tests/test_workspace_lab.py` | Exercise, API and evidence. Set `STUDIO_TEST_DOCKER=1` to weaken nine restrictions one at a time and to break the cleanup and the recovery. The matching check must then fail |
| `tests/workspace_smoke.py` | Local page in Chromium. Build the browser bundle first |

## Scope

- Containers have no network, host mount or Linux capabilities, and a read-only root. They receive one project's files. The dbt image needs shared memory for its locks, so its containers get 1 MB that no other container can see.
- This protects a trusted user's projects from each other. It is not a sandbox for hostile code, and any process running as the same host user can read the workspace directory.
- Tests cover killed host processes. Power loss, a second machine outside GitHub Actions and Spark projects are untested.
- Snapshots and replaced files are kept until you delete them. If you delete the current snapshot, readers get an error until a later run succeeds. To start an exercise of the page again, delete its folder in `.workspaces/projects/`. If you only empty the folder, files that are left move to `<project>.cleared-<time>`. Automatic deletion of old snapshots, suspending idle projects, Git integration, a terminal, dependency installation, notebook import and export are not implemented.
