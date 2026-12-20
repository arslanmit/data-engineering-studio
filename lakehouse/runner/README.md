# Local Spark notebook runner

Build the container and the portfolio site, then serve the site over loopback. From the repository root:

```sh
docker build -t studio-spark-notebook:4.0.3 lakehouse/runner
npm ci --prefix browser_sql --ignore-scripts
npm --prefix browser_sql run build
.venv/bin/python -m scripts.build_site --output _site
```

Start the notebook after building. Use a Python environment with the repository's DuckDB requirements installed to enable grading.

```sh
.venv/bin/python -m lakehouse.runner.server --site _site
```

Open [the local notebook](http://127.0.0.1:8765/notebook.html). The engine starts a fresh Spark session per cell. In SQL, try `SELECT sum(id) FROM range(8)`. In PySpark and Scala, use the prebound session in `spark.range(8).show()`. Each cell must create or load all in-session data it uses. The browser retains your cell editors and outputs during the session.

The cell engine accepts requests only from the site's loopback origin. Docker runs the cell as an unprivileged user with no network, a read-only root, disposable temporary storage, and bounded CPU, memory, process count, output and execution time. It uses no host mounts. Build-time dependency downloads run separately. CI can run the same three-language smoke test, check origin validation and verify timeout cleanup with:

```sh
.venv/bin/python -m lakehouse.runner.smoke
```

The local Spark runtime is Apache Spark 4.0.3 on Java 21. GitHub Pages can run its browser SQL exercise without this runner. The runner does not provision or connect to Databricks.
