# Databricks workspace exercise

Run `bash lakehouse/workspace/check.sh` from the repository root. Terraform 1.7+, Python 3 and access to the provider registry are required. The check initializes the pinned provider using a temporary data directory, validates its resource schema and runs two mocked plans. Notebook checks cover source headers and Python syntax. Databricks Runtime execution is pending.

| Lakeflow task | Notebook | Behavior |
|---|---|---|
| Bronze | [PySpark](notebooks/bronze.py) | Auto Loader processes new immutable JSON files into an append-only Delta table. Its checkpoint tracks progress. Unexpected fields and type changes go to the rescued data column. |
| Silver | [Scala](notebooks/silver.scala) | Structured Streaming consumes new Bronze commits. The Delta merge skips identical event IDs and fails on conflicting valid payloads. Invalid and rescued data stays in Bronze. |
| Gold | [SQL](notebooks/gold.sql) | Rebuilds the UTC daily aggregate from Silver. Bronze and Silver process incrementally. |

The job is unscheduled. It references an existing Unity Catalog schema, volume and compute. For an approved workspace deployment, choose a workspace folder reserved for the lab and Unity Catalog-enabled Databricks Runtime 15.4 LTS or newer with Scala enabled. Supply `cluster_id`, `schema`, `volume` and `notebook_folder` through Terraform. Use the provider's standard authentication outside source control and review its plan before deployment. The job identity needs catalog and schema usage, volume read and write, and permissions to create and modify tables in the lab schema. Workspace compute and storage can incur charges.

Add a JSON line such as `{"event_id":"demo-1","player_id":"demo-player","event_time":"2026-01-01T00:00:00Z","coins":10}` to a new file in the volume's `incoming` directory. Preserve each checkpoint directory between runs. To test recovery in the approved workspace, rerun a failed lab task with the same checkpoint and compare event IDs, Delta versions and Gold totals. An identical replay leaves the totals unchanged.

Use the [inspection notebook](notebooks/inspection.sql) to inspect rescued fields, query Delta history and select a retained version. The schema-evolution policy rescues new columns for contract review. Approve fields in the contract and backfill from preserved source files with a separate checkpoint and target before switching consumers. Historical queries depend on table and file retention.

References [Auto Loader schema evolution](https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/schema), [Databricks widgets](https://docs.databricks.com/aws/en/notebooks/widgets), and [Terraform Lakeflow job](https://registry.terraform.io/providers/databricks/databricks/1.142.0/docs/resources/job).

The manual Scala performance notebook compares two join plans over synthetic rows and checks output parity. Terraform registers it alongside the scheduled-path notebooks but keeps it outside the three-task job. Running the notebook in a workspace consumes compute. The website reports separate local Spark results.
