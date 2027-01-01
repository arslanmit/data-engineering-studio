# Disposable Cluster · S5

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/cluster.html) · [Recorded JSON](cluster.json) · [Definitions and guarantee](../../cluster/README.md)

Status: passed on 2027-01-01 (UTC). All 12 checks pass for the final code at `1e46fc3`. Claude agents that had not written the code did the [reviews](#review-outcome), and one of them reproduced the acceptance check in 23 real clusters at `085b3c9`. Codex has read the pull request, but it is not the reviewer of the stage.

## Acceptance check

```sh
.venv/bin/python -m cluster.acceptance
```

[Get the images and build the tools](../../cluster/README.md#run-it) first. The command plays 23 stories with original synthetic data, each in a Kubernetes cluster of its own, and removes every cluster again. It took 37 minutes here, one cluster after another, on a Mac with 8 GB of memory, 2 GB of them for Docker, and a busy disk. A machine of GitHub needs five, with three clusters side by side. The clusters ran k3s v1.37.4, Terraform 1.17.3 and its Kubernetes provider 3.6.0 on a local arm64 Docker engine, with 640 MB of memory for the computer of the cluster and 320 MB for the desk beside it.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Terraform state separation | Build production, then build staging with a state for each, with a workspace for each and with one state for both, once carefully and once with the hands still in the place of production. List every object of the cluster and read every state after each step | With a state for each, no object ever stood in two states, and no work on staging moved the state or an object of production. The key of staging did not open the state of production: Terraform ended with an error. With one state, or in a forgotten workspace, Terraform planned `4 to add, 0 to change, 4 to destroy`, and production was gone with its ledger |
| A lock for each state | Let Terraform wait at its question for production. Start a second one on the same state, and change staging in the meantime | The second one ended with `Error acquiring the state lock`. Staging got its new program and its new password |
| Least privilege | Ask the API for the rights of each key in every room of the cluster, and compare them with the audit log of a whole day: build, change and destroy. Read every new binding with its accounts | 22 rights for each deployer, each of them used, and no request refused. No right for a worker, and no account that shares the rights of a deployer |
| Closed doors | Every key tries 15 doors that belong to the other environment, give more power at home, or make a key that never ends. The administrator tries them as well | The administrator came through each door, everybody else through none. Nobody could start a pod as root, a privileged one, or one with a folder or the network of the computer, in either room of the workers |
| A stranger inside the worker | Run code in the worker of staging that tries nine doors with whatever key it finds there | Without a key, no door opened. With `edit` three of staging opened. With `cluster-admin` all nine opened, and the worker and the ledger of production were deleted |
| Worker restart | Stop the worker after two awards: kill its process, delete its pod, cut the power of the computer. Read the ledger directly afterwards, and again when the source has given everything | On the disk, the ledger kept both awards each time and ended with 25 points. A folder of the pod lost them with the pod, and the file system of the container lost them each time: 17 points, and no error anywhere |
| Teardown | Destroy staging with its state, delete its worker by hand, and run `terraform destroy` with an empty state. In a day, tear everything down and compare the list of all objects with the one from the beginning | With its state, nothing of staging was left, neither its disk nor the data. By hand, the program, the password, the claim and the data stayed. With an empty state, Terraform said `Destroy complete! Resources: 0 destroyed.`, and the worker went on. After a day, the cluster held the same 269 objects as before it, no more and no fewer |
| A disposable cluster | Ask Docker after each story for containers, networks and disks of the cluster. Play the same day in two clusters | Nothing was left of any of the 23 clusters. Both days published the same rows, byte for byte |

The check never asks Terraform whether something worked. [How the check judges](../../cluster/README.md#how-the-check-judges) lists the witnesses.

### What a report of success is worth

Terraform ended with success in 20 of the 21 stories. In eleven of them something was lost or left behind.

| What happened | What Terraform said | What the cluster showed |
| --- | --- | --- |
| Staging was built with the state of production | `Apply complete! Resources: 4 added, 0 changed, 4 destroyed.` | Production was gone |
| Staging was destroyed with an empty state | `Destroy complete! Resources: 0 destroyed.` | The worker of staging still ran |
| The worker lost its ledger | nothing, because nobody had asked it | 17 points instead of 25 |

## Review outcome

Codex was not the reviewer of this stage. The owner of the repository had closed [S4](RELEASE.md#closing-review) and [S7](METRICS.md#closing-review) without it, so Claude agents did the reviews again. None of them had written the code. They belong to the same model family as the owner of the stage.

### First review

Two agents judged `6a90612`, one the program and the checks, one the page and the documents. They started no cluster. The real director played the stories in a pretended cluster, and the agents let it behave as a wrong project would. The design was right each time, but the first half failed. Three findings blocked the stage:

- Nobody tried to start a pod as root in the room of production. A platform that protects only staging passed all checks. Both rooms are tried now.
- A right stayed unseen if it belonged to an account that nobody asked about, or to everybody. The stories now record each new binding with its accounts and everything else that is new around the environments, and they measure what everybody may do before the platform is built.
- The README said that the next run removes what a killed one has left behind. That was not true for the check.

The other findings are fixed as well. The most important ones: two workers on one ledger passed, and so did a worker of production with a key that it does not need. Ctrl+C did not stop the check. A password in an error of a changed project could reach the published rows. The page called production untouched after a power cut that had stopped its worker, and its question contradicted its own answer. Twelve German and Turkish sentences were wrong or clumsy.

### Second review

Another agent judged only the corrections, at `606fd98`. It failed them, because one finding blocked:

- The page looked for dead clusters only when its server started, and the check only once at its beginning. So the sentence about the next run was still not true. Every run looks for them now, and the check looks again at its end.

Nine more findings are fixed. A password was covered only after a long error had been cut, so a part of it could stay. A second Ctrl+C left the removal. An old binding that gains an account was not shown. A key that is mounted at an unusual place was not seen. A refused request without an object, and one of a program that borrows the name of the director, did not count. A cluster whose host had slept could have been removed while it still played.

### Third review

One more agent reproduced the acceptance check for `085b3c9` in a fresh clone and passed the stage. All 12 checks passed after 33 minutes, and the output of all 23 clusters was the recorded one, byte for byte. It also looked into a running cluster with `kubectl`: each deployer had exactly the 22 rights and nothing in the other environment, the worker had no right and no key, each state held only its own four objects and its own password, and after the teardown nothing of staging was left.

In clusters of its own, a wrong project with a permanent key at the usual place and one whose deployer may act as other accounts were noticed. A right project with other names, rights from a dynamic block, a password from a file and a check of its health passed every check. Four findings did not block the stage. Three of them are fixed since then:

- A stolen key of a deployer could make one that never ends, because the deployer could write secrets in the room in which it lived. It lives in a room of its own now, where it may do nothing, and every key tries this door as well.
- A key that a project hands to its worker in a secret or in a variable was not seen. The check and the thief look there now.
- A right that counts for one name only is stricter, but the check called it wrong. It passes now, as long as somebody uses it for this name.
- The power cut stops all processes, but it does not show what a real disk loses. This stays a [limit](../../cluster/README.md#limits).

One cluster had not started within a minute, while the broken projects ran on a busy computer. A cluster gets three minutes now, and the error says what it said last.

### The pull request

The first run on GitHub Actions played all stories and all broken projects on Linux with an amd64 processor, with three clusters side by side, and passed them. It stopped at the page: with the wide font of that computer, a word of the title and the German "Programm" did not fit into 320 pixels.

A later run on such a fast machine found a fault of the check itself. A container is ready before its program has begun, so the check looked at a ledger that the program of a broken project cleared a moment later. Every look waits now until each worker has asked the source once more. The first version of this wait was too strict: a worker that kept its old password, because its deployer may not change a deployment, ended the run before the check of the rights could name the reason. `1e46fc3` counts such a question as well.

Codex read the pull request and was right twice. The page had colours and corners of its own, although the [design rule](../DESIGN.md) forbids them. They are part of the shared look now, and a test refuses a new stylesheet with its own. Two tests that need no Docker asked the real one.

### Fourth review

Claude agents read the changes that follow the third review, each of them the corrections of the one before. The new room of the deployer, the prediction on paper and the rights held every time. The search for a key in what a worker gets failed three times:

- `c8244f1` asked the cluster. It did not see a key in the binary part of a config map or in a note of the pod, and the key file of the administrator did not count as one.
- `7e11827` read the running process. It did not look at a mount below `/dev` or at a helper beside the worker, and it said that there is no key when it could not read a file.
- `290025a` asks the container runtime, reads every mounted file, and fails if it cannot. This closed all of the points above. A password in base64 could still reach the rows, and base64 behind another word was not seen.

`653332b` corrected these two. Its own check found two more: a private key in a JSON file no longer counted, and the program of a deleted pod could still answer for the new one. `8a74218` corrects both. No agent has read this commit or the one after it, `1e46fc3`, but all stories have been played with the last one in real clusters. The README names what the check still [cannot know](../../cluster/README.md#limits).

### What the real clusters have taught

- The provider for Kubernetes writes `run_as_non_root = false` and mounts a key if nobody says anything, and both beat the setting around them. The first worker therefore never started.
- Terraform saves a state again while a long command runs. Its own number of the version depends on the speed of the computer, so two equal days published different rows.
- A new cluster makes objects of its own for some seconds. The first comparison of a day began too early and blamed the project for them.
- Linux does not follow the link of somebody else in a shared folder, not even for root. So a check looked for the key of a worker and did not see it.
- The thief removes the worker in which it sits, and Kubernetes ends the thief with it. One recording stopped there, because the director took the exit status for an error.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S5. Owner: Claude (AI agent). Reviewer: other Claude agents (AI agents). Codex has not seen the code |
| Branch and base revision | `claude/s5-infrastructure-isolation`, based on `1f1a660` |
| New files | `cluster/`, `site/cluster*`, `tests/test_cluster_*`, `tests/cluster_*.py`, `docs/evidence/cluster.json` and this record |
| Changed files | `lakehouse/runner/server.py`, `scripts/build_site.py`, `scripts/pictures.py`, `.github/workflows/ci.yml`, `site/stops.js`, `site/scenes-labs.js`, `site/scenes-learn.js`, `site/runner-words.js`, `site/curriculum.js`, `site/delivery-nodes.js`, `site/sim-data.js`, `site/technical.js`, the shared look in `site/studio-look.css` with `docs/DESIGN.md` and its test, the tests that count stops and jobs, `AGENTS.md`, two README files and the build plan |
| Interfaces affected | The local runner gains `/api/cluster` routes. The map gains a stop after the release gate. The release of the site waits for an eighth CI job, which plays the stories and breaks the project on three machines |
| Reproduction | The command above. [Setup and environment](../../cluster/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](cluster.json) hold the code, input and output digests |
| Rollback | Revert the merge. The older runner ignores `.workspaces/projects/rewards-cluster/`, so delete that folder only if you no longer need it. `docker image rm studio-cluster-tools:1` removes the tools |
| Next action | S6 can stop Spark in the same way: count what is left directly after the stop, before new data can hide a loss |

## Checks

These results belong to the final code of this change. The page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m cluster.acceptance`, from a clean clone of `1e46fc3` | 12 of 12 passed, 23 clusters recorded in 37 minutes, nothing left in Docker. All 23 gave the same output as a recording of `8a74218` |
| `STUDIO_TEST_CLUSTER=1 python -m unittest discover -s tests -p test_cluster_projects.py`, in real clusters | 24 broken projects were noticed by the check that is meant to notice them. One that cannot come to its end stopped with its reason, a forgotten disk of a cluster was noticed, and the same environments written in another way, with rights for single names, passed every check. Eight of them ran here in real clusters while the check changed. GitHub Actions plays all of them for every push |
| `python -m unittest discover -s tests` | 510 tests without a failure. 44 of them were skipped, because they need Docker or dbt or belong to the slow tests of a stage |
| `test_script_runner.py`, `test_interview_runner.py` and `test_workspace_lab.py` with `STUDIO_TEST_DOCKER=1`, the shared runner in real containers | 4, 3 and 29 passed |
| `node --test` for page logic, planning formulas and design rules | 137 passed |
| `cluster_smoke.py`, `metrics_smoke.py`, `release_smoke.py`, `warehouse_smoke.py`, `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 12, 20, 12, 10, 13 and 11 passed |
| `site_smoke.py`, `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 34, 34, 13 and 1 passed |
| `design_smoke.py` and `languages_smoke.py`, all 41 stops and the labs in German and Turkish | 19 and 4 passed |
| The local page with the real runner and real clusters: a teardown with an empty state, a run that was cancelled in the middle, and a changed project whose disk outlives its claim | The page showed each step while the cluster worked, and the right verdict. The cancelled run was gone after 6 seconds. Nothing was left |
| Ctrl+C, twice, while the check played a real cluster | The check ended after 2 seconds, and nothing was left |
| GitHub Actions on Ubuntu 24.04, for [`0d52f54`](https://github.com/arslanmit/data-engineering-studio/actions/runs/53099950346) | The acceptance check passed in five minutes and all broken projects in six. The page did not pass, see [The pull request](#the-pull-request). The [pull request](https://github.com/arslanmit/data-engineering-studio/pull/16/checks) shows the runs of the later commits |

## Open gaps

- The cluster has one computer. Nobody has tested what happens when one of several is lost for good.
- The networks of the two environments are not separated, and nothing encrypts the states or the passwords in the cluster.
- The stories stop a worker while it waits. A kill in the middle of a write belongs to the [ingestion stage](INGESTION.md).
- The rights fit Terraform 1.17.3 and version 3.6.0 of its Kubernetes provider. A newer version may ask for other ones, and the check would say so.
- The cluster needs a privileged container. On Linux without a virtual machine, such a container is as powerful as root on the computer.
- All reviewers of the stage are Claude agents and belong to the same model family as its owner. Codex has read only the pull request and has run nothing.
