mock_provider "databricks" {}

variables {
  cluster_id      = "synthetic-compute"
  schema          = "training.lakehouse_lab"
  volume          = "events"
  notebook_folder = "/Shared/LakehouseLab"
}

run "job_dag" {
  command = plan

  assert {
    condition = (
      length(databricks_job.lab.task) == 3 &&
      databricks_notebook.lab["debugging"].language == "PYTHON" &&
      alltrue([for task in databricks_job.lab.task : task.task_key != "debugging"]) &&
      databricks_notebook.lab["performance"].language == "SCALA" &&
      alltrue([for task in databricks_job.lab.task : task.task_key != "performance"]) &&
      databricks_job.lab.max_concurrent_runs == 1 &&
      databricks_notebook.lab["bronze"].path == "/Shared/LakehouseLab/bronze"
    )
    error_message = "The lab needs three tasks, a single active run, and the notebook prefix."
  }

  assert {
    condition = (
      toset(flatten([for task in databricks_job.lab.task : [
        for dependency in task.depends_on : "${dependency.task_key}>${task.task_key}"
      ]])) == toset(["bronze>silver", "silver>gold"])
    )
    error_message = "Bronze, Silver and Gold must run in order."
  }
}

run "lab_namespace_only" {
  command = plan
  variables {
    schema = "production.sales"
  }
  expect_failures = [var.schema]
}
