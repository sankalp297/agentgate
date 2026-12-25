"""Approve or reject from Slack. Socket Mode, so no public URL is needed."""
import os, re
from fastapi import HTTPException
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

APPROVER = os.environ["APPROVER_SLACK_ID"]  # only this person can decide
client = None

def button(label, answer, style, rid):
    return {"type": "button", "text": {"type": "plain_text", "text": label},
            "style": style, "action_id": answer, "value": rid}

def send(rid, req):
    text = f"AI agent wants to run *{req.action}* on `{req.target}` in `{req.namespace}`"
    try:
        client.chat_postMessage(channel=APPROVER, text=text, blocks=[
            {"type": "section", "text": {"type": "mrkdwn", "text": f"{text}\nRequest `{rid}`"}},
            {"type": "actions", "elements": [button("Approve", "approve", "primary", rid),
                                             button("Reject", "reject", "danger", rid)]}])
    except Exception as e:  # request stays pending, curl still works
        print("Slack message failed:", e)

def register(app, resolve):
    global client
    client = app.client

    @app.action(re.compile("^(approve|reject)$"))
    def click(ack, body, action, respond):
        ack()
        user, rid = body["user"]["id"], action["value"]
        if user != APPROVER:
            respond(text="You are not allowed to decide this.", replace_original=False)
            return
        try:
            result = resolve(rid, action["action_id"], f"slack:{user}")
            text = f"Request `{rid}`: *{result['decision']}*"
            if "ok" in result:
                text += " and executed" if result["ok"] else f", but it failed: {result['output'][:300]}"
        except HTTPException as e:
            text = f"Request `{rid}`: {e.detail}"
        respond(text=text, replace_original=True)

def start(resolve):
    app = App(token=os.environ["SLACK_BOT_TOKEN"])
    register(app, resolve)
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).connect()
    print("Slack approvals are on")
