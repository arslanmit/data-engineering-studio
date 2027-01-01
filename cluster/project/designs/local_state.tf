# Unsafe: a new computer without the shared state. Terraform keeps a state of its own here, and it is empty.

terraform {
  backend "local" {}
}
