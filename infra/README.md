# Terraform Infrastructure Lab

A fictional event pipeline is missing its recovery target after a traffic surge. Choose the worker count and partition routing, predict how the plan will change, then run the existing [Traffic Storm model](../pipeline/traffic.py) with the applied settings.

## 1. Understand the flow

The [root configuration](main.tf) defines the initial traffic profile. The [traffic module](modules/traffic/main.tf) validates its typed inputs and records them in `terraform_data`, a resource supplied by Terraform's built-in provider. This exercise uses local state and synthetic traffic. The output is an input to Python, where the simulation measures lag, recovery time, and cost units. [HashiCorp's resource reference](https://developer.hashicorp.com/terraform/language/resources/terraform-data)

| Traffic profile | Workers | Routing | Peak lag | Final lag | Drain second | Cost units | Target |
|---|---:|---|---:|---:|---:|---:|---|
| Baseline | 1 | Skewed | 900 | 600 | Outside trace | 12 | Missed |
| Tuned | 2 | Balanced | 360 | 0 | 9 | 24 | Met |

The model allocates simulated cost units per worker-second. For four balanced workers, the backlog clears quickly and the bill is 48 units against a budget of 36. Pause before running the lab to predict which profile meets both the recovery and budget targets.

## 2. Implement and test

Run the automated check from the repository root with Terraform 1.11.4 or later in the 1.x series and Python 3.10 or later.

```bash
bash infra/check.sh
```

It checks formatting, initializes the built-in provider and local module, validates HCL, runs five Terraform tests, and exercises two saved plans. Each applied configuration feeds the traffic model. A second plan confirms convergence after the update. The script destroys the synthetic resource and confirms that the temporary state tracks no remaining resources. [Terraform test reference](https://developer.hashicorp.com/terraform/language/tests)

For a manual exercise, use a fresh working directory and run these commands from the repository root. The two `apply` commands take saved plans from this exercise.

```bash
lab_dir=$(mktemp -d)
cp infra/main.tf "$lab_dir/"
cp -R infra/modules infra/tests infra/examples "$lab_dir/"
terraform -chdir="$lab_dir" init
terraform -chdir="$lab_dir" validate
terraform -chdir="$lab_dir" plan -out=baseline.tfplan
terraform -chdir="$lab_dir" apply baseline.tfplan
terraform -chdir="$lab_dir" output -json traffic | python3 -m infra.traffic

terraform -chdir="$lab_dir" plan -var-file=examples/tuned.tfvars -out=tuned.tfplan
terraform -chdir="$lab_dir" apply tuned.tfplan
terraform -chdir="$lab_dir" output -json traffic | python3 -m infra.traffic
terraform -chdir="$lab_dir" plan -detailed-exitcode -var-file=examples/tuned.tfvars
terraform -chdir="$lab_dir" destroy -var-file=examples/tuned.tfvars
terraform -chdir="$lab_dir" state list
```

The first plan creates one resource. The second updates that resource in place. After the second apply, `plan -detailed-exitcode` returns `0` for an empty diff, `2` for pending changes, or `1` for an error. Try a fractional worker count in the scratch copy of `examples/tuned.tfvars` and confirm Terraform rejects it during planning. [Terraform plan reference](https://developer.hashicorp.com/terraform/cli/commands/plan)

## 3. Explain the production trade-offs

- **State and isolation.** Explain how state maps resource addresses to managed objects. For a shared deployment, use an access-controlled backend with locking and separate state for dev, CI, and production. A lock serializes state writes. [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- **Drift and import.** The exercise changes the desired inputs to demonstrate a planned update. With a real provider, an external edit can cause drift. Review a refresh-only plan before deciding whether to adopt that change or restore the declared configuration. To bring an existing object under management, declare its resource address and import its identity, then review the subsequent plan. [Drift tutorial](https://developer.hashicorp.com/terraform/tutorials/state/resource-drift) · [Import overview](https://developer.hashicorp.com/terraform/language/import)
- **Review and permissions.** In a CI release, a reviewed change should run tests and produce a plan using environment-specific permissions. Applying a plan should use a dedicated deployment identity and a protected environment. Review replacement and deletion effects before approving.
- **Data warehouse design.** For a Snowflake design discussion, explain why a runtime service role can use a warehouse and read specific schemas while a deployment identity controls grants. Describe how auto-suspend and sizing affect idle cost, resume latency, and concurrent load. The local exercise uses none of those resources.

## Verified result

On December 16, 2026, `bash infra/check.sh` passed on macOS arm64 with Terraform 1.11.4 and 1.17.3. Five Terraform tests passed. The lifecycle recorded one creation, one in-place update, a zero-change plan, and one destruction. The applied Terraform settings produced the baseline and tuned metrics above.
