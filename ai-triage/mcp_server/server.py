import os
import requests
from mcp.server.fastmcp import FastMCP
from mcp_server.filter import sanitize_text

mcp = FastMCP("DevOps-Triage-Tools", host="0.0.0.0", port=8001)


@mcp.tool()
def read_recent_logs(lines: int = 30) -> str:
    """Читает последние строки из лог-файла сервиса для поиска ошибок."""
    log_path = os.getenv("LOG_FILE_PATH", "/app/app.log")
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            content = "".join(f.readlines()[-lines:])
        return sanitize_text(content)
    except Exception as e:
        return f"Ошибка чтения логов: {str(e)}"


@mcp.tool()
def get_recent_commits(limit: int = 3) -> str:
    """Получает список последних коммитов в репозитории для проверки недавних изменений."""
    repo = os.getenv("GITHUB_REPO")
    token = os.getenv("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    url = f"https://api.github.com/repos{repo}/commits?per_page={limit}"
    try:
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code != 200:
            return f"Не удалось получить коммиты: HTTP {resp.status_code}"
        commits = [
            f"- {c['sha'][:7]}: {c['commit']['message']} (автор: {c['commit']['author']['name']})"
            for c in resp.json()
        ]
        return sanitize_text("\n".join(commits))
    except Exception as e:
        return f"Ошибка запроса к GitHub: {str(e)}"


if __name__ == "__main__":
    mcp.run(transport="sse")
