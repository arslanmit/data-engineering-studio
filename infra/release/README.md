# Local Terraform release exercise

Scala produces a JSON artifact. The root Terraform module reads the player and points totals, checks the thresholds, and sends the manifest to a local module. The child module creates a file with the release details. Development and staging run in separate temporary directories with their own Terraform state.

## Run the release lifecycle

From the repository root, use Terraform 1.11.4 or newer and Python 3. Generate the artifact with `bash scala/release.sh /absolute/artifact.json`, then run:

```sh
bash infra/release/check.sh /absolute/artifact.json
```

Terraform downloads the locked HashiCorp Local provider and manages one local release manifest per environment. The script applies each saved plan and verifies the Terraform output, file contents and distinct state lineages. The first plan exits with code 2 for changes. Replanning after apply exits with code 0. A deliberately higher minimum player count fails the resource precondition with exit code 1.

The drift exercise removes the staging file outside Terraform. The refresh-only plan reports the file as deleted, and a normal plan recreates it. The test checks that development state stays unchanged throughout. Finally it applies destroy plans, checks that neither resource remains in state and removes the temporary directories. The script prints the structured evidence on stdout. [Plan modes and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)

## Preview a release in the editor

```hcl
environment = "development"
min_players = 2
min_points  = 25
```

The local editor accepts these three literal variables and uses them to generate Terraform's JSON variable file. Choose `development` or `staging`. Set either integer threshold above the corresponding fixture total to see the plan fail. The preview uses the 2-player, 25-point fixture to run Terraform plan and graph in a fresh directory. The CLI exercise uses the actual Scala artifact and runs apply and destroy. Both exercises use temporary local files and the same Terraform module.
