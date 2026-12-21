terraform {
  required_version = ">= 1.7"
  required_providers {
    databricks = {
      source  = "databricks/databricks"
      version = "1.142.0"
    }
  }
}

variable "cluster_id" {
  description = "ID of pre-authorized, Unity Catalog-enabled Databricks Runtime 15.4 LTS+ development compute with Scala support."
  type        = string
}

variable "schema" {
  description = "Existing Unity Catalog schema in an isolated training catalog, such as training.lakehouse_lab."
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9_]*[.][a-z][a-z0-9_]*_lab$", var.schema))
    error_message = "Use an isolated namespace such as training.lakehouse_lab."
  }
}

variable "volume" {
  description = "Existing volume in that schema with separate incoming, schema and checkpoint directories."
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9_]*$", var.volume))
    error_message = "Use a lower-case Unity Catalog volume identifier."
  }
}

variable "notebook_folder" {
  description = "Existing workspace directory reserved for the exercise."
  type        = string
}

locals {
  notebooks = {
    debugging   = { file = "debugging.py", language = "PYTHON" }
    performance = { file = "performance.scala", language = "SCALA" }
    bronze      = { file = "bronze.py", language = "PYTHON" }
    silver      = { file = "silver.scala", language = "SCALA" }
    gold        = { file = "gold.sql", language = "SQL" }
  }
}

resource "databricks_notebook" "lab" {
  for_each = local.notebooks
  source   = "${path.module}/notebooks/${each.value.file}"
  language = each.value.language
  path     = "${trimsuffix(var.notebook_folder, "/")}/${each.key}"
}

resource "databricks_job" "lab" {
  name                = "Lakehouse Engineering Lab"
  max_concurrent_runs = 1
  timeout_seconds     = 1800

  task {
    task_key            = "bronze"
    existing_cluster_id = var.cluster_id
    max_retries         = 1
    notebook_task {
      notebook_path   = databricks_notebook.lab["bronze"].path
      base_parameters = { schema = var.schema, volume = var.volume }
    }
  }

  task {
    task_key            = "silver"
    existing_cluster_id = var.cluster_id
    max_retries         = 1
    depends_on {
      task_key = "bronze"
    }
    notebook_task {
      notebook_path   = databricks_notebook.lab["silver"].path
      base_parameters = { schema = var.schema, volume = var.volume }
    }
  }

  task {
    task_key            = "gold"
    existing_cluster_id = var.cluster_id
    depends_on {
      task_key = "silver"
    }
    notebook_task {
      notebook_path   = databricks_notebook.lab["gold"].path
      base_parameters = { schema = var.schema }
    }
  }
}
