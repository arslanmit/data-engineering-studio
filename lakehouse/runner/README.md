# Local Spark notebook runner

Build the container and the portfolio site, then serve the site over loopback. From the repository root:

```sh
docker build -t studio-spark-notebook:4.0.3 lakehouse/runner
npm ci --prefix browser_sql --ignore-scripts
npm --prefix browser_sql run build
.venv/bin/python -m scripts.build_site --output _site
```

Start the notebook after building. Use a Python environment with the repository's DuckDB requirements installed to enable the SQL challenges.

```sh
.venv/bin/python -m lakehouse.runner.server --site _site
```

Open [the local notebook](http://127.0.0.1:8765/notebook.html). Run an individual cell in a fresh Spark session, or **Run selected together** to execute up to six cells in order. A PySpark cell can register a temporary SQL view for a later SQL cell. Scala cells share definitions when run in a Scala-only batch. The Spark session and its data are discarded when the batch ends.

| Cell | Example |
| --- | --- |
| PySpark 1 | `spark.range(8).createOrReplaceTempView("events")` |
| SQL 2 | `SELECT sum(id) AS total FROM events` |
| Scala 1 and 2 in a separate batch | Define `val events = spark.range(8)`, then run `events.show()`. |

The local PySpark and Scala challenge grades an `awards(events)` function against three randomized fixtures. Keep only positive points, preserve duplicates, group by player, and return `player` and `total` in ascending player order. The server computes expected results and returns feedback without printing fixture data. These checks support practice on a trusted local machine.

The workspace uses a second image. [Pull it once](../../workspace_runner/README.md#run-it), then open [the local workspace](http://127.0.0.1:8765/workspace.html) to run, cancel and restore two persistent projects, or [the ingestion exercise](http://127.0.0.1:8765/ingestion.html) to kill a worker and follow its successor. For [the warehouse exercise](http://127.0.0.1:8765/warehouse.html), [build the dbt image](../../warehouse/README.md#run-it) once as well. [The cohort metrics](http://127.0.0.1:8765/metrics.html) use the same image. [The release gate](http://127.0.0.1:8765/release.html) needs only the image of the workspace. [The disposable cluster](http://127.0.0.1:8765/cluster.html) builds a real Kubernetes cluster for each run and [needs images of its own](../../cluster/README.md#run-it). The projects live in `.workspaces/` unless you pass `--workspace`. See [how a run commits](../../workspace_runner/README.md), [how the ingestion recovers](../../ingestion/README.md), [how a backfill ends like a full refresh](../../warehouse/README.md), [how a release goes back](../../release/README.md), [how production survives what happens to staging](../../cluster/README.md) and [how two reports stay equal and right](../../metrics/README.md).

The cell engine accepts requests only from the site's loopback origin. Docker runs the cell as an unprivileged user with no network, a read-only root, disposable temporary storage, and bounded CPU, memory, process count, output and execution time. It uses no host mounts. Build-time dependency downloads run separately. CI can verify individual cells, shared sessions, private grading, origin validation and timeout cleanup with:

```sh
.venv/bin/python -m lakehouse.runner.smoke
```

The local Spark runtime is Apache Spark 4.0.3 on Java 21. GitHub Pages can run its browser SQL exercise without this runner. The runner does not provision or connect to Databricks.
