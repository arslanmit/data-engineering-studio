terraform {
  required_version = ">= 1.11, < 2.0"
}

variable "workload" {
  description = "Event count and Spark micro-batch input limit for the isolated benchmark."
  type = object({
    events = number
    cap    = number
  })
  default = {
    events = 600
    cap    = 120
  }

  validation {
    condition = (
      floor(var.workload.events) == var.workload.events &&
      floor(var.workload.cap) == var.workload.cap &&
      var.workload.events >= 3 &&
      var.workload.events <= 3000 &&
      var.workload.cap >= 1 &&
      var.workload.cap < var.workload.events
    )
    error_message = "Use an integer event count from 3 to 3000 and an integer cap greater than 0 and smaller than the event count."
  }
}

# The built-in terraform_data resource tracks the workload in local state.
resource "terraform_data" "workload" {
  input = {
    events     = var.workload.events
    cap        = var.workload.cap
    partitions = 3
    scenarios = {
      baseline  = "partition-0"
      optimized = "event-id-modulo-partitions"
    }
  }
}

output "events" {
  description = "Synthetic records produced per scenario."
  value       = terraform_data.workload.output.events
}

output "cap" {
  description = "Spark maximum offsets per trigger and count produced before the restart."
  value       = terraform_data.workload.output.cap
}

output "partitions" {
  description = "Kafka partitions per scenario topic."
  value       = terraform_data.workload.output.partitions
}

output "scenarios" {
  description = "Partition assignment applied by each Scala producer."
  value       = terraform_data.workload.output.scenarios
}

output "resilience_brokers" {
  description = "Dedicated loopback KRaft nodes for the hosted resilience exercise."
  value       = terraform_data.workload.output.partitions
}
