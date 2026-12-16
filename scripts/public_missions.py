"""Build labeled public cases from the portfolio's synthetic pipeline."""

from pipeline.incident import run_incident
from pipeline.packets import run_fixture
from pipeline.recovery import CHOICES, run_demo as recover
from pipeline.revenue import SOURCE_FILES, run_demo as reconcile
from pipeline.sql_lab import ALTERNATE, REFERENCE, STARTER, execute
from pipeline.purchases import FIXTURE, read_deliveries
from pipeline.traffic import ROUTING_WEIGHTS, simulate


def build_sql_cases():
    queries = {
        "raw": STARTER,
        "amount": "SELECT MIN(transaction_id) AS transaction_id, cents FROM bronze GROUP BY cents ORDER BY transaction_id",
        "transaction": REFERENCE,
    }
    datasets = {"replay": list(read_deliveries(FIXTURE)), "alternate": ALTERNATE}
    return {
        name: {
            "query": query,
            "results": {key: execute(query, rows) for key, rows in datasets.items()},
        }
        for name, query in queries.items()
    }


def build_missions():
    packets = run_fixture()
    return {
        "sql": build_sql_cases(),
        "traffic": {
            f"{workers} workers · {routing}": simulate(workers, routing)
            for workers in range(1, 5)
            for routing in ROUTING_WEIGHTS
        },
        "packets": {
            "Accepted packets": [row for row in packets if row["status"] == "accepted"],
            "Quarantined packets": [row for row in packets if row["status"] != "accepted"],
        },
        "recovery": {choice: recover(choice) for choice in CHOICES},
        "revenue": {
            f"{archive} · {action}": reconcile(archive, recover=action == "restore")
            for archive in SOURCE_FILES
            for action in ("audit", "restore")
        },
        "incident": {
            "Balanced · quarantine · committed": run_incident(2, "balanced", "quarantine", "committed"),
            "Balanced · discard · committed": run_incident(2, "balanced", "discard", "committed"),
            "Balanced · quarantine · optimistic": run_incident(2, "balanced", "quarantine", "optimistic"),
        },
    }
