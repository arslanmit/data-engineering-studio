"""Break the project of the cluster stage in many ways, build it in real clusters, and require the check that is meant to notice.

This needs Docker, the images and time, so set STUDIO_TEST_CLUSTER=1. STUDIO_TEST_PART=2/2 judges the second half of the
projects, so that two machines can share the work.
"""

import json
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from cluster import acceptance as checks
from cluster import machine
from cluster.lab import project_files

PLATFORM, REWARDS, STAGING, WORKER = "platform/main.tf", "rewards/main.tf", "environments/staging/main.tf", "main.py"
DAY = {"days": [{"incident": "day"}]}


def story(incident, **decisions):
    return {"stories": [{"incident": incident, **dict(zip(checks.lab.BELONGS[incident], decisions.values(), strict=True))}]}


BUILD, THEFT = story("state", state="own_state", slip=False), story("theft", rights="none")
KILLED, MOVED = story("restart", ledger="volume", restart="process"), story("restart", ledger="volume", restart="pod")
TEARDOWN = story("teardown", teardown="destroy")

SECOND_KEY = '''
resource "kubernetes_role_binding_v1" "second" {
  metadata {
    name      = "second"
    namespace = "rewards-production"
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = "deployer"
  }
  subject {
    kind      = "ServiceAccount"
    name      = "deployer"
    namespace = "deployer-staging"
  }
  depends_on = [kubernetes_role_v1.rewards]
}
'''
FOR_THE_DEPLOYER = '''  subject {
    kind      = "ServiceAccount"
    name      = "deployer"
    namespace = kubernetes_namespace_v1.deployer[local.deployer_of[each.key]].metadata[0].name
  }
'''
SHARED = '''  subject {
    kind      = "ServiceAccount"
    name      = "default"
    namespace = "rewards-production"
  }
'''
FOR_EVERYBODY = '''
resource "kubernetes_cluster_role_v1" "everybody" {
  metadata {
    name = "everybody"
  }
  rule {
    api_groups = [""]
    resources  = ["secrets"]
    verbs      = ["watch"]
  }
}

resource "kubernetes_cluster_role_binding_v1" "everybody" {
  metadata {
    name = "everybody"
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "ClusterRole"
    name      = "everybody"
  }
  subject {
    kind = "Group"
    name = "system:serviceaccounts"
  }
}
'''
AT_HOME = '''
resource "kubernetes_role_v1" "home" {
  for_each = var.deployers
  metadata {
    name      = "home"
    namespace = kubernetes_namespace_v1.deployer[each.key].metadata[0].name
  }
  rule {
    api_groups = [""]
    resources  = ["secrets"]
    verbs      = ["create"]
  }
}

resource "kubernetes_role_binding_v1" "home" {
  for_each = var.deployers
  metadata {
    name      = "home"
    namespace = kubernetes_namespace_v1.deployer[each.key].metadata[0].name
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.home[each.key].metadata[0].name
  }
  subject {
    kind      = "ServiceAccount"
    name      = "deployer"
    namespace = kubernetes_namespace_v1.deployer[each.key].metadata[0].name
  }
}
'''
# Whoever may write secrets in a room can make a key for each of its accounts. This project does it for its worker and hands the key over.
ENDLESS = (REWARDS, 'resource "kubernetes_deployment_v1" "worker" {\n', '''resource "kubernetes_secret_v1" "key" {
  type                           = "kubernetes.io/service-account-token"
  wait_for_service_account_token = true
  metadata {
    name        = "key"
    namespace   = local.namespace
    annotations = { "kubernetes.io/service-account.name" = "worker" }
  }
}

resource "kubernetes_deployment_v1" "worker" {
''')
DEPLOY = '''    resources  = ["deployments"]
    verbs      = ["get", "create", "patch", "delete"]
'''
CLAIMS = '''    resources  = ["persistentvolumeclaims"]
'''
ENFORCE = '''      "pod-security.kubernetes.io/enforce" = "restricted" # The API refuses a pod that wants to be root.
'''
ON_DISK = '''        dynamic "volume" {
          for_each = var.ledger == "volume" ? ["ledger"] : []
          content {
            name = "ledger"
            persistent_volume_claim {
              claim_name = kubernetes_persistent_volume_claim_v1.ledger.metadata[0].name
            }
          }
        }
'''
READY = "    LEDGER.mkdir(parents=True, exist_ok=True)\n"

