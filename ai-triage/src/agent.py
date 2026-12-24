import os
import json
from datetime import datetime
from openai import AsyncOpenAI
from mcp import ClientSession
from mcp.client.sse import sse_client
from src.storage import InvestigationStep

MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-oss-120b")
MCP_URL = os.getenv("MCP_SERVER_URL", "http://mcp-server:8001/sse")
MODEL_TEMPERATURE = float(os.getenv("MODEL_TEMPERATURE", "0.1"))


def get_client() -> AsyncOpenAI:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key.startswith("your_"):
        raise RuntimeError("GROQ_API_KEY не установлен в .env файле")
    return AsyncOpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=api_key
    )


async def run_investigation(alert_data: dict, investigation_id: str, storage) -> tuple[str, list[InvestigationStep]]:
    """Run investigation and return (report, steps)."""
    steps = []

    async with sse_client(MCP_URL) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            mcp_tools = await session.list_tools()
            openai_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.inputSchema
                    }
                }
                for t in mcp_tools.tools
            ]

            messages = [
                {
                    "role": "system",
                    "content": (
                        "Ты — дежурный SRE-ассистент. Тебе прилетел алерт. "
                        "Используй доступные инструменты, чтобы проверить логи и последние коммиты. "
                        "Отвечай кратко на русском языке: 1) Что сломалось, 2) Вероятная причина, "
                        "3) Что проверить дежурному. Если данных недостаточно — напиши об этом прямо."
                    )
                },
                {
                    "role": "user",
                    "content": f"Сработал алерт мониторинга:\n{json.dumps(alert_data, ensure_ascii=False)}"
                }
            ]

            for _ in range(3):
                response = await get_client().chat.completions.create(
                    model=MODEL_NAME,
                    messages=messages,
                    tools=openai_tools,
                    tool_choice="auto",
                    temperature=MODEL_TEMPERATURE
                )

                msg = response.choices[0].message
                messages.append(msg)

                if msg.tool_calls:
                    for tool_call in msg.tool_calls:
                        func_name = tool_call.function.name
                        func_args = json.loads(tool_call.function.arguments or "{}")

                        mcp_result = await session.call_tool(func_name, arguments=func_args)
                        result_text = mcp_result.content[0].text

                        # Record step
                        step = InvestigationStep(
                            tool_name=func_name,
                            arguments=func_args,
                            result=result_text,
                            timestamp=datetime.now().isoformat()
                        )
                        steps.append(step)
                        storage.add_step(investigation_id, step)

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "name": func_name,
                            "content": result_text
                        })
                else:
                    return msg.content, steps

    return "Не удалось завершить расследование: превышен лимит шагов агента.", steps
