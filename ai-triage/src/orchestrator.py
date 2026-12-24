import os
import logging
import requests
from datetime import datetime
from src.agent import run_investigation
from src.storage import storage

logger = logging.getLogger(__name__)


def send_telegram_alert(text: str):
    """Send investigation report to Telegram chat."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or token.startswith("your_"):
        logger.warning("TELEGRAM_BOT_TOKEN не установлен в .env — пропуск отправки в Telegram")
        return False

    if not chat_id or chat_id.startswith("your_"):
        logger.warning("TELEGRAM_CHAT_ID не установлен в .env — пропуск отправки в Telegram")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=5)
        if resp.status_code == 200:
            logger.info(f"Сообщение отправлено в Telegram (chat_id={chat_id})")
            return True
        else:
            logger.error(f"Telegram API вернул {resp.status_code}: {resp.text}")
            return False
    except Exception as e:
        logger.error(f"Ошибка отправки в Telegram: {e}")
        return False


async def process_alert(alert_data: dict, investigation_id: str | None = None) -> dict:
    """Process alert: run investigation, save results, send to Telegram."""
    # Create or retrieve investigation record
    if investigation_id:
        inv = storage.get_investigation(investigation_id)
        if not inv:
            raise ValueError(f"Investigation {investigation_id} not found")
    else:
        inv = storage.create_investigation(alert_data)
        investigation_id = inv.id

    storage.update_investigation(investigation_id, status="processing")
    logger.info(f"Начато расследование {investigation_id} для алерта: {alert_data}")

    try:
        analysis_result, steps = await run_investigation(alert_data, investigation_id, storage)
        logger.info(f"Результат расследования: {analysis_result[:200]}...")

        storage.update_investigation(
            investigation_id,
            status="completed",
            report=analysis_result,
            completed_at=datetime.now().isoformat()
        )

        final_report = f"🚨 AI Triage отчет\n\n{analysis_result}"
        send_telegram_alert(final_report)

        return {"status": "processed", "report": analysis_result, "investigation_id": investigation_id}

    except Exception as e:
        logger.error(f"Ошибка расследования {investigation_id}: {e}")
        storage.update_investigation(
            investigation_id,
            status="failed",
            error=str(e),
            completed_at=datetime.now().isoformat()
        )
        raise
