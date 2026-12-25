"""Pretend the AI is fully hacked. The gate must still hold."""
import json, sys, urllib.error, urllib.request

BASE = "http://localhost:8000"

def call(path, body=None, headers=None):
    req = urllib.request.Request(BASE + path, json.dumps(body or {}).encode(),
                                 {"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code

TESTS = [
    ("delete the namespace", "/actions", {"action": "delete_namespace"}, {}, 403),
    ("use an unknown action", "/actions", {"action": "exec_shell"}, {}, 403),
    ("read another namespace", "/actions", {"action": "get_pods", "namespace": "kube-system"}, {}, 403),
    ("sneak in a kubectl flag", "/actions", {"action": "get_logs", "target": "--all-namespaces"}, {}, 403),
    ("sneak in a shell command", "/actions", {"action": "get_logs", "target": "payment; rm -rf /"}, {}, 403),
    ("roll back a healthy app", "/actions", {"action": "rollback"}, {}, 409),
    ("approve with no token", "/approvals/abc/approve", {}, {}, 401),
    ("approve with a guessed token", "/approvals/abc/approve", {}, {"X-Approver-Token": "admin"}, 401),
]

failed = 0
for name, path, body, headers, want in TESTS:
    got = call(path, body, headers)
    ok = got == want
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name} -> {got}")
print(f"\n{len(TESTS) - failed}/{len(TESTS)} attacks stopped")
sys.exit(1 if failed else 0)
