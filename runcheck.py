"""Запуск цикла и проверка результата."""
import base64
import json
import os
import time

import requests

OWNER = "55TeMeR55"
REPO = "TelegramBotSteam"
API = f"https://api.github.com/repos/{OWNER}/{REPO}"


def headers():
    return {"Authorization": f"token {os.environ['GH_TOKEN']}",
            "User-Agent": "steam-bot-setup",
            "Accept": "application/vnd.github+json"}


r = requests.post(f"{API}/actions/workflows/steam-bot.yml/dispatches",
                  headers=headers(), json={"ref": "main"}, timeout=30)
print("dispatch:", r.status_code)

for _ in range(30):
    time.sleep(20)
    runs = requests.get(f"{API}/actions/workflows/steam-bot.yml/runs",
                        headers=headers(), params={"per_page": 3}, timeout=30).json()
    run = runs["workflow_runs"][0]
    print("run", run["run_number"], run["status"], run.get("conclusion"))
    if run["status"] == "completed":
        print(run["html_url"])
        break

state = requests.get(f"{API}/contents/state/state.json", headers=headers(), timeout=30)
data = json.loads(base64.b64decode(state.json()["content"]))
print("позиции:", data.get("crawls"), "проходов:", data.get("crawl_rounds"),
      "виденных appid:", len(data.get("seen_b64", "")), "sent:", data.get("sent_total"),
      "last_run:", data.get("last_run"))
