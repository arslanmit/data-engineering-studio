# Unsafe: the worker may change everything in its own room, except the rights. "edit" comes with every cluster.

resource "kubernetes_role_binding_v1" "worker" {
  for_each = local.environments
  metadata {
    name      = "worker"
    namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "ClusterRole"
    name      = "edit"
  }
  subject {
    kind      = "ServiceAccount"
    name      = "worker"
    namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
  }
}
