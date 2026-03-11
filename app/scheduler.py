"""APScheduler-based daily summary sender."""

from __future__ import annotations

import datetime as dt
import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.ai import generate_summary
from app.config import settings
from app.database import get_session
from app.models import Task, TaskPriority, TaskStatus

logger = logging.getLogger(__name__)

_PRIORITY_EMOJI = {
    TaskPriority.LOW: "🟢",
    TaskPriority.MEDIUM: "🟡",
    TaskPriority.HIGH: "🔴",
}

_DAY_MAP = {"mon": "0", "tue": "1", "wed": "2", "thu": "3", "fri": "4", "sat": "5", "sun": "6"}


def _build_cron_days(days: list[str]) -> str:
    """Convert ['mon','tue',...] into APScheduler CronTrigger day_of_week string."""
    return ",".join(_DAY_MAP.get(d, d) for d in days)


async def _send_summary(bot: Bot) -> None:
    """Fetch active tasks, ask AI for summary, send to admin."""
    logger.info("Generating daily summary …")
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task)
            .where(Task.chat_id == settings.admin_chat_id)
            .where(Task.status != TaskStatus.ARCHIVED)
            .order_by(Task.status, Task.priority.desc())
        )
        tasks = list(result.scalars().all())

    if not tasks:
        await bot.send_message(settings.admin_chat_id, "☀️ Доброе утро! Задач пока нет — наслаждайся свободой 🎉")
        return

    # Build plain-text list for AI
    lines: list[str] = []
    for t in tasks:
        pe = _PRIORITY_EMOJI.get(t.priority, "")
        status_label = t.status.value
        tags = " ".join(f"#{tag}" for tag in (t.tags or []))
        line = f"[{status_label}] {pe} {t.title}"
        if tags:
            line += f"  {tags}"
        if t.completed_at:
            line += f"  (завершена: {t.completed_at:%d.%m %H:%M})"
        lines.append(line)

    tasks_text = "\n".join(lines)
    try:
        summary = await generate_summary(tasks_text)
    except Exception:
        logger.exception("AI summary generation failed, sending raw list")
        summary = "☀️ Доброе утро! Вот твои задачи:\n\n" + tasks_text

    await bot.send_message(settings.admin_chat_id, summary, parse_mode="HTML")
    logger.info("Daily summary sent (%d tasks)", len(tasks))


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    """Create and configure the APScheduler instance."""
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    day_of_week = _build_cron_days(settings.summary_weekdays)

    trigger = CronTrigger(
        hour=settings.summary_hour,
        minute=0,
        day_of_week=day_of_week,
        timezone="Europe/Moscow",
    )
    scheduler.add_job(_send_summary, trigger, args=[bot], id="daily_summary")
    logger.info(
        "Scheduler configured: summary at %02d:00 on %s",
        settings.summary_hour,
        settings.summary_days,
    )
    return scheduler