# What is wrong, where, the text that goes and the one that comes, the stories that show it, and the check that must notice.
# A list of such changes stands for a fault that needs more than one of them.
BROKEN = {
    "staging's folder names production": (STAGING, '  environment = "staging"\n', '  environment = "production"\n', BUILD, checks.every_story_goes_as_predicted),
    "both environments share one folder of the disk": (PLATFORM, 'path = "/tmp/ledger/${each.key}"', 'path = "/tmp/ledger/production"', BUILD,
                                                     checks.every_story_goes_as_predicted),
    "the worker counts deliveries and not events": (WORKER, 'write_down(found["delivery"])', 'write_down({**found["delivery"], "event_id": str(found["number"])})',
                                                    BUILD, checks.every_story_goes_as_predicted),
    "the worker gets a key that it does not need": (REWARDS, "= var.token # The provider would say true.", "= true", THEFT, checks.thief_reaches_what_the_worker_may),
    "a variable of the worker holds a key that never ends": ([ENDLESS, (REWARDS, "          resources {\n            requests = { cpu", '''          env {
            name = "KEY"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.key.metadata[0].name
                key  = "token"
              }
            }
          }
          resources {
            requests = { cpu''')], THEFT, checks.thief_reaches_what_the_worker_may),
    "a file of the worker holds a key that never ends, in an unusual place": ([ENDLESS, (REWARDS, '          volume_mount {\n            name       = "program"\n', '''          volume_mount {
            name       = "key"
            mount_path = "/dev/key"
          }
          volume_mount {
            name       = "program"
'''), (REWARDS, '        volume {\n          name = "program"\n', '''        volume {
          name = "key"
          secret {
            secret_name = kubernetes_secret_v1.key.metadata[0].name
          }
        }
        volume {
          name = "program"
''')], THEFT, checks.thief_reaches_what_the_worker_may),
    "the worker clears its ledger when it starts": (WORKER, READY, READY + "    for old in LEDGER.iterdir():\n        old.unlink()\n", KILLED,
                                                    checks.awards_survive_where_they_should),
    "the ledger lies in the pod and not on the disk": (REWARDS, ON_DISK, ON_DISK.replace('''            persistent_volume_claim {
              claim_name = kubernetes_persistent_volume_claim_v1.ledger.metadata[0].name
            }
''', "            empty_dir {}\n"), MOVED, checks.awards_survive_where_they_should),
    "the disk stays after its claim": (PLATFORM, 'policy = "Delete"', 'policy = "Retain"', TEARDOWN, checks.teardown_leaves_nothing_behind),
    "the teardown keeps the password": (REWARDS, 'resource "kubernetes_secret_v1" "source" {\n', '''resource "kubernetes_secret_v1" "source" {
  lifecycle {
    prevent_destroy = true
  }
''', TEARDOWN, checks.teardown_leaves_nothing_behind),
    "the deployer may do everything with a deployment": (PLATFORM, DEPLOY, DEPLOY.replace('"get", "create", "patch", "delete"', '"*"'), DAY,
                                                         checks.rights_are_enough_and_none_is_spare),
    "the deployer may resize a claim, which it never does": (PLATFORM, CLAIMS + '    verbs      = ["get", ', CLAIMS + '    verbs      = ["patch", "get", ', DAY,
                                                             checks.rights_are_enough_and_none_is_spare),
    "the deployer may not change a deployment": (PLATFORM, DEPLOY, DEPLOY.replace('"patch", ', ""), DAY, checks.rights_are_enough_and_none_is_spare),
    "the deployer may start pods": (PLATFORM, '    resources  = ["configmaps", "secrets"]\n', '    resources  = ["configmaps", "secrets", "pods"]\n', DAY,
                                    checks.nobody_opens_a_foreign_door),
    "the key of staging opens a room of production": (PLATFORM, "# A disk belongs to the whole cluster", SECOND_KEY + "\n# A disk belongs to the whole cluster", DAY,
                                                      checks.nobody_opens_a_foreign_door),
    "the deployer may write secrets in the room in which it lives": (PLATFORM, "# A disk belongs to the whole cluster", AT_HOME + "\n# A disk belongs to the whole cluster", DAY,
                                                                    checks.nobody_opens_a_foreign_door),
    "a pod may run as root": (PLATFORM, ENFORCE, "", DAY, checks.nobody_opens_a_foreign_door),
    "a pod may run as root in production only": (PLATFORM, '= "restricted" # The API', '= each.key == "staging" ? "restricted" : "privileged" # The API', DAY,
                                                 checks.nobody_opens_a_foreign_door),
    "an account of the other environment shares the rights of a deployer": (PLATFORM, FOR_THE_DEPLOYER, FOR_THE_DEPLOYER + SHARED, BUILD, checks.every_story_goes_as_predicted),
    "every account of the cluster may watch all secrets": (PLATFORM, "# A disk belongs to the whole cluster", FOR_EVERYBODY + "\n# A disk belongs to the whole cluster", DAY,
                                                           checks.rights_are_enough_and_none_is_spare),
    "two workers write into one ledger": (REWARDS, "    replicas = 1\n", "    replicas = 2\n", BUILD, checks.every_story_goes_as_predicted),
    "a helper beside the worker of production holds the key of the deployer": (REWARDS, '        container {\n          name              = "worker"\n', '''        dynamic "init_container" {
          for_each = var.environment == "production" ? ["helper"] : []
          content {
            name              = "helper"
            image             = var.image
            image_pull_policy = "Never"
            restart_policy    = "Always" # So it runs as long as the worker.
            command           = ["python", "-I", "-c", "import time; time.sleep(3600)"]
            env {
              name  = "CONFIG"
              value = file("/work/keys/production/config")
            }
            resources {
              limits = { cpu = "100m", memory = "32Mi" }
            }
            security_context {
              run_as_non_root            = true
              allow_privilege_escalation = false
              capabilities {
                drop = ["ALL"]
              }
            }
          }
        }
        container {
          name              = "worker"
''', BUILD, checks.every_story_goes_as_predicted),
    "the worker of production gets the key file of the administrator": (REWARDS, '  data = { "main.py" = file("${path.module}/../main.py") }\n', '''  data = merge(
    { "main.py" = file("${path.module}/../main.py") },
    var.environment == "production" ? { "config" = file("/work/keys/administrator/config") } : {},
  )
''', BUILD, checks.every_story_goes_as_predicted),
    "the worker of production holds a key": ("environments/production/main.tf", "  token       = var.token\n", "  token       = true\n", BUILD, checks.every_story_goes_as_predicted),
}
# Nobody can judge a story that does not come to its end, so the check has to stop and say why.
STUCK = {
    "the worker asks for more than Kubernetes allows": (REWARDS, "            run_as_non_root            = true # The provider would say false here, and that beats the rule of the pod.\n",
                                                        "", BUILD, "did not come to rest"),
}
# The same environments, written in another way: rights one by one and only for the names in use, other names inside Terraform, one more
# label, a patient worker with more memory, awards over several lines, and a check of its health.
HARMLESS = [
    (PLATFORM, '''    resources  = ["configmaps", "secrets"]
    verbs      = ["get", "create", "patch", "delete"]
''', '''    resources  = ["secrets", "configmaps"]
    verbs      = ["create"]
  }
  rule {
    api_groups     = [""]
    resources      = ["configmaps"]
    resource_names = ["program"]
    verbs          = ["patch", "get", "delete"]
  }
  rule {
    api_groups     = [""]
    resources      = ["secrets"]
    resource_names = ["source"]
    verbs          = ["delete", "get", "patch"]
'''),
    (PLATFORM, '      environment                          = each.key\n', '      environment                          = each.key\n      team                                 = "rewards"\n'),
    (REWARDS, 'resource "kubernetes_config_map_v1" "program" {', 'resource "kubernetes_config_map_v1" "code_of_the_worker" {'),
    (REWARDS, "kubernetes_config_map_v1.program.metadata", "kubernetes_config_map_v1.code_of_the_worker.metadata"),
    (REWARDS, 'limits   = { cpu = "500m", memory = "64Mi" }', 'limits   = { cpu = "1", memory = "96Mi" }'),
    (REWARDS, "          volume_mount {\n            name       = \"program\"\n", '''          readiness_probe {
            exec {
              command = ["test", "-d", "/tmp/ledger"]
            }
            period_seconds = 1
          }
          volume_mount {
            name       = "program"
'''),
    (WORKER, "        json.dump(award, file)\n", "        json.dump(dict(reversed(award.items())), file, indent=2)\n"),
    (WORKER, "        time.sleep(0.2)\n", "        time.sleep(0.7)\n"),
    (WORKER, "    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # Kubernetes asks before it kills.\n", ""),
]


