#!/usr/bin/env python3
"""/na-slack-dm の状態（on/off）を読み書きする。on のとき hub は終わった作業を Slack DM で報告し、DM の返信を監視する。
使い方: hub_slack_dm.py [on|off|status]"""
import json, os, sys, time, subprocess
P = os.path.expanduser("~/.local/share/ticket-v2/hub/slack_dm.json")
def load():
    try: return json.load(open(P))
    except Exception: return {"on": False}
def main():
    a = (sys.argv[1:] or ["status"])[0]
    d = load()
    if a in ("on", "off"):
        d = {"on": a == "on", "updated": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        json.dump(d, open(P, "w"), ensure_ascii=False)
        if a == "off":
            subprocess.run(["pkill", "-f", "slack_reply_watch.sh"])
    w = subprocess.run(["pgrep", "-f", "slack_reply_watch.sh"], capture_output=True).returncode == 0
    print(f"Slack DM: {'on' if d.get('on') else 'off'}（{d.get('updated','-')}）・返信の監視: {'動いている' if w else '止まっている'}")
main()
