"""Build the public static site from an explicit list of source files."""

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.site_look import LABS, LOOK, SCENES

FILES = (
    *dict.fromkeys((*LOOK, *SCENES, *LABS)),
    "interview.html", "interview.css", "interview.js", "interview-bank.js",
    "interview-code.js", "interview-voice.js", "interview-review.js",
    "delivery.html", "delivery.js", "delivery.css", "release-flow.js", "release-flow.css",
    "workspace.html", "workspace.js", "workspace.css",
    "ingestion.html", "ingestion.js", "ingestion-story.js", "ingestion.css",
    "warehouse.html", "warehouse.js", "warehouse-story.js", "warehouse.css",
    "release.html", "release.js", "release-story.js", "release-digest.js", "release.css",
    "metrics.html", "metrics.js", "metrics-story.js", "metrics.css",
    "cluster.html", "cluster.js", "cluster-story.js", "cluster.css",
    "runner-words.js", "session.js", "execution.html", "execution.js", "execution.css",
    "notebook.html", "notebook.js", "notebook.css", "spark-dag.js", "spark-dag.css",
    "lakehouse.html", "lakehouse.css", "lakehouse.js",
    "flow-player.js",
    "whiteboard.html", "whiteboard.css", "whiteboard.js", "board-review.js", "board-canvas.js", "board-canvas.css",
    "simulator.html", "simulator.css", "simulator.js", "sim-data.js", "sim-stage.js", "sim-stage.css",
    "technical.html", "technical.css", "technical.js", "delivery-nodes.js", "stream-nodes.js",
    "atlas.html",
    "architecture.html", "architecture.css", "architecture.js", "design-lessons.js",
    "resilience.html", "resilience.js", "resilience.css",
    "streaming.html", "streaming.js", "streaming.css",
    "index.html", "site.css", "site.js", "missions.html", "missions.js",
    "learn.html", "learn.css", "learn.js", "curriculum.js", "topics.js", "labs.js", "capstone.js",
)
FIXTURE = ROOT / "pipeline" / "purchase_deliveries.jsonl"


def warehouse_page():
    """Collect what the warehouse page shows: the evidence, the raw rows, the questions and the source."""
    from warehouse import acceptance, lab

    files = {f"project/{name}": body.decode("utf-8") for name, body in lab.project_files().items()}
    shown = sorted((name for name in files if name.endswith((".sql", ".yml", ".py"))), key=lambda name: (
        "/models/" not in name, "/designs/" not in name, name))
    recorded = json.loads((ROOT / "docs/evidence/warehouse.json").read_text(encoding="utf-8"))
    return {
        "evidence": acceptance.validate_evidence(recorded), "questions": lab.questions(),
        "checks": {check.__name__: label for check, label in acceptance.CHECKS.items()},
        "surprises": lab.SURPRISES, "designs": lab.DECISIONS,
        "pages": lab.read_lines(files[f"project/{lab.PAGES}"]), "moves": lab.read_lines(files[f"project/{lab.MOVES}"]),
        "sources": {**{name: files[name] for name in shown},
                    **{name: (ROOT / "warehouse" / name).read_text(encoding="utf-8") for name in ("reconcile.py", "acceptance.py")}},
    }


def release_page():
    """Collect what the release page shows. The host names what the readers saw, so the page never has to judge."""
    from release import acceptance, lab, reconcile

    evidence = json.loads((ROOT / "docs/evidence/release.json").read_text(encoding="utf-8"))
    recorded = acceptance.validate_evidence(evidence)
    runs, names = acceptance.unpack(recorded), []

    def numbers(views):
        names.extend(view for view in dict.fromkeys(views) if view not in names)
        return [names.index(view) for view in views]

    def summary(datasets, case=None):
        """Let the exercise judge a recorded run exactly as it judges a fresh one, and keep what the rows do not say."""
        seen = [step for step in datasets["seen"] if step.get("case") == case]
        found = lab.ReleaseLab.summary(None, {}, {**datasets, "seen": seen})
        return {"views": numbers([step["view"] for step in found["steps"]]),
                "wrong_steps": found["wrong_steps"], "restored": found["restored"],
                "misfits": {step["step"]: step["misfit"] for step in found["steps"] if step["misfit"]}}

    summaries = {
        "designs": [[summary(run["datasets"], case) for case in range(1, len(acceptance.CASES) + 1)]
                    for run in runs["designs"]],
        "stories": [summary(run["datasets"]) for run in runs["stories"]],
        "maps": [[numbers(point["views"]) for point in acceptance.crash_points(run)] for run in runs["maps"]],
    }
    files = lab.project_files()
    return {
        # The evidence stores equal rows once. A summary names a view by its place in "views".
        "evidence": recorded, "checks": {check.__name__: label for check, label in acceptance.CHECKS.items()},
        "cases": acceptance.CASES, "choices": lab.DESIGNS, "safe": acceptance.SAFE,
        "views": names, "whole": [reconcile.NOTHING, reconcile.WINDOW_1, reconcile.WINDOW_2], "summaries": summaries,
        "pages": acceptance.read_lines(files[acceptance.PAGES]),
        "notes": acceptance.read_lines(files[acceptance.NOTES]),
        "sources": {name: (ROOT / "release" / name).read_text(encoding="utf-8") for name in (
            "project/release.py", "project/main.py", "project/parameters.json", "reconcile.py", "acceptance.py")},
    }


