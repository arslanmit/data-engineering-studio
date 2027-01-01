# Unsafe: the worker may do everything in the whole cluster. This often begins with "just to get it running".

resource "kubernetes_cluster_role_binding_v1" "worker" {
  for_each = local.environments
  metadata {
    name = "worker-${each.key}"
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "ClusterRole"
    name      = "cluster-admin"
  }
  subject {
    kind      = "ServiceAccount"
    name      = "worker"
    namespace = kubernetes_namespace_v1.rewards[each.key].metadata[0].name
  }
}
