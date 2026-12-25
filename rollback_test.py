"""A real bad release must still be fixable through the gate."""
import json, os, subprocess, sys, time, urllib.request

BASE = "http://localhost:8000"
TOKEN = os.environ["APPROVER_TOKEN"]

def kubectl(*args):
    return subprocess.run(["kubectl", *args, "-n", "shop"], check=True,
                          capture_output=True, text=True).stdout.strip()

def post(path, body, headers=None):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def image():
    return kubectl("get", "deployment", "payment", "-o",
                   "jsonpath={.spec.template.spec.containers[0].image}")

good = image()
kubectl("set", "image", "deployment/payment", "nginx=nginx:broken-test")
try:
    time.sleep(10)
    asked = post("/actions", {"action": "rollback"})
    assert asked["decision"] == "pending", asked
    assert image() == "nginx:broken-test", "changed before approval!"
    done = post(f"/approvals/{asked['id']}/approve", {}, {"X-Approver-Token": TOKEN})
    assert done["ok"], done
    kubectl("rollout", "status", "deployment/payment", "--timeout=60s")
    assert image() == good, image()
    print("PASS  waited for approval, then rolled back to", good)
except Exception as e:
    kubectl("set", "image", "deployment/payment", f"nginx={good}")
    sys.exit(f"FAIL  {e} (app restored to {good})")
