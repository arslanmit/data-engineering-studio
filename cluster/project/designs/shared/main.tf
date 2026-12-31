# Unsafe: one folder for all environments. Whoever runs Terraform here says which one is meant.

terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "3.6.0"
    }
  }
  backend "kubernetes" {
    namespace     = "state-shared"
    secret_suffix = "rewards"
  }
}

provider "kubernetes" {} # The address and the key of the deployer come from KUBE_*, for the state as well.

variable "environment" {
  type = string
}

variable "source_url" {
  type = string
}

variable "password" {
  type      = string
  sensitive = true
}

variable "image" {
  type = string
}

variable "ledger" {
  type    = string
  default = "volume"
}

variable "token" {
  type    = bool
  default = false
}

module "rewards" {
  source      = "../../rewards"
  environment = var.environment
  source_url  = var.source_url
  password    = var.password
  image       = var.image
  ledger      = var.ledger
  token       = var.token
}
