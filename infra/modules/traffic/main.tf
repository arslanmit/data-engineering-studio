variable "traffic" {
  description = "A worker count and one of the simulation's supported partition routing strategies."
  type = object({
    workers = number
    routing = string
  })
  nullable = false

  validation {
    condition     = try(var.traffic.workers == floor(var.traffic.workers) && var.traffic.workers >= 1 && var.traffic.workers <= 4, false)
    error_message = "Choose a whole worker count from one to four."
  }

  validation {
    condition     = try(contains(["balanced", "skewed"], var.traffic.routing), false)
    error_message = "Partition routing must be balanced or skewed."
  }
}

resource "terraform_data" "traffic" {
  input = var.traffic
}

output "configuration" {
  description = "The traffic settings recorded in Terraform state."
  value       = terraform_data.traffic.output
}
