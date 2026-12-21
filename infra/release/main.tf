terraform {
  required_version = ">= 1.11.4, < 2.0.0"

  required_providers {
    local = {
      source  = "hashicorp/local"
      version = "2.5.3"
    }
  }
}

variable "environment" {
  type = string

  validation {
    condition     = contains(["development", "staging"], var.environment)
    error_message = "Choose development or staging."
  }
}

variable "min_players" {
  type = number
}

variable "min_points" {
  type = number
}

module "release" {
  source = "./module"

  environment = var.environment
  artifact    = jsondecode(file("${path.root}/artifact.json"))
  min_players = var.min_players
  min_points  = var.min_points
}

output "manifest" {
  value = module.release.manifest
}
