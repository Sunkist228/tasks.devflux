"""AI processing layer — OpenRouter chat completions via httpx."""

from __future__ import annotations

import json
import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
_HEADERS = {
    "Authorization": f"Bearer {settings.openrouter_api_key}",
    "Content-Type": "application/json",
}

# ── system prompts ──────────────────────────────────────────────────────────

TASK_PARSER_SYSTEM = """\
Ты — персональный ассистент по управлению задачами.
Проанализируй сообщение пользователя и верни JSON (и ТОЛЬКО JSON, без markdown-блоков):
{
  "action": "add" | "complete" | "delete" | "list" | "status_change" | "unknown",
  "title": "краткое название задачи (если action=add)",
  "description": "описание задачи (если action=add, необязательно)",
  "priority": "low" | "medium" | "high" (если action=add, по умолчанию "medium"),
  "tags": ["тег1", "тег2"] (если action=add, необязательно),
  "project": "название проекта (если указан, например 'n8n', 'devflux' - если action=add)",
  "due_date": "дата и время дедлайна в формате ISO 8601 (например '2023-12-31T23:59:00Z'), парси ТОЛЬКО если явно указан срок задач",
  "target": "текст / ключевые слова для поиска задачи (если action=complete/delete/status_change)",
  "new_status": "todo" | "in_progress" | "done" (если action=status_change),
  "reply": "текст ответа пользователю"
}

КРИТИЧЕСКИ ВАЖНЫЕ ПРАВИЛА (по приоритету):

1. ПО УМОЛЧАНИЮ всё — это НОВАЯ ЗАДАЧА (action=add).
   Любое сообщение, описывающее что нужно сделать, — это НОВАЯ ЗАДАЧА.
   Примеры НОВЫХ ЗАДАЧ:
   - "Нужно убрать с кластера n8n" → add (это задача: убрать n8n с кластера)
   - "Надо починить сервер" → add
   - "Купить молоко" → add
   - "Переделать CI/CD" → add
   - "Убрать баг в авторизации" → add (это задача, а НЕ удаление!)

2. УДАЛЕНИЕ задачи из списка (action=delete) — ТОЛЬКО если пользователь
   ЯВНО просит удалить ЗАДАЧУ ИЗ СПИСКА/ДОСКИ:
   - "удали задачу про сервер" → delete
   - "убери из списка задачу X" → delete
   - "сотри задачу X" → delete
   БЕЗ слов "задачу"/"из списка" — это скорее всего НОВАЯ ЗАДАЧА!

3. ЗАВЕРШЕНИЕ (action=complete) — ТОЛЬКО прошедшее время / явное подтверждение:
   - "сделал X", "готово X", "завершил X", "закончил X" → complete

4. СМЕНА СТАТУСА (action=status_change):
   - "в работу X", "начал X", "взял X" → status_change, new_status=in_progress

5. СПИСОК (action=list):
   - "покажи задачи", "что делать", "список" → list

6. Непонятное → action=unknown, reply=пояснение.
"""

SUMMARY_SYSTEM = """\
Ты — персональный ассистент. Сформируй краткий утренний брифинг по задачам.
Начни с "☀️ Доброе утро! Вот твои задачи:" и сгруппируй:
1. 🔥 В работе (in_progress)
2. 📋 К выполнению (todo)
3. ✅ Недавно завершённые (done за последние 24ч, если есть)
Используй эмодзи для приоритетов: 🔴 high, 🟡 medium, 🟢 low.
Если задач нет — напиши что-то мотивирующее.
Выведи только текст сообщения, без JSON.
"""


async def _chat(system: str, user_msg: str) -> str:
    """Send a chat completion request to OpenRouter."""
    payload = {
        "model": settings.openrouter_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.3,
        "max_tokens": 1024,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(_OPENROUTER_URL, headers=_HEADERS, json=payload)
        resp.raise_for_status()
        data = resp.json()
    content: str = data["choices"][0]["message"]["content"]
    return content.strip()


# ── public API ──────────────────────────────────────────────────────────────


async def parse_user_message(text: str) -> dict:
    """Parse a free-form message into a structured action dict.

    Returns a dict with at least ``action`` and ``reply`` keys.
    """
    raw = await _chat(TASK_PARSER_SYSTEM, text)
    # Strip possible markdown fences
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()
    try:
        return json.loads(cleaned)  # type: ignore[no-any-return]
    except json.JSONDecodeError:
        logger.warning("AI returned non-JSON response: %s", raw[:200])
        return {"action": "unknown", "reply": raw}


async def generate_summary(tasks_text: str) -> str:
    """Generate a morning briefing text from a formatted task list."""
    return await _chat(SUMMARY_SYSTEM, tasks_text)
