"""Preview the trusted Terraform release module with normalized inputs."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


SOURCE = Path(__file__).resolve().parent
ENVIRONMENTS = {"development", "staging"}
EXPECTED_FIELDS = {"environment", "min_players", "min_points"}
DEFAULT_ARTIFACT = {"players": 2, "points": 25}
HCL_LINE = re.compile(r'\s*(environment|min_players|min_points)\s*=\s*("[a-z]+"|[0-9]{1,6})\s*')


def parse(code):
    if not isinstance(code, str) or len(code) > 4096:
        raise ValueError("Use at most 4096 characters of Terraform variables.")
    values = {}
    for line in code.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = HCL_LINE.fullmatch(line)
        if match is None:
            raise ValueError("Use only the three literal variable assignments in the example.")
        name, raw = match.groups()
        if name in values:
            raise ValueError(f"Set {name} once.")
        if name == "environment":
            value = raw.strip('"')
            if not raw.startswith('"') or value not in ENVIRONMENTS:
                raise ValueError('Use "development" or "staging".')
        else:
            if not raw.isascii() or not raw.isdecimal():
                raise ValueError(f"Set {name} to a non-negative whole number.")
            value = int(raw)
        values[name] = value
    if values.keys() != EXPECTED_FIELDS:
        raise ValueError("Provide environment, min_players and min_points.")
    return values


class Terraform:
    def __init__(self, workdir, values, artifact):
        self.root = workdir
        self.root.mkdir()
        shutil.copyfile(SOURCE / "main.tf", self.root / "main.tf")
        lockfile = SOURCE / ".terraform.lock.hcl"
        if lockfile.is_file():
            shutil.copyfile(lockfile, self.root / lockfile.name)
        shutil.copytree(SOURCE / "module", self.root / "module")
        (self.root / "release.auto.tfvars.json").write_text(json.dumps(values), encoding="utf-8")
        (self.root / "artifact.json").write_text(json.dumps(artifact), encoding="utf-8")
        config = self.root / "terraform.rc"
        config.write_text("disable_checkpoint = true\n", encoding="utf-8")
        self.env = {
            "PATH": os.environ["PATH"],
            "TF_IN_AUTOMATION": "1",
            "TF_INPUT": "0",
            "TF_CLI_CONFIG_FILE": str(config),
        }

    def call(self, *arguments, status=0):
        try:
            result = subprocess.run(
                ["terraform", *arguments], cwd=self.root, env=self.env,
                capture_output=True, text=True, timeout=60,
            )
        except FileNotFoundError:
            raise ValueError("Install Terraform to run the local release exercise.") from None
        except subprocess.TimeoutExpired:
            raise ValueError("Terraform exceeded the 60-second command limit.") from None
        result_text = result.stdout + result.stderr
        if result.returncode != status:
            raise ValueError(result_text[-6000:])
        return result_text

    def init(self):
        self.call("init", "-backend=false", "-input=false", "-no-color")
        self.call("validate", "-no-color")

    def plan(self, filename, status, *flags):
        return self.call(
            "plan", "-detailed-exitcode", "-input=false", "-no-color", f"-out={filename}",
            *flags, status=status,
        )

    def apply(self, filename):
        self.call("apply", "-input=false", "-no-color", filename)

    def json(self, *arguments):
        return json.loads(self.call(*arguments))


def run(code):
    values = parse(code)
    with tempfile.TemporaryDirectory(prefix="release-preview-") as scratch:
        terraform = Terraform(Path(scratch) / values["environment"], values, DEFAULT_ARTIFACT)
        terraform.init()
        plan = terraform.plan("preview.tfplan", 2)
        graph = terraform.call("graph", "-plan=preview.tfplan")
        return {"environment": values["environment"], "output": plan + "\n" + graph}
