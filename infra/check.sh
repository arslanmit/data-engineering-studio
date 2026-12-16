#!/usr/bin/env bash
# Exercise Terraform and the synthetic consumer-lag model in a temporary directory.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

terraform -chdir=infra fmt -check -recursive

scratch=$(mktemp -d "${TMPDIR:-/tmp}/studio-terraform.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
mkdir "$scratch/config"
cp infra/main.tf "$scratch/config/"
cp -R infra/modules infra/tests infra/examples "$scratch/config/"

export TF_IN_AUTOMATION=1
export TF_DATA_DIR="$scratch/terraform-data"
export TF_WORKSPACE=default
tf() {
    terraform -chdir="$scratch/config" "$@"
}

expect_plan_exit() {
    local expected=$1
    shift
    local actual=0
    tf plan -input=false -no-color -detailed-exitcode "$@" || actual=$?
    if [[ $actual != "$expected" ]]; then
        printf 'Expected Terraform plan exit status %s, got %s.\n' "$expected" "$actual" >&2
        return 1
    fi
}

tf init -input=false -no-color
tf validate -no-color
tf test -no-color

expect_plan_exit 2 -out="$scratch/default.tfplan"
tf apply -input=false -no-color "$scratch/default.tfplan"
tf output -json traffic | python3 -m infra.traffic > "$scratch/default.json"

# The tuned settings should update the existing resource in place.
expect_plan_exit 2 -var-file=examples/tuned.tfvars -out="$scratch/tuned.tfplan"
tf show -json "$scratch/tuned.tfplan" > "$scratch/tuned-plan.json"
tf apply -input=false -no-color "$scratch/tuned.tfplan"
tf output -json traffic | python3 -m infra.traffic > "$scratch/tuned.json"
expect_plan_exit 0 -var-file=examples/tuned.tfvars

python3 - "$scratch" <<'PY'
import json
import sys
from pathlib import Path

scratch = Path(sys.argv[1])
baseline = json.loads((scratch / "default.json").read_text())
tuned = json.loads((scratch / "tuned.json").read_text())
plan = json.loads((scratch / "tuned-plan.json").read_text())
changes = plan["resource_changes"]
if len(changes) != 1 or changes[0]["change"]["actions"] != ["update"]:
    raise SystemExit("Expected one in-place update to the synthetic configuration")

keys = ("workers", "routing", "peak_lag", "final_lag", "drain_second", "cost_units", "passed")
for label, report, expected in (
    ("Baseline", baseline, (1, "skewed", 900, 600, None, 12, False)),
    ("Tuned", tuned, (2, "balanced", 360, 0, 9, 24, True)),
):
    summary = {key: report[key] for key in keys}
    if tuple(summary.values()) != expected or report["unaccounted_records"] != 0:
        raise SystemExit(f"{label} traffic mismatch: {summary}")
    print(f"{label} {json.dumps(summary)}")
PY

tf destroy -auto-approve -input=false -no-color -var-file=examples/tuned.tfvars
state_resources=$(tf state list)
if [[ -n $state_resources ]]; then
    printf 'Terraform still tracks resources after destroy.\n' >&2
    exit 1
fi
printf 'Terraform lifecycle and synthetic traffic checks passed.\n'
