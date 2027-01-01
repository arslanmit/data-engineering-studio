# What the administrator of the cluster prepares for each environment: three rooms, one key and one disk. No program runs yet.

terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "3.6.0"
    }
  }
}

provider "kubernetes" {} # The address and the certificate of the administrator come from KUBE_*.

variable "deployers" {
  description = "Who may change which environments. Each deployer keeps its state in a room of its own."
  type        = map(list(string))
  default     = { production = ["production"], staging = ["staging"] }
}

locals {
  environments = toset(flatten(values(var.deployers)))
  deployer_of  = merge([for name, places in var.deployers : { for place in places : place => name }]...)
}

resource "kubernetes_namespace_v1" "rewards" {
  for_each = local.environments
  metadata {
    name = "rewards-${each.key}"
    labels = {
      environment                          = each.key
      "pod-security.kubernetes.io/enforce" = "restricted" # The API refuses a pod that wants to be root.
    }
  }
}

resource "kubernetes_namespace_v1" "state" {
  for_each = var.deployers
  metadata {
    name = "state-${each.key}"
  }
}

resource "kubernetes_namespace_v1" "deployer" {
  for_each = var.deployers
  metadata {
    name = "deployer-${each.key}"
  }
}

resource "kubernetes_service_account_v1" "worker" {
  for_each = local.environments
  metadata {
    name      = "worker"
    namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
  }
}

# The deployer lives in a room of its own and may do nothing there. Whoever can write a secret or start a pod in a room
# can use each of its accounts, and with a secret even by a key that never ends.
resource "kubernetes_service_account_v1" "deployer" {
  for_each = var.deployers
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.deployer[each.key].metadata[0].name
  }
}

resource "kubernetes_role_v1" "state" {
  for_each = var.deployers
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.state[each.key].metadata[0].name
  }
  rule {
    api_groups = [""]
    resources  = ["secrets"] # Terraform keeps its state in one. It asks for the list, so nothing else may lie in this room.
    verbs      = ["get", "list", "create", "update"]
  }
  rule {
    api_groups = ["coordination.k8s.io"]
    resources  = ["leases"] # The lock of the state.
    verbs      = ["get", "create", "update"]
  }
}

resource "kubernetes_role_v1" "rewards" {
  for_each = local.environments
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
  }
  rule {
    api_groups = [""]
    resources  = ["configmaps", "secrets"]
    verbs      = ["get", "create", "patch", "delete"]
  }
  rule {
    api_groups = [""]
    resources  = ["persistentvolumeclaims"]
    verbs      = ["get", "create", "delete"]
  }
  rule {
    api_groups = ["apps"]
    resources  = ["deployments"]
    verbs      = ["get", "create", "patch", "delete"]
  }
}

resource "kubernetes_role_binding_v1" "state" {
  for_each = var.deployers
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.state[each.key].metadata[0].name
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.state[each.key].metadata[0].name
  }
  subject {
    kind      = "ServiceAccount"
    name      = "deployer"
    namespace = kubernetes_namespace_v1.deployer[each.key].metadata[0].name
  }
}

resource "kubernetes_role_binding_v1" "rewards" {
  for_each = local.environments
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.rewards[each.key].metadata[0].name
  }
  subject {
    kind      = "ServiceAccount"
    name      = "deployer"
    namespace = kubernetes_namespace_v1.deployer[local.deployer_of[each.key]].metadata[0].name
  }
}

# A disk belongs to the whole cluster and not to a room, so no deployer can create one.
resource "kubernetes_persistent_volume_v1" "ledger" {
  for_each = local.environments
  metadata {
    name   = "ledger-${each.key}"
    labels = { environment = each.key }
  }
  spec {
    capacity                         = { storage = "16Mi" }
    access_modes                     = ["ReadWriteOnce"]
    storage_class_name               = "ledger"
    persistent_volume_reclaim_policy = "Delete" # The data goes with the claim. Nobody would clean it up later.
    claim_ref {
      name      = "ledger"
      namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
    }
    persistent_volume_source {
      host_path {
        path = "/tmp/ledger/${each.key}" # Kubernetes deletes only folders below /tmp for this kind of disk.
        type = "Directory"
      }
    }
  }
}
