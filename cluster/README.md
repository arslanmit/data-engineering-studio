# Disposable cluster

Terraform builds two environments, production and staging, in a Kubernetes cluster that exists for one run only. Then somebody builds staging in the wrong place, steals a key, stops the worker or tears staging down, and production must not notice. The cluster is real, runs in Docker without the internet, and is gone afterwards. All data is synthetic.

## Run it

You need Python 3.12 and Docker with at least 2 GB of memory. From the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'from cluster.machine import NODE, PAUSE, WORKER; print(NODE, PAUSE, WORKER, sep="\n")' | xargs -n 1 docker pull
docker build --tag studio-cluster-tools:1 cluster/images/tools
.venv/bin/python -m cluster.acceptance
```

The third and the fourth command download about 200 MB. The last one plays 23 stories, each in a cluster of its own, prints 12 checks and exits with status 1 if one of them fails. If a story is not complete, it names only that, because nobody can judge the rest. If Docker has 2 GB of memory, one cluster follows the other. With 6 GB two run side by side, with 9 GB three. Add `--output <file>` to keep the evidence.

The cluster is [k3s](https://k3s.io) in one container, and it has to be a privileged one. Such a container may do everything on the Linux machine of Docker, which is a virtual machine on a Mac and the computer itself on Linux. So run only projects that you trust. The container gets no folder of yours, no port and no way to the internet. A copy of the images, about 45 MB, stays in the temporary folder of your computer, so the next cluster starts faster.

To choose the incident and the design yourself, build the site, start the [local runner](../lakehouse/runner/README.md) and open `/cluster.html`. The [public page](https://arslanmit.github.io/data-engineering-studio/cluster.html) replays the same choices from recorded runs.

The page creates the project `rewards-cluster`. Edit its files in `.workspaces/projects/rewards-cluster/source/`, for example `platform/main.tf`, and run it again on the page. The project keeps its own copy. Delete its folder to start again with the current one.

## The two environments

| Word | Meaning |
| --- | --- |
| Room | A namespace of Kubernetes. Each environment has three: `rewards-staging` holds what runs, `state-staging` holds the state, and `deployer-staging` holds the account of the deployer |
| Deployer | The account that runs Terraform for one environment. Its key opens the first two rooms of this environment only |
| State | The list in which Terraform notes what it has built. It lies in the secret `tfstate-default-rewards`, and a lease beside it is the lock |
| Worker | One pod that runs [`main.py`](project/main.py). It takes a delivery, writes the award into the ledger, and confirms the delivery only then |
| Ledger | The folder `/tmp/ledger` with one file of JSON for each award. The name of a file is the ID of the event, so the same event twice is one award |
| Source | Hands out the deliveries A, B, A once more, and C. What a worker has confirmed never comes again. It stands outside the cluster and has a password for each environment |

[`platform/main.tf`](project/platform/main.tf) is what the administrator applies: the rooms, the accounts, their rights and the disks. [`rewards/main.tf`](project/rewards/main.tf) is one environment: the program, the password, the claim on the disk and the worker. The folders below [`environments/`](project/environments) name the environment and its state, one folder for each.

An environment is whole when its worker runs and its ledger holds the three awards A, B and C, 25 points together.

## Four incidents

Each story builds production first. Its worker takes two deliveries and then waits. In the last three incidents, staging is built the same way. Then the incident happens, and at the end the source hands out the rest.

| Incident | Decision | Safe | Unsafe, and what it costs |
| --- | --- | --- | --- |
| `state` Somebody builds staging | `state` Where does Terraform keep its list? | `own_state`: a folder, a state and a key for each environment | `workspaces`: one folder with a workspace for each environment. It works until somebody forgets to switch. Then Terraform finds production in the list and staging in the code. It removes production with its ledger and builds staging instead |
| | | | `one_state`: one folder and one state. The same happens without any mistake |
| `theft` A stranger runs code inside the worker of staging | `rights` What may the worker do in the cluster? | `none`: it gets no key at all, because it needs none | `edit`: the stranger reads the password of staging, starts a program there and stops the worker |
| | | | `cluster_admin`: the stranger opens all nine doors and deletes the worker and the ledger of production |
| `restart` The worker of staging stops after two awards | `ledger` Where does it write? | `volume`: on a disk that belongs to the environment | `empty_dir`: in a folder that belongs to the pod |
| | | | `container`: in the file system of the container |
| `teardown` Staging is not needed any more | `teardown` How does it go? | `destroy`: `terraform destroy` with its state | `by_hand`: somebody deletes the deployment. The program, the password, the claim and the data stay |
| | | | `empty_state`: `terraform destroy` on a new computer without the setting of the state. It reports success, removes nothing, and the worker goes on |

`slip` belongs to `state`: the operator means staging, but the hands are still in the place of production. With `own_state` this is the folder of production, and the key of staging does not open its state. Terraform ends with an error, and staging is not built. With `workspaces` it is the workspace of production. With `one_state` there is no other place, so the slip changes nothing.

`restart` belongs to the third incident. This is what the ledger still holds directly afterwards:

| What stops | `volume` | `empty_dir` | `container` |
| --- | --- | --- | --- |
| `process`: the process gets SIGKILL, and a new container starts in the same pod | A, B | A, B | nothing |
| `pod`: the pod is deleted, and the deployment starts another one | A, B | nothing | nothing |
| `computer`: the power goes, and everything starts again | A, B | A, B | nothing |

The source gives A once more, so a worker that has lost its ledger ends with A and C. That is 17 points instead of 25, and nothing reports an error.

These are 21 stories. A 22nd one, `day`, takes the safe design and lets everything happen to staging in one cluster. It is played twice.

## The rights of a deployer

A right is a verb for a kind of object in one room. A deployer has 22 of them, and this is all:

| Room | Objects | Verbs |
| --- | --- | --- |
| `rewards-*` | configmaps, secrets, deployments | get, create, patch, delete |
| | persistentvolumeclaims | get, create, delete |
| `state-*` | secrets, which hold the state | get, list, create, update |
| | leases, which are the lock | get, create, update |

Nobody has guessed this list. The API server writes each request into an audit log, and the check compares it with the rights that the API grants to each key in every room of the cluster. In a day each deployer builds, changes and destroys its environment. Each right must be used, and no request may be refused. What everybody may do in an empty cluster does not count, and the check asks for that before the platform is built. It also reads each binding that is new or has changed, with the accounts that it serves, so nobody else can share the rights of a deployer. A kind of object that you add later needs a new right from the administrator. A right that counts for one name only is stricter than the table. It passes as well, as long as somebody uses it for this name.

The state has a room of its own because Terraform finds it with a list of secrets, by a label. Kubernetes can limit a right to one name, but not for such a list. So whoever may list the state may read every secret of the room. The state holds the password of its environment in plain text.

The account of the deployer has a room of its own, too, and may do nothing there. Kubernetes writes a key that never ends into each secret of the type `kubernetes.io/service-account-token`, for any account of the same room. A pod can use every account of its room as well. A deployer that lived beside its state could therefore turn a stolen key, which ends after an hour, into one for ever. Now only the administrator can write a secret or start a pod where the deployer lives.

## What the guarantee needs

- Only the administrator works on the platform. Whoever holds that key can open everything.
- The operator uses the key that belongs to the environment. A computer that holds both keys can still use the wrong one in the wrong folder.
- One worker writes into a ledger. The deployment stops the old one before it starts the new one.
- The disk outlives a restart. The data goes with the claim, so a teardown is final. After it, the administrator has to give the environment a new disk.
- Production and staging are torn down before the platform. Otherwise the platform waits for a disk that is still in use.

## What a run publishes

| Dataset | Content |
| --- | --- |
| `steps` | Who did what: the folder, the workspace, how many objects Terraform wanted to add, change and destroy, how many it reports, its exit status and its last or first wrong sentence |
| `seen` | What the cluster shows of each environment after every step: its objects, the worker and whether it holds a key, the number of its pods, the awards as the worker sees them, the folder on the disk, and how many deliveries the source still has. A number behind an object says whether it is the same one as before |
| `platform` | What is new in the cluster and belongs to no environment: the rooms, the objects beside the states, and each binding with its role and its accounts. A step that changes nothing there says only that |
| `states` | Each state after every step, and the objects in it. `version` counts the versions that were found there, because Terraform saves a state in between when its work takes long. `passwords` names the environments whose password stands in it in plain text |
| `doors` | What the thief tried, and in a `day` what every key was refused |
| `rights` | Only in a `day`: each right that a key has or has used, and each request that was refused |
| `rest` | Only in a `day`: which objects the cluster has at the end that it did not have at the beginning, and the other way round |
| `cluster` | The versions, the images, the memory, and what Docker still shows of the cluster after its removal |

Nothing in them depends on chance or on the clock, so two runs with the same choices on one computer publish the same digest. No password, key or address of the cluster is in them. If a changed project prints a password or a key in one line, also in base64, `(secret)` stands in its place.

## How the check judges

The check never asks Terraform whether something worked. It has other witnesses:

- The API of the cluster lists every object of every kind after each step.
- [`paper.py`](paper.py) says what each step of each story must show. It is written from the tables above and from a few numbers that follow from the project: the platform has 20 objects, 15 if both environments share a deployer, and two more if the worker gets rights. An environment has four, and a new program with a new password changes three of them. When its rooms close, nine objects of the platform go, because the disk has gone with its claim. A worker that lost its computer reports the exit status 255. With workspaces, Terraform also keeps an empty state that nobody uses.
- The ledger is read twice: through the worker, and in the folder on the disk. After a restart the check waits until the new worker has asked for a delivery, so a program that spoils its ledger at the start has done so by then.
- The audit log of the API names every request of a deployer or a worker. The questions of the director carry a name of their own and do not count.
- Every key tries 15 doors that it must not open, among them the state, the password and the ledger of the other environment, more power at home, and a key that never ends. The administrator tries the same doors and must get through, so a refusal is no accident of a wrong address. Whatever would change something is a rehearsal (`dryRun`). Nobody, not even the administrator, may start a pod as root or with a folder of the computer in one of the two rooms of the workers.
- No worker may hold a key that its design does not give it, whoever has handed it over. The check asks the container runtime what it has got for each container in the pod of a worker, also for a helper: the command, the variables and the mounts. Then it reads every mounted file and the description of the pod, also behind base64. It asks the API whether a token in there is one of its own. A private key always counts, because the administrator has one. If a part cannot be read, the run fails and nobody says that there is no key. The thief looks for a token from the inside.
- Docker lists its containers, networks and disks after each cluster.

The tests break the project in real clusters, and the matching check has to notice. They also build the same environments in other correct ways, and every check must still pass. Without Docker, they break the recorded rows and play the stories in a pretended cluster.

## Change it

The page shows its evidence beside this source, so a test and the site build reject evidence of other code. After a change here or in `workspace_runner/`, record it again:

```sh
.venv/bin/python -m cluster.acceptance --output docs/evidence/cluster.json
```

| Module | Task |
| --- | --- |
| [`machine.py`](machine.py) | Owns the cluster: network, computer and desk, and their removal |
| [`desk.py`](desk.py) | Runs in a container beside the cluster: Terraform, questions to the API, and the source |
| [`story.py`](story.py) | Directs a story and writes down what the cluster shows |
| [`runner.py`](runner.py) | Performs one run for the [workspace](../workspace_runner/README.md), which keeps the results |
| [`judge.py`](judge.py) | Names the end of a story for the page |

| Tests | Cover |
| --- | --- |
| `tests/test_cluster_projects.py` | Broken and harmless projects in real clusters. Set `STUDIO_TEST_CLUSTER=1`. With `STUDIO_TEST_PART=1/2` they judge only one half |
| `tests/test_cluster_checks.py` | The checks against broken recordings, field by field, and the tables of this README against the paper. No Docker |
| `tests/test_cluster_lab.py` | The exercise, the runner, the removal of clusters with a scripted Docker, and the recorded evidence. No Docker |
| `tests/test_cluster_story.mjs` | What the page says about each recorded story and about changed projects, in each language |
| `tests/cluster_smoke.py` | The local page in Chromium. Build the browser bundle first |

## Limits

- The cluster has one computer. Nothing here says how several of them share the work, or what a cluster does when one of them is lost for good.
- The networks of the two environments are not separated. The workers open no port, but a program in one room could reach one in the other.
- The deployer can change its own state and everything that it has built. Rights do not protect an environment from its own key.
- A deployer writes secrets and starts programs in the room of its worker. So it can use the account of the worker, also with a key that never ends. In the safe design this account may do nothing.
- The check knows a key by its form. It does not see one that a project cuts into pieces, writes together with other words, encrypts, packs in another way than base64, or sends to a worker that already runs.
- Kubernetes keeps a secret readable for everybody with the right to read it. Nothing here encrypts the state or the passwords.
- The rights fit this project and these versions of Terraform and of its provider. Another version may ask for more or less.
- One worker for each environment and four deliveries are enough to show a loss. They say nothing about speed.
- The check looks only when the cluster is calm. So it would not see two workers that overlap for a moment while a new one replaces the old one. `Recreate` in `rewards/main.tf` prevents that.
- The stories stop a worker while it waits, and never in the middle of a write. The [ingestion stage](../ingestion/README.md) does that.
- The power cut ends every process of the cluster, but the machine of Docker goes on. So it does not show what a real disk loses that was not written yet.
- A cluster that nobody removes, because the host was killed, stops by itself 15 minutes after its start. Every run of the page or of the check looks for such clusters and removes those that are more than 16 minutes old, whoever had started them.
- The check counts from a cluster that has been quiet for five seconds. An object that Kubernetes makes for itself later would count as one of the project.
- The check expects exactly the objects of the tables above. An additional one counts as a difference, even if it does no harm. So do other names for the rooms, the state or the objects.
- The checks try many cases, but not all. A project that treats other cases in another way passes.
