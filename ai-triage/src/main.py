import os
import io
import logging
import asyncio
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from src.orchestrator import process_alert
from src.storage import storage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

app = FastAPI(title="AI Triage — система автоматического разбора алертов")

# Static files
STATIC_DIR = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Auth
API_TOKEN = os.getenv("API_TOKEN", "")
security = HTTPBearer(auto_error=False)


async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify API token if API_TOKEN is set."""
    if not API_TOKEN:
        return True  # No auth required
    if not credentials or credentials.credentials != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or missing token")
    return True


# --- API Models ---
class TestAlertRequest(BaseModel):
    alertname: str = "HighErrorRate"
    service: str = "payment-service"
    severity: str = "critical"
    description: str = "5xx error rate exceeded 15% for 2 minutes"


class ConfigUpdateRequest(BaseModel):
    mcp_server_url: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    model_name: Optional[str] = None
    temperature: Optional[float] = None


# --- Web UI ---
@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve main web interface."""
    index_path = STATIC_DIR / "index.html"
    return FileResponse(str(index_path))


# --- API Endpoints ---
@app.post("/webhook")
async def webhook(request: Request):
    """Receive alert from monitoring system."""
    alert_data = await request.json()
    inv = storage.create_investigation(alert_data)

    # Process in background
    asyncio.create_task(process_alert(alert_data, inv.id))

    return {"status": "accepted", "investigation_id": inv.id}


@app.get("/api/investigations")
async def list_investigations(limit: int = 50, _=Depends(verify_token)):
    """List recent investigations."""
    investigations = storage.list_investigations(limit)
    return {
        "investigations": [inv.to_dict() for inv in investigations],
        "total": len(investigations)
    }


@app.get("/api/investigations/{inv_id}")
async def get_investigation(inv_id: str, _=Depends(verify_token)):
    """Get investigation details."""
    inv = storage.get_investigation(inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return inv.to_dict()


@app.post("/api/test-alert")
async def send_test_alert(req: TestAlertRequest, _=Depends(verify_token)):
    """Send a test alert and trigger investigation."""
    alert_data = req.model_dump()
    inv = storage.create_investigation(alert_data)

    # Process in background
    asyncio.create_task(process_alert(alert_data, inv.id))

    return {"status": "accepted", "investigation_id": inv.id}


@app.get("/api/config")
async def get_config(_=Depends(verify_token)):
    """Get current configuration (secrets masked)."""
    def mask(value: str | None) -> str:
        if not value or value.startswith("your_"):
            return ""
        if len(value) <= 8:
            return "****"
        return value[:4] + "*" * (len(value) - 8) + value[-4:]

    return {
        "mcp_server_url": os.getenv("MCP_SERVER_URL", ""),
        "telegram_bot_token": mask(os.getenv("TELEGRAM_BOT_TOKEN")),
        "telegram_chat_id": mask(os.getenv("TELEGRAM_CHAT_ID")),
        "model_name": os.getenv("MODEL_NAME", "openai/gpt-oss-120b"),
        "temperature": float(os.getenv("MODEL_TEMPERATURE", "0.1")),
        "github_repo": os.getenv("GITHUB_REPO", ""),
    }


@app.put("/api/config")
async def update_config(req: ConfigUpdateRequest, _=Depends(verify_token)):
    """Update runtime configuration (non-secret values only, secrets require .env change)."""
    updated = []

    if req.model_name:
        os.environ["MODEL_NAME"] = req.model_name
        updated.append("model_name")

    if req.temperature is not None:
        os.environ["MODEL_TEMPERATURE"] = str(req.temperature)
        updated.append("temperature")

    if req.mcp_server_url:
        os.environ["MCP_SERVER_URL"] = req.mcp_server_url
        updated.append("mcp_server_url")

    # Telegram tokens require .env change for security
    if req.telegram_bot_token or req.telegram_chat_id:
        return {
            "status": "partial",
            "updated": updated,
            "message": "Telegram credentials must be updated via .env file for security reasons"
        }

    return {"status": "ok", "updated": updated}


@app.get("/api/export/pdf/{inv_id}")
async def export_pdf(inv_id: str, _=Depends(verify_token)):
    """Export investigation as PDF (HTML-to-PDF via browser print)."""
    inv = storage.get_investigation(inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    html = generate_pdf_html(inv)
    return StreamingResponse(
        io.BytesIO(html.encode("utf-8")),
        media_type="text/html",
        headers={"Content-Disposition": f"inline; filename=triage-{inv_id[:8]}.html"}
    )


def generate_pdf_html(inv) -> str:
    """Generate printable HTML for PDF export."""
    date = datetime.fromisoformat(inv.created_at).strftime("%d.%m.%Y %H:%M")
    severity = inv.alert_data.get("severity", "info")

    import json
    alert_json = json.dumps(inv.alert_data, ensure_ascii=False, indent=2)

    steps_html = ""
    if inv.steps:
        for i, step in enumerate(inv.steps, 1):
            args = json.dumps(step.arguments, ensure_ascii=False, indent=2)
            steps_html += f"""
            <div class="step">
                <h4>Шаг {i}: {step.tool_name}</h4>
                <pre class="args">{args}</pre>
                <pre class="result">{step.result}</pre>
            </div>"""

    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="UTF-8">
<title>AI Triage — {inv.id[:8]}</title>
<style>
body {{ font-family: sans-serif; max-width: 800px; margin: 2rem auto; padding: 0 1rem; color: #222; }}
h1 {{ color: #1a1a2e; border-bottom: 2px solid #58a6ff; padding-bottom: 0.5rem; }}
h2 {{ color: #333; margin-top: 2rem; }}
pre {{ background: #f4f4f4; padding: 1rem; border-radius: 4px; overflow-x: auto; font-size: 0.85rem; }}
.step {{ margin: 1rem 0; padding: 1rem; border-left: 3px solid #58a6ff; background: #fafafa; }}
.step h4 {{ margin: 0 0 0.5rem; color: #58a6ff; }}
.meta {{ color: #666; font-size: 0.9rem; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 3px; font-size: 0.8rem; font-weight: bold; }}
.badge-critical {{ background: #fee; color: #c00; }}
.badge-warning {{ background: #ffe; color: #a80; }}
.badge-info {{ background: #eef; color: #06c; }}
@media print {{ body {{ margin: 0; }} }}
</style></head><body>
<h1>⚡ AI Triage — Отчёт расследования</h1>
<p class="meta">ID: {inv.id}<br>Дата: {date}<br>Статус: {inv.status}</p>
<h2>Исходный алерт <span class="badge badge-{severity}">{severity}</span></h2>
<pre>{alert_json}</pre>
<h2>Ход рассуждений агента</h2>
{steps_html if steps_html else "<p>Шаги отсутствуют</p>"}
<h2>Итоговый отчёт</h2>
<pre>{inv.report or "Нет данных"}</pre>
<script>window.onload = function() {{ window.print(); }};</script>
</body></html>"""


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "ai-triage",
        "investigations_count": len(storage.list_investigations(1000))
    }
