run "default_profile" {
  command = apply

  assert {
    condition     = output.traffic.workers == 1 && output.traffic.routing == "skewed"
    error_message = "The default profile must match the incident baseline."
  }
}

run "tuned_profile" {
  command = apply

  variables {
    traffic = {
      workers = 2
      routing = "balanced"
    }
  }

  assert {
    condition     = output.traffic.workers == 2 && output.traffic.routing == "balanced"
    error_message = "The output must match the applied worker and routing settings."
  }
}

run "reject_fractional_workers" {
  command = plan

  module {
    source = "./modules/traffic"
  }

  variables {
    traffic = {
      workers = 1.5
      routing = "balanced"
    }
  }

  expect_failures = [var.traffic]
}

run "reject_workers_beyond_partitions" {
  command = plan

  module {
    source = "./modules/traffic"
  }

  variables {
    traffic = {
      workers = 5
      routing = "balanced"
    }
  }

  expect_failures = [var.traffic]
}

run "reject_unsupported_routing" {
  command = plan

  module {
    source = "./modules/traffic"
  }

  variables {
    traffic = {
      workers = 2
      routing = "unknown"
    }
  }

  expect_failures = [var.traffic]
}