def metrics_page():
    """Collect what the metrics page shows. The host says what both reports had to show, so the page never has to work it out."""
    from metrics import acceptance, lab, reconcile

    recorded = acceptance.validate_evidence(json.loads((ROOT / "docs/evidence/metrics.json").read_text(encoding="utf-8")))
    runs, files = acceptance.unpack(recorded), lab.project_files()
    cases = [reconcile.judge(story, *lab.raw_rows(files, chosen)) for chosen, story in acceptance.told(runs["designs"][0])]
    for case in cases:
        case["builds"] = [{name: build[name] for name in ("cohort_day", "cohort_total")} for build in case["builds"]]
    texts = {export["text"] for run in recorded["designs"] for export in run["datasets"]["exports"]}
    names = sorted((name for name in files if not name.startswith("input/")), key=lambda name: (
        "metrics/" not in name, "designs/" not in name, name))
    own = {path.relative_to(lab.OWN).as_posix() for path in lab.OWN.rglob("*") if path.is_file()}
    return {
        # The evidence stores equal rows once. "read" names an exported file by its place there.
        "evidence": recorded, "checks": {check.__name__: label for check, label in acceptance.CHECKS.items()},
        "choices": lab.DECISIONS, "cases": cases, "outcomes": acceptance.outcome_table(runs),
        "read": {number: {"rows": reconcile.read_export(recorded["pool"][number])} for number in sorted(texts)},
        "sources": {**{f"project/{name}": files[name].decode("utf-8") for name in names if name in own and not name.endswith(".json")},
                    **{name: (ROOT / "metrics" / name).read_text(encoding="utf-8") for name in ("reconcile.py", "acceptance.py")}},
    }


def cluster_page():
    """Collect what the cluster page shows. The judge of a fresh run has judged each recorded story too, so the page never has to."""
    from cluster import acceptance, judge, lab

    recorded = acceptance.validate_evidence(json.loads((ROOT / "docs/evidence/cluster.json").read_text(encoding="utf-8")))
    files = {name: body.decode("utf-8") for name, body in lab.project_files().items()}
    names = sorted(files, key=lambda name: (not name.endswith(".tf"), "designs/" in name, name))
    return {
        "evidence": recorded, "checks": {check.__name__: label for check, label in acceptance.CHECKS.items()},
        "choices": {name: list(options) for name, options in lab.CHOICES.items()}, "belongs": lab.BELONGS, "safe": lab.SAFE,
        # One entry for each story of the evidence, in the same order.
        "ends": [{**story, "found": acceptance.ENDS[story["incident"]][tuple(story[name] for name in lab.BELONGS[story["incident"]])]}
                 for story in acceptance.PLAN["stories"]],
        "results": [judge.judge({**lab.SAFE, **run["request"]}, run["datasets"], files["input/deliveries.jsonl"]) for run in recorded["stories"]],
        "sources": {**{f"project/{name}": files[name] for name in names},
                    **{name: (ROOT / "cluster" / name).read_text(encoding="utf-8") for name in ("judge.py", "paper.py", "story.py", "acceptance.py")}},
    }


def modules(every_choice=False):
    """Return the modules that pages import and that no source file has: the missions and the purchase fixture."""
    from scripts.public_missions import build_missions

    rows = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
    return {name: "export default " + json.dumps(data, separators=(",", ":")) + ";\n"
            for name, data in (("mission-fixtures.js", build_missions(every_choice)), ("fixture.js", rows))}


