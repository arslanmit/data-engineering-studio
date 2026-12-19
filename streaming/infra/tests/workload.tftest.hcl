run "default_contract" {
  command = apply

  assert {
    condition     = output.events == 600 && output.cap == 120 && output.partitions == 3
    error_message = "The baseline and optimized workloads must share the same default scale and micro-batch cap."
  }

  assert {
    condition = (
      output.scenarios.baseline == "partition-0" &&
      output.scenarios.optimized == "event-id-modulo-partitions"
    )
    error_message = "The two workloads must compare concentrated and balanced routing."
  }
}

run "reject_unbounded_cap" {
  command = plan

  variables {
    workload = {
      events = 600
      cap    = 600
    }
  }

  expect_failures = [var.workload]
}

run "reject_fractional_counts" {
  command = plan

  variables {
    workload = {
      events = 120.5
      cap    = 12
    }
  }

  expect_failures = [var.workload]
}

run "resilience_cluster" {
  command = apply
  assert {
    condition     = output.resilience_brokers == 3
    error_message = "The failover lab requires a three-member quorum."
  }
}
