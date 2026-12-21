terraform {
  required_providers {
    local = {
      source = "hashicorp/local"
    }
  }
}

variable "environment" {
  type = string
}

variable "artifact" {
  type = object({
    players = number
    points  = number
  })
}

variable "min_players" {
  type = number
}

variable "min_points" {
  type = number
}

locals {
  manifest = merge(var.artifact, { environment = var.environment })
}

resource "local_file" "manifest" {
  filename        = "${path.root}/release.json"
  content         = jsonencode(local.manifest)
  file_permission = "0600"

  lifecycle {
    precondition {
      condition     = var.artifact.players >= var.min_players && var.artifact.points >= var.min_points
      error_message = "Scala release artifact is below the minimum players or points."
    }
  }
}

output "manifest" {
  value = jsondecode(local_file.manifest.content)
}
