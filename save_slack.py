"""Asks for the Slack values, checks each with Slack, then writes .env"""
import getpass, json, os, re, secrets, urllib.request

API = os.getenv("SLACK_API", "https://slack.com/api/")

def slack(method, token, body=None):
    req = urllib.request.Request(API + method, json.dumps(body or {}).encode(), {
        "Content-Type": "application/json; charset=utf-8", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def ask(label, pattern, check, read):
    while True:
        value = read(f"{label}: ").strip()
        if not re.fullmatch(pattern, value):
            print(f"  Wrong value: you entered {len(value)} characters in the wrong format. Try again.")
            continue
        answer = check(value)
        if answer.get("ok"):
            print("  OK")
            return value
        print("  Slack said:", answer.get("error"), "- try again")

bot = ask("Bot token (starts xoxb-)", r"xoxb-\S+", lambda v: slack("auth.test", v), getpass.getpass)
app = ask("App token (starts xapp-)", r"xapp-\S+", lambda v: slack("apps.connections.open", v), getpass.getpass)
user = ask("Member ID (starts U)", r"[UW][A-Z0-9]{6,}", lambda v: slack(
    "chat.postMessage", bot, {"channel": v, "text": "AgentGate is connected"}), input)

fd = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(f"APPROVER_TOKEN={secrets.token_hex(16)}\nSLACK_BOT_TOKEN={bot}\n"
            f"SLACK_APP_TOKEN={app}\nAPPROVER_SLACK_ID={user}\n")
print("Saved .env. Check Slack for a message from AgentGate.")
