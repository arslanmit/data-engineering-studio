# One environment: the program, the password for the source, the claim on the disk, and the worker.

terraform {
  required_providers {
    kubernetes = {
      source = "hashicorp/kubernetes"
    }
  }
}

variable "environment" {
  type = string
}

variable "source_url" {
  description = "Where the deliveries of all environments wait."
  type        = string
}

variable "password" {
  description = "Opens the deliveries of this environment only."
  type        = string
  sensitive   = true
}

variable "image" {
  type = string
}

variable "ledger" {
  description = "Where the worker writes the awards down."
  type        = string
  default     = "volume"
  validation {
    condition     = contains(["volume", "empty_dir", "container"], var.ledger)
    error_message = "Choose volume, empty_dir or container."
  }
}

variable "token" {
  description = "Whether the worker gets a key to the API of the cluster. It does not need one."
  type        = bool
  default     = false
}

locals {
  namespace = "rewards-${var.environment}"
  labels    = { environment = var.environment, app = "rewards" }
}

resource "kubernetes_config_map_v1" "program" {
  metadata {
    name      = "program"
    namespace = local.namespace
    labels    = local.labels
  }
  data = { "main.py" = file("${path.module}/../main.py") }
}

resource "kubernetes_secret_v1" "source" {
  metadata {
    name      = "source"
    namespace = local.namespace
    labels    = local.labels
  }
  data = { password = var.password }
}

resource "kubernetes_persistent_volume_claim_v1" "ledger" {
  wait_until_bound = false # The worker waits for its disk, and Terraform waits for the worker.
  metadata {
    name      = "ledger"
    namespace = local.namespace
    labels    = local.labels
  }
  spec {
    access_modes       = ["ReadWriteOnce"]
    storage_class_name = "ledger"
    volume_name        = "ledger-${var.environment}"
    resources {
      requests = { storage = "16Mi" }
    }
  }
}

resource "kubernetes_deployment_v1" "worker" {
  metadata {
    name      = "worker"
    namespace = local.namespace
    labels    = local.labels
  }
  timeouts {
    create = "45s"
    update = "45s"
  }
  spec {
    replicas = 1
    strategy {
      type = "Recreate" # The old worker lets go of the ledger before the new one takes it.
    }
    selector {
      match_labels = local.labels
    }
    template {
      metadata {
        labels = local.labels
        annotations = { # A new program or password starts a new worker.
          program  = sha256(file("${path.module}/../main.py"))
          password = nonsensitive(sha256(var.password))
        }
      }
      spec {
        service_account_name             = "worker"
        automount_service_account_token  = var.token # The provider would say true.
        enable_service_links             = false
        termination_grace_period_seconds = 5
        security_context {
          run_as_non_root = true
          run_as_user     = 65534
          run_as_group    = 65534
          seccomp_profile {
            type = "RuntimeDefault"
          }
        }
        container {
          name              = "worker"
          image             = var.image
          image_pull_policy = "Never"
          command           = ["python", "-I", "-B", "-u", "/program/main.py"]
          env {
            name  = "SOURCE"
            value = "${var.source_url}/${var.environment}"
          }
          env {
            name  = "LEDGER"
            value = "/tmp/ledger"
          }
          env {
            name = "PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.source.metadata[0].name
                key  = "password"
              }
            }
          }
          resources {
            requests = { cpu = "10m", memory = "32Mi" }
            limits   = { cpu = "500m", memory = "64Mi" }
          }
          security_context {
            run_as_non_root            = true # The provider would say false here, and that beats the rule of the pod.
            allow_privilege_escalation = false
            read_only_root_filesystem  = var.ledger != "container" # So nobody writes into the container by mistake.
            capabilities {
              drop = ["ALL"]
            }
          }
          volume_mount {
            name       = "program"
            mount_path = "/program"
            read_only  = true
          }
          dynamic "volume_mount" {
            for_each = var.ledger == "container" ? [] : ["ledger"]
            content {
              name       = "ledger"
              mount_path = "/tmp/ledger"
            }
          }
        }
        volume {
          name = "program"
          config_map {
            name = kubernetes_config_map_v1.program.metadata[0].name
          }
        }
        dynamic "volume" {
          for_each = var.ledger == "volume" ? ["ledger"] : []
          content {
            name = "ledger"
            persistent_volume_claim {
              claim_name = kubernetes_persistent_volume_claim_v1.ledger.metadata[0].name
            }
          }
        }
        dynamic "volume" {
          for_each = var.ledger == "empty_dir" ? ["ledger"] : []
          content {
            name = "ledger"
            empty_dir {}
          }
        }
      }
    }
  }
}
