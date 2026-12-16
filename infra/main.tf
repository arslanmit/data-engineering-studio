terraform {
  required_version = ">= 1.11.4, < 2.0.0"
}

variable "traffic" {
  description = "Worker count and partition routing for the synthetic Traffic Storm exercise."
  type = object({
    workers = number
    routing = string
  })
  nullable = false
  default = {
    workers = 1
    routing = "skewed"
  }
}

module "traffic" {
  source = "./modules/traffic"

  traffic = var.traffic
}

output "traffic" {
  description = "Applied configuration for the local Python traffic simulation."
  value       = module.traffic.configuration
}
