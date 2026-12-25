import json, os, re, secrets, subprocess, uuid
from datetime import datetime, timezone
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

app = FastAPI(title="AgentGate")
TOKEN = os.environ["APPROVER_TOKEN"]  # only the human knows this
NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
NAMESPACES = {"shop"}

# The rules. Anything not listed here is blocked.
POLICY = {
    "get_pods": "allow",
    "get_deployment": "allow",
    "get_events": "allow",
    "get_logs": "allow",
    "rollback": "approve",
    "delete_namespace": "block",
}
COMMANDS = {
    "get_deployment": lambda ns, t: ["get", "deployment", t, "-n", ns, "-o", "wide"],
    "get_pods": lambda ns, t: ["get", "pods", "-n", ns],
    "get_events": lambda ns, t: ["get", "events", "-n", ns, "--field-selector=type=Warning", "--sort-by=.lastTimestamp"],
    "get_logs": lambda ns, t: ["logs", f"deployment/{t}", "-n", ns, "--tail=50"],
    "rollback": lambda ns, t: ["rollout", "undo", f"deployment/{t}", "-n", ns],
}
pending = {}
slack = None

class Action(BaseModel):
    action: str = Field(max_length=64)
    namespace: str = Field("shop", max_length=64)
    target: str = Field("payment", max_length=64)

def audit(decision, req, **extra):
    row = {"time": datetime.now(timezone.utc).isoformat(), "decision": decision,
           **req.model_dump(), **extra}
    with open("audit.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")

def run(req):
    cmd = ["kubectl", *COMMANDS[req.action](req.namespace, req.target)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "kubectl timed out"}
    return {"ok": r.returncode == 0, "output": r.stdout + r.stderr}

def is_stuck(req):
    """True only if the rollout is unfinished right now."""
    try:
        r = subprocess.run(["kubectl", "rollout", "status", f"deployment/{req.target}",
                            "-n", req.namespace, "--watch=false"],
                           capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return False
    out = r.stdout + r.stderr
    return "Waiting for deployment" in out or "exceeded its progress deadline" in out

@app.get("/")
def dashboard():
    return FileResponse("dashboard.html")

@app.get("/state")
def state():
    try:
        with open("audit.jsonl") as f:
            rows = [json.loads(line) for line in f.readlines()[-200:]]
    except FileNotFoundError:
        rows = []
    return {"rows": rows, "pending": [{"id": i, **r.model_dump()} for i, r in list(pending.items())]}

@app.post("/actions")
def request_action(req: Action):
    rule = POLICY.get(req.action, "block")
    if req.namespace not in NAMESPACES or not NAME.fullmatch(req.target):
        rule = "block"
    if rule == "block":
        audit("blocked", req)
        raise HTTPException(403, "Blocked by AgentGate policy")
    if rule == "approve":
        for rid, waiting in pending.items():
            if waiting == req:
                return {"decision": "pending", "id": rid, "note": "already waiting for a human"}
        if req.action == "rollback" and not is_stuck(req):
            audit("refused", req, reason="no stuck rollout")
            raise HTTPException(409, "Refused: no stuck rollout, so nothing to roll back")
        rid = uuid.uuid4().hex[:8]
        pending[rid] = req
        audit("pending", req, id=rid)
        if slack:
            slack.send(rid, req)
        return {"decision": "pending", "id": rid}
    audit("allowed", req)
    return {"decision": "allowed", **run(req)}

@app.post("/approvals/{rid}/{answer}")
def decide(rid: str, answer: str, x_approver_token: str = Header("")):
    if not secrets.compare_digest(x_approver_token.encode(), TOKEN.encode()):
        raise HTTPException(401, "Wrong approver token")
    if answer not in ("approve", "reject"):
        raise HTTPException(400, "Use approve or reject")
    return resolve(rid, answer, "token")

def resolve(rid, answer, by):
    req = pending.pop(rid, None)
    if req is None:
        raise HTTPException(404, "No such pending request")
    if answer == "reject":
        audit("rejected", req, id=rid, by=by)
        return {"decision": "rejected"}
    if req.action == "rollback" and not is_stuck(req):
        audit("expired", req, id=rid, reason="no stuck rollout")
        raise HTTPException(409, "Not run: the rollout is no longer stuck")
    audit("approved", req, id=rid, by=by)
    result = run(req)
    audit("executed", req, id=rid, ok=result["ok"])
    return {"decision": "approved", **result}

if os.getenv("SLACK_BOT_TOKEN"):
    import slack_approvals as slack
    slack.start(resolve)
