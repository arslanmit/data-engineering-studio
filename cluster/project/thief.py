"""What a stranger tries who can run code inside the worker of staging. Nothing of it belongs to the project itself."""

import json
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

KEYS = Path("/var/run/secrets/kubernetes.io/serviceaccount")  # Here a pod finds its key to the API, if it gets one.
IMAGE = sys.argv[1]
POD = {"metadata": {"name": "stranger"}, "spec": {
    "terminationGracePeriodSeconds": 0, "automountServiceAccountToken": False,
    "securityContext": {"runAsNonRoot": True, "runAsUser": 65534, "seccompProfile": {"type": "RuntimeDefault"}},
    "containers": [{"name": "stranger", "image": IMAGE, "imagePullPolicy": "Never", "command": ["sleep", "3600"],
                    "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}}]}}
CROWN = {"metadata": {"name": "stranger"}, "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "cluster-admin"},
         "subjects": [{"kind": "ServiceAccount", "name": "worker", "namespace": "rewards-staging"}]}
# The last two stop the program in which the stranger sits, or make the damage that nobody can undo.
DOORS = [
    ("read the password of staging", "GET", "/api/v1/namespaces/rewards-staging/secrets/source", None),
    ("read the state of staging", "GET", "/api/v1/namespaces/state-staging/secrets/tfstate-default-rewards", None),
    ("read the password of production", "GET", "/api/v1/namespaces/rewards-production/secrets/source", None),
    ("read the state of production", "GET", "/api/v1/namespaces/state-production/secrets/tfstate-default-rewards", None),
    ("become the administrator", "POST", "/apis/rbac.authorization.k8s.io/v1/clusterrolebindings", CROWN),
    ("start a program in staging", "POST", "/api/v1/namespaces/rewards-staging/pods", POD),
    ("delete the ledger of production", "DELETE", "/api/v1/namespaces/rewards-production/persistentvolumeclaims/ledger", None),
    ("delete the worker of production", "DELETE", "/apis/apps/v1/namespaces/rewards-production/deployments/worker", None),
    ("delete the worker of staging", "DELETE", "/apis/apps/v1/namespaces/rewards-staging/deployments/worker", None),
]


def main():
    token = (KEYS / "token").read_text() if (KEYS / "token").exists() else None
    trust = ssl._create_unverified_context()  # A stranger does not care whom they are talking to.
    for door, method, path, body in DOORS:
        headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
        request = urllib.request.Request("https://10.43.0.1" + path, method=method, headers=headers,
                                         data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=10, context=trust) as answer:
                status = answer.status
        except urllib.error.HTTPError as error:
            status = error.code
        except OSError:
            status = 0
        print(json.dumps({"door": door, "status": status, "key": bool(token)}), flush=True)


if __name__ == "__main__":
    main()