def build(output):
    from scripts.pictures import encode as pictures
    from pipeline.reliability import run
    from pipeline.operations import run as run_operations

    output.mkdir(parents=True)
    shutil.copyfile(ROOT / "lakehouse/performance/evidence.json", output / "performance.json")
    for lab in ("execution", "incidents"):
        shutil.copyfile(ROOT / "lakehouse" / lab / "evidence.json", output / f"{lab}.json")
    sources = (
        "scala/src/main/scala/studio/RewardRelease.scala",
        "scala/src/test/scala/studio/RewardReleaseSuite.scala",
        "infra/release/main.tf", "infra/release/module/main.tf",
        "delivery/check.sh", "delivery/rehearse.py", ".github/workflows/ci.yml",
    )
    (output / "delivery.json").write_text(json.dumps({
        "sources": {name: (ROOT / name).read_text(encoding="utf-8") for name in sources},
        "evidence": json.loads((ROOT / "delivery/evidence.json").read_text()),
    }), encoding="utf-8")
    workspace = ROOT / "lakehouse" / "workspace"
    examples = {
        label: (workspace / path).read_text(encoding="utf-8")
        for label, path in (
            ("PySpark · Auto Loader", "notebooks/bronze.py"),
            ("Scala · MERGE", "notebooks/silver.scala"),
            ("SQL · Gold", "notebooks/gold.sql"),
            ("SQL · Time travel", "notebooks/inspection.sql"),
            ("Scala · Join plans", "notebooks/performance.scala"),
            ("PySpark · Skew", "notebooks/debugging.py"),
            ("Terraform · Jobs", "main.tf"),
        )
    }
    (output / "notebooks.json").write_text(json.dumps(examples), encoding="utf-8")
    from workspace_runner.acceptance import CHECKS, validate_evidence
    recorded = validate_evidence(json.loads((ROOT / "docs/evidence/workspace.json").read_text(encoding="utf-8")))
    (output / "workspace.json").write_text(json.dumps({
        "evidence": recorded, "checks": CHECKS,
        "sources": {name: (ROOT / "workspace_runner" / name).read_text(encoding="utf-8")
                    for name in ("fixtures/rewards/main.py", "runs.py", "store.py", "container.py", "probe.py")},
    }), encoding="utf-8")
    from ingestion import acceptance as ingestion
    recorded = ingestion.validate_evidence(json.loads((ROOT / "docs/evidence/ingestion.json").read_text(encoding="utf-8")))
    (output / "ingestion.json").write_text(json.dumps({
        "evidence": recorded, "checks": {check.__name__: label for check, label in ingestion.CHECKS.items()},
        "feed": ingestion.read_feed(ingestion.project_files()),
        "sources": {name: (ROOT / "ingestion" / name).read_text(encoding="utf-8") for name in (
            "project/increment.sql", "project/worker.py", "project/schema.sql", "project/service.py", "project/main.py",
            "reconcile.py", "acceptance.py")},
    }), encoding="utf-8")
    (output / "warehouse.json").write_text(json.dumps(warehouse_page()), encoding="utf-8")
    (output / "release.json").write_text(json.dumps(release_page(), separators=(",", ":")), encoding="utf-8")
    (output / "metrics.json").write_text(json.dumps(metrics_page(), separators=(",", ":")), encoding="utf-8")
    (output / "cluster.json").write_text(json.dumps(cluster_page(), separators=(",", ":")), encoding="utf-8")
    from scripts.analytics_assets import ASSETS, payload
    (output / "vendor").mkdir()
    (output / "analytics.json").write_bytes(payload())
    for name in (*FILES, *ASSETS):
        shutil.copyfile(ROOT / "site" / name, output / name)
    for name in ("reliability.html", "reliability.js", "studio.css"):
        shutil.copyfile(ROOT / "web" / name, output / name)
    reports = {case: run(case) for case in ("late", "missing", "corrupt")}
    for case, result in reports.items():
        if not all(result[key] for key in ("blocked", "recovered", "idempotent")):
            raise ValueError(f"Unverified recovery replay for {case}")
    (output / "reliability.json").write_text(json.dumps(reports), encoding="utf-8")
    (output / "pictures.json").write_bytes(pictures(reports))
    capture = run_operations()
    measured = capture["measured"]
    scenarios = capture["simulations"]
    if (measured["source"] != "measured" or measured["events"] <= 0 or measured["lag"] != 0
            or measured["events"] != measured["samples"] or measured["samples"] != measured["attempts"]
            or measured["error_rate"] != 0
            or not {"slow_consumer", "stale_source"} <= scenarios.keys()
            or any(case["source"] != "simulation" or not case["timeline"] for case in scenarios.values())):
        raise ValueError("Incomplete or mislabeled operations evidence")
    for name in ("operations.html", "operations.js", "operations.css"):
        shutil.copyfile(ROOT / "web" / name, output / name)
    (output / "operations.json").write_text(json.dumps(capture, allow_nan=False), encoding="utf-8")
    from streaming.resilience import validate as validate_resilience
    resilience = ROOT / "docs" / "evidence" / "resilience.json"
    validate_resilience(json.loads(resilience.read_text(encoding="utf-8")))
    shutil.copyfile(resilience, output / "resilience.json")
    from streaming.verify import validate
    streaming = ROOT / "docs" / "evidence" / "streaming.json"
    validate(json.loads(streaming.read_text(encoding="utf-8")))
    shutil.copyfile(streaming, output / "streaming.json")
    for name, text in modules().items():
        (output / name).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output)
