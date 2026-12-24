# Reproducible Workspace · S1

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/workspace.html) · [Recorded JSON](workspace.json) · [Design and manifest](../../workspace_runner/README.md)

Status: passed on 2026-12-23 (UTC). The stage reviewer reproduced the acceptance check in fresh clones. It also passes on GitHub Actions.

## Acceptance check

```sh
.venv/bin/python -m workspace_runner.acceptance
```

[Install the requirements and pull the pinned image](../../workspace_runner/README.md#run-it) first. The command uses real containers, original synthetic data and a temporary directory. It took 13 to 31 seconds here. The runs used the pinned Python 3.12 image on a local arm64 Docker engine with 96 MB of memory and half a CPU per run.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Save and restore the first project | Publish project A, switch it to counting every delivery, then replace its program with a broken one. Restore the first snapshot and run again | 25 points, then 33, then a failed run. After the restore, 25 points and the same sorted digest |
| Compare deterministically sorted results | Run again with another arrival order and one partition instead of two | File digests changed. The sorted digest did not |
| Cancel the second run during a write | Cancel project B's second run while its output file is open and already holds a row | The run was `cancelled`. The snapshot was identical before and after, with 25 points |
| Project A cannot read project B | While B is writing, a program in A searches every visible process and every readable file outside `/dev`, `/proc` and `/sys` for both projects' random markers | A found its own marker and not B's |
| Resource limits | A program in A reads the memory, CPU and process limits that the kernel applies to its container | They equal the recorded 96 MB, half a CPU and 32 processes |
| Cleanup after success, timeout and cancellation | Right after each run, ask Docker for containers with the run's label and list the staging directory | Nothing remained in any case |
| Killed host process | Kill the runner with `SIGKILL` during a write, then recover | One running container was found and removed. The stored record says `interrupted` and the snapshot stayed readable |

The isolation check also requires exact answers for the user, process count, mounts, shared memory, routes, capabilities, network error and root write. Separate Docker tests weaken nine restrictions one at a time and break the cleanup and the recovery. They confirm that the matching check then fails.

## Review outcome

AI reviewers read the change in four passes and reproduced each defect before reporting it. They do not replace the stage reviewer.

| Pass | Scope | Confirmed | Most serious |
| --- | --- | --- | --- |
| 1 | Whole change | 19 | A host killed while saving a file blocked the project permanently |
| 2 | Whole change after those fixes | 32 | Creating a project deleted a folder named `building`. A second restore deleted hidden files such as `.git` |
| 3 | Whole change after those fixes | 14 | A closing terminal sends two signals, and the second one interrupted the cleanup. No check covered the recorded resource limits |
| 4 | Only the changes since pass 3 | 10 | The program's own timer could hang programs that fork. A supervisor process now enforces the deadline |

All of them are fixed, and tests cover the fixes in the code.

Automated reviews of the pull request found six more, which are fixed as well. The most serious came from Codex: a stopping server waited at most 15 seconds, although Docker may need longer to create a container. The server then left a container and an open run record until its next start. It now waits until the run has settled.

As a check on the tests, 149 fixes and guards were reverted one at a time, and a test failed each time.

### Stage review by Codex

Codex CLI 0.172.0 with `gpt-6.3-astra` reviewed the stage on 2026-12-23. Claude started these local sessions and wrote their tasks. They ran on the same Mac, each in a fresh clone with a new Python 3.12 environment, and Codex could write only inside that clone. In each of the three completed reviews, all nine checks passed and all 24 recorded choices gave the same totals and digests.

| Reviewed revision | Verdict |
| --- | --- |
| `385b67a`, the merged stage | Pass, with four findings that do not block it |
| First version of the fixes, not published | Fail. New time limits for file locks made the automatic recovery give up |
| Second version, not published | Pass, with three findings that do not block it |
| Third version, not published | Not finished. Codex saw all nine checks pass and then reached its usage limit |
| `6d125f8`, the pull request with the changes | No findings. This was a code review on GitHub, without a run of the acceptance check |

Codex also repeated the restore, the cancellation during a write, the isolation and the cleanup with the command line and its own scripts. It changed each observation in turn, and the matching check failed every time. Claude ran the scripts that Codex had prepared for the last review. They confirmed the fixes and showed one more gap, which is closed as well.

These reviews led to the following changes in `94a5c79`:

- A stopping server no longer waits for a file that a suspended process keeps locked, or for somebody to read a paused terminal. It still waits while a container or an open record needs it.
- A run that is cancelled before its container exists does not create one.
- An unreadable run record stays in place until Docker confirms that its container is gone.
- The acceptance check looks for leftovers right after each successful run, reads the stored record after a recovery, and requires that the orphaned container was running.

Another automated review of the pull request found a rare race in the `recover` command. `5c96363` fixes it with one more case.

### Change in S2

S2 runs its [ingestion exercise](INGESTION.md) as a project of this workspace. For this, `lab.py` now accepts more than one exercise. The requests and answers of `/api/workspace` are the same as before. The acceptance check now also says when a run exceeded its time limit. The evidence was recorded again at `ba4ffee`, and all nine checks passed. Codex repeated this check in both of its reviews of S2. It has therefore seen the final code of this stage, with `5c96363` and the change above.

### Change in S3

S3 builds its [warehouse](WAREHOUSE.md) with dbt, which the pinned Python image does not hold. A project that contains a `dbt_project.yml` therefore runs in a second image. It is built here from the pinned one and a lock file with hashes, so a manifest names it by its ID. Its containers get 1 MB of shared memory of their own, because dbt needs locks, and 64 MB instead of 16 in `/tmp`. The acceptance check of S3 asks the questions of this stage about isolation and limits again in that image.

Two other limits changed. A project can hold 64 files instead of 32, because the warehouse left room for only one more. A run still writes at most 32 files. If somebody deletes a damaged `project.json`, as the message advises, the project gets the limits of its exercise back instead of the general defaults, which are too small for dbt.

Every other project keeps its image and its restrictions. The evidence of this stage was recorded again at `567b81a`, and all nine checks passed.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S1. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/data-engineering-studio-review-15571f`, based on `54bc128` and merged as `385b67a`. The changes from the stage review are on `claude/s1-review-findings`, based on `385b67a` |
| New files | `workspace_runner/`, `site/workspace.*`, `tests/test_workspace_*.py`, `tests/workspace_*.py`, `docs/evidence/workspace.json` and this record |
| Changed files | `lakehouse/runner/server.py`, `scripts/build_site.py`, `site/index.html`, `site/notebook.html`, `tests/site_smoke.py`, `.github/workflows/ci.yml`, `.gitignore`, both README files and the build plan |
| Interfaces affected | The local runner gains `/api/workspace` routes and a `--workspace` option. Existing routes keep their requests and results. The text for a busy runner changed, and the runner accepts the next request as soon as an answer arrives |
| Reproduction | The command above. [Setup and environment](../../workspace_runner/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](workspace.json) hold the code, input and output digests |
| Rollback | Revert S2 first, because it builds on this stage. Delete `.workspaces/` if you no longer need your projects, then revert the change. The revert also removes the rule that makes Git ignore this folder |
| Next action | Done. S2 runs its ingestion in a project |
| Commit and CI | [Pull request](https://github.com/arslanmit/data-engineering-studio/pull/2). [CI and deployment of the merge](https://github.com/arslanmit/data-engineering-studio/actions/runs/51283196609), passed on Ubuntu 24.04 |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m workspace_runner.acceptance`, also from a clean copy with a new environment | 9 of 9 passed, 24 choices recorded |
| `STUDIO_TEST_DOCKER=1 python -m unittest discover -s tests` | 222 passed |
| `site_smoke.py`, the public pages in Chromium | 21 passed |
| `workspace_smoke.py`, the local page in Chromium | 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| `node --test` for the planning formulas | 20 passed |
| `python -m lakehouse.runner.smoke`, the notebook with real Spark cells | 10 passed |
| GitHub Actions on Ubuntu 24.04, which runs all of the above | Passed on `main` at `385b67a`. The pull request for the later changes shows their result |
| Published page | Checked at `385b67a`. The served files equal the merged ones. A full run reconciles to 25 points, and a cancelled one leaves them readable |

## Open gaps

- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- Power loss and Spark projects are untested. The resource check needs a host with cgroup version 2.
- Automatic deletion of old snapshots, suspending idle projects, Git integration, a terminal, dependency installation, notebook import and export are not implemented.
- The isolation claim covers one trusted user. The containers are not a sandbox for hostile code.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