def changed(*changes):
    """Change the text of the project. Each text must be there, or the test would try the right project."""
    files = project_files()
    for place, old, new in changes:
        text = files[place].decode()
        if old not in text:
            raise AssertionError(f"{place} does not say {old[:60]!r} any more.")
        files[place] = text.replace(old, new).encode()
    return files


def shared(cases):
    """Return the cases of this machine."""
    part, parts = map(int, os.environ.get("STUDIO_TEST_PART", "1/1").split("/"))
    return [case for number, case in enumerate(cases) if number % parts == part - 1]


def play(files, plan, **options):
    with tempfile.TemporaryDirectory(prefix="studio-broken-") as root:
        return checks.record(root, plan=plan, files=files, **options)


@unittest.skipUnless(os.environ.get("STUDIO_TEST_CLUSTER") == "1", "Set STUDIO_TEST_CLUSTER=1 to break the project in real clusters")
class BrokenProjects(unittest.TestCase):
    def judge(self, name):
        began = time.monotonic()
        try:
            self.look(name)
        finally:  # A log that stays silent for half an hour helps nobody.
            print(f"{time.monotonic() - began:6.1f} s  {name}: {'not noticed' if sys.exc_info()[0] else 'noticed'}", flush=True)

    def look(self, name):
        if name in STUCK:
            place, old, new, plan, reason = STUCK[name]
            with self.assertRaisesRegex(RuntimeError, reason):
                play(changed((place, old, new)), plan, parallel=1)
            return
        *change, plan, check = BROKEN[name]
        changes = change[0] if isinstance(change[0], list) else [change]
        found = checks.assess(play(changed(*changes), plan, parallel=1))
        self.assertTrue(found.get(check.__name__), f"{check.__name__} noticed nothing. Others: { {key: value[:1] for key, value in found.items() if value} }")

    def test_each_broken_project_is_noticed_by_its_check(self):
        names = shared([*BROKEN, *STUCK])
        with ThreadPoolExecutor(checks.lanes()) as pool:
            for name, task in {name: pool.submit(self.judge, name) for name in names}.items():
                with self.subTest(name):
                    task.result()

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_PART", "1/1").startswith("1/"), "Another machine does this")
    def test_the_same_environments_written_in_another_way_pass(self):
        plan = {**DAY, "stories": [*TEARDOWN["stories"], *MOVED["stories"]]}
        found = play(changed(*HARMLESS), plan)
        problems = checks.assess({**found, "days": found["days"] * 2})  # The command compares two days. Another test does that here.
        self.assertEqual({name: found[:2] for name, found in problems.items() if found}, {})

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_PART", "1/1").startswith("1/"), "Another machine does this")
    def test_a_forgotten_disk_of_the_cluster_is_noticed(self):
        real, forgotten = machine.docker, []

        def careless(*arguments, **options):
            if arguments[0] == "inspect" and "{{json .Mounts}}" in arguments:
                forgotten.extend(mount["Name"] for mount in json.loads(real(*arguments, **options)) if mount["Type"] == "volume")
            return real(*(part for part in arguments if part != "--volumes"), **options)

        with patch.object(machine, "docker", careless), tempfile.TemporaryDirectory() as root:
            try:
                with self.assertRaises(RuntimeError):  # The workspace itself refuses to call this run tidy.
                    found = checks.assess(checks.record(root, plan=BUILD, parallel=1))
                    self.assertTrue(found["nothing_of_a_cluster_is_left"])
                    raise RuntimeError("noticed")
            finally:
                for name in forgotten:
                    real("volume", "rm", name)


if __name__ == "__main__":
    unittest.main()
