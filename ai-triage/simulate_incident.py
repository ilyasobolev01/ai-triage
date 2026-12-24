import time
import json
import urllib.request
from datetime import datetime

LOG_FILE = "app.log"
WEBHOOK_URL = "http://localhost:8000/webhook"


def generate_crash_logs():
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    logs = [
        f"{now} INFO Starting payment-service v1.4.2\n",
        f"{now} WARN Slow query detected (1450ms) on db-prod-01\n",
        f"{now} ERROR ConnectionRefusedError: failed to connect to postgres://admin:SuperSecretPass123@10.0.14.22:5432/payments\n",
        f"{now} CRITICAL Payment worker crashed. Token: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\n"
    ]
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.writelines(logs)
    print(f"[1/2] Ошибки записаны в {LOG_FILE}")


def trigger_alert():
    payload = {
        "alertname": "HighErrorRate",
        "service": "payment-service",
        "severity": "critical",
        "description": "5xx error rate exceeded 15% for 2 minutes"
    }
    req = urllib.request.Request(
        WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        print(f"[2/2] Алерт отправлен. Статус: {resp.status}")


if __name__ == "__main__":
    generate_crash_logs()
    time.sleep(1)
    trigger_alert()
