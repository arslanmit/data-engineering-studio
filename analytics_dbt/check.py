"""Exercise dbt state transitions with a disposable DuckDB project copy."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import duckdb


ROOT = Path(__file__).resolve().parent


def query(project, sql):
    with duckdb.connect(str(project / "check.duckdb"), read_only=True) as database:
        return database.execute(sql).fetchall()


def dbt(project, *args, check=True):
    env = dict(os.environ, STUDIO_DBT_PATH=str(project / "check.duckdb"),
               DBT_SEND_ANONYMOUS_USAGE_STATS="false")
    return subprocess.run(
        ["dbt", "--no-use-colors", *args, "--profiles-dir", str(project)],
        cwd=project, env=env, check=check,
        capture_output=not check, text=not check,
    )


def append(path, record):
    with path.open("a", encoding="utf-8") as output:
        output.write(record + "\n")


def state(project):
    return tuple(
        query(project, f"select * from analytics.{table} order by all")
        for table in ("fct_player_event", "dim_player_current",
                      "dim_player_history", "mart_daily_game_kpis")
    )


def late_keys(project):
    return query(project, """
        select f.player_key, f.version_key
        from analytics.fct_player_event f where f.event_id = 'late-profile'
    """)


def check(project):
    dbt(project, "build")
    baseline = state(project)
    assert [len(table) for table in baseline] == [2682, 65, 65, 46]
    purchase_id, original_amount = query(project, """
        select event_id, amount_cents from analytics.fct_player_event
        where event_type = 'purchase' order by event_id limit 1
    """)[0]
    players = project / "seeds/players.csv"
    events = project / "seeds/events.csv"
    updates = project / "seeds/profile_updates.csv"

    append(events, "late-profile,p065,2026-02-10 14:00:00,purchase,699,0")
    append(events, "late-event,p001,2026-01-15 14:00:00,level_complete,0,0")
    corrected = []
    for line in events.read_text().splitlines():
        fields = line.split(",")
        if fields[0] == purchase_id:
            fields[4] = str(original_amount + 100)
        corrected.append(",".join(fields))
    events.write_text("\n".join(corrected) + "\n")
    dbt(project, "build")
    assert late_keys(project) == [("unknown", "unknown")]
    assert query(project, """
        select count(*), sum(amount_cents) from analytics.fct_player_event
    """) == [(2684, sum(row[5] for row in baseline[0]) + 799)]
    assert query(project, f"""
        select amount_cents from analytics.fct_player_event where event_id = '{purchase_id}'
    """) == [(original_amount + 100,)]

    seed = players.read_text()
    assert "p001,2026-01-01,A,US" in seed
    players.write_text(seed.replace("p001,2026-01-01,A,US", "p001,2026-01-01,A,DE"))
    append(updates, "p001,2026-02-01 00:00:00")
    append(players, "p065,2026-02-09,B,CA")
    dbt(project, "build")
    assert query(project, """
        select country from analytics.dim_player_current where player_id = 'p001'
    """) == [("DE",)]
    assert query(project, """
        select country, cast(valid_from as varchar), cast(valid_to as varchar)
        from analytics.dim_player_history where player_id = 'p001' order by valid_from
    """) == [("US", "2026-01-01 00:00:00", "2026-02-01 00:00:00"),
             ("DE", "2026-02-01 00:00:00", None)]
    assert query(project, """
        select distinct h.country, f.event_at >= timestamp '2026-02-01' as after
        from analytics.fct_player_event f
        join analytics.dim_player_history h using (version_key)
        where f.player_id = 'p001' order by after
    """) == [("US", False), ("DE", True)]
    assert query(project, """
        select c.country, h.country from analytics.fct_player_event f
        join analytics.dim_player_current c using (player_key)
        join analytics.dim_player_history h using (version_key)
        where f.event_id = 'late-profile'
    """) == [("CA", "CA")]

    repaired = state(project)
    dbt(project, "build")
    assert state(project) == repaired, "Replay changed the facts, dimensions or mart"
    dbt(project, "docs", "generate")
    manifest = json.loads((project / "target/manifest.json").read_text())
    fact = manifest["nodes"]["model.gaming_analytics.fct_player_event"]
    dependencies = set(manifest["parent_map"][fact["unique_id"]])
    assert "model.gaming_analytics.dim_player_history" in dependencies
    assert fact["config"]["contract"]["enforced"] is True
    assert (project / "target/catalog.json").is_file()
    schema = project / "models/schema.yml"
    original = schema.read_text()
    column = next(line for line in original.splitlines() if "Synthetic USD cents" in line)
    expected_type = column + "\n        data_type: bigint"
    assert original.count(expected_type) == 1
    schema.write_text(original.replace(expected_type, column + "\n        data_type: varchar"))
    failed_contract = dbt(project, "run", "--full-refresh", "--select", "fct_player_event", check=False)
    assert failed_contract.returncode != 0
    assert "contract" in failed_contract.stdout.lower() and "amount_cents" in failed_contract.stdout, (
        failed_contract.stdout, failed_contract.stderr
    )
    print("Verified initial build, late events, corrections, SCD1/SCD2, late profile repair, exact replay and lineage.")
    print("Enforced fact contract rejected the wrong amount_cents type.")
    print(f"Final row counts for fact, current, history and mart are {[len(table) for table in repaired]}.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="studio-dbt-") as temp:
        project = Path(temp) / "project"
        shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns("target", "logs", ".user.yml", "*.duckdb*"))
        check(project)
