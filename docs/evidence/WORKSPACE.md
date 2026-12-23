# Reproducible Workspace · S1

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/workspace.html) · [Recorded JSON](workspace.json) · [Design and manifest](../../workspace_runner/README.md)

Status: ready for review. The acceptance check passed on 2026-12-23 (UTC), locally and on GitHub Actions. The stage stays open until the reviewer reproduces it.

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
| Cleanup after success, timeout and cancellation | Ask Docker for containers with the run's label and list the staging directory | Nothing remained in any case |
| Killed host process | Kill the runner with `SIGKILL` during a write, then recover | One live container was found and removed. The run became `interrupted` and the snapshot stayed readable |

The isolation check also requires exact answers for the user, process count, mounts, shared memory, routes, capabilities, network error and root write. A separate Docker test weakens nine restrictions one at a time and confirms that the check then fails.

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

As a check on the tests, 134 fixes and guards were reverted one at a time, and a test failed each time.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S1. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/data-engineering-studio-review-15571f`, based on `54bc128` |
| New files | `workspace_runner/`, `site/workspace.*`, `tests/test_workspace_*.py`, `tests/workspace_*.py`, `docs/evidence/workspace.json` and this record |
| Changed files | `lakehouse/runner/server.py`, `scripts/build_site.py`, `site/index.html`, `site/notebook.html`, `tests/site_smoke.py`, `.github/workflows/ci.yml`, `.gitignore`, both README files and the build plan |
| Interfaces affected | The local runner gains `/api/workspace` routes and a `--workspace` option. Existing routes keep their requests and results. The text for a busy runner changed, and the runner accepts the next request as soon as an answer arrives |
| Reproduction | The command above. [Setup and environment](../../workspace_runner/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](workspace.json) hold the code, input and output digests |
| Rollback | Delete `.workspaces/` if you no longer need your projects, then revert the change. The revert also removes the rule that makes Git ignore this folder |
| Next action | The reviewer reproduces the check. S2 can then use a project for its ingestion cursor |
| Commit and CI | [Pull request](https://github.com/arslanmit/data-engineering-studio/pull/2). [First CI run](https://github.com/arslanmit/data-engineering-studio/actions/runs/51263343866), passed on Ubuntu 24.04 |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m workspace_runner.acceptance`, also from a clean copy with a new environment | 9 of 9 passed, 24 choices recorded |
| `STUDIO_TEST_DOCKER=1 python -m unittest discover -s tests` | 215 passed |
| `site_smoke.py`, the public pages in Chromium | 21 passed |
| `workspace_smoke.py`, the local page in Chromium | 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| `node --test` for the planning formulas | 20 passed |
| `python -m lakehouse.runner.smoke`, the notebook with real Spark cells | 10 passed |
| GitHub Actions on Ubuntu 24.04, which runs all of the above | Passed for the first revision. The pull request shows the result for its latest revision |
| Published page | Pending. It can only be checked after the merge |

## Open gaps

- The published page has not been checked. Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- Power loss and Spark projects are untested. The resource check needs a host with cgroup version 2.
- Automatic deletion of old snapshots, suspending idle projects, Git integration, a terminal, dependency installation, notebook import and export are not implemented.
- The isolation claim covers one trusted user. The containers are not a sandbox for hostile code.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
