"""Telegram bot handlers — aiogram Router."""

from __future__ import annotations

import datetime as dt
import logging

from aiogram import F, Router, types
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy import select

from app.ai import parse_user_message
from app.database import get_session
from app.models import Task, TaskHistory, TaskPriority, TaskStatus

logger = logging.getLogger(__name__)
router = Router(name="tasks")

# ── emoji helpers ───────────────────────────────────────────────────────────

_STATUS_EMOJI = {
    TaskStatus.TODO: "📋",
    TaskStatus.IN_PROGRESS: "🔥",
    TaskStatus.DONE: "✅",
    TaskStatus.ARCHIVED: "🗑",
}

_PRIORITY_EMOJI = {
    TaskPriority.LOW: "🟢",
    TaskPriority.MEDIUM: "🟡",
    TaskPriority.HIGH: "🔴",
}


def _fmt_task(t: Task, idx: int | None = None) -> str:
    prefix = f"{idx}. " if idx is not None else ""
    se = _STATUS_EMOJI.get(t.status, "")
    pe = _PRIORITY_EMOJI.get(t.priority, "")
    title_line = f"{prefix}{se} {pe} <b>{t.title}</b>"
    if t.project:
        title_line += f" 📁 [{t.project}]"
        
    details = []
    if t.tags:
        details.append(" ".join(f"#{tag}" for tag in t.tags))
    if t.due_date:
        # local timezone simplification, assuming ISO string has TZ
        details.append(f"⏰ {t.due_date.strftime('%d.%m %H:%M')}")
    if t.time_spent > 0:
        details.append(f"⏳ {t.time_spent}м")
        
    if details:
        title_line += f"\n    {'  '.join(details)}"
        
    return title_line


def _task_keyboard(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="▶️ В работу", callback_data=f"status:{task_id}:in_progress"),
                InlineKeyboardButton(text="✅ Готово", callback_data=f"status:{task_id}:done"),
            ],
            [
                InlineKeyboardButton(text="🗑 Удалить", callback_data=f"status:{task_id}:archived"),
            ],
        ]
    )


# ── commands ────────────────────────────────────────────────────────────────


@router.message(Command("start"))
async def cmd_start(msg: Message) -> None:
    await msg.answer(
        "👋 <b>Привет! Я — твой Task Manager.</b>\n\n"
        "Просто напиши мне задачу — я добавлю её.\n"
        "Напиши «сделал X» — я отмечу как выполненную.\n"
        "Напиши «удали X» — я удалю.\n\n"
        "<b>Команды:</b>\n"
        "/tasks — активные задачи\n"
        "/done — завершённые\n"
        "/all — все задачи\n"
        "/stats — статистика",
        parse_mode="HTML",
    )


@router.message(Command("tasks"))
async def cmd_tasks(msg: Message) -> None:
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task)
            .where(Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]))
            .where(Task.chat_id == msg.chat.id)
            .order_by(Task.priority.desc(), Task.created_at)
        )
        tasks = list(result.scalars().all())

    if not tasks:
        await msg.answer("📭 Нет активных задач. Напиши мне новую!")
        return

    lines = ["<b>📋 Активные задачи:</b>\n"]
    for i, t in enumerate(tasks, 1):
        lines.append(_fmt_task(t, i))
    lines.append(f"\nВсего: {len(tasks)}")
    await msg.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("done"))
async def cmd_done(msg: Message) -> None:
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task)
            .where(Task.status == TaskStatus.DONE)
            .where(Task.chat_id == msg.chat.id)
            .order_by(Task.completed_at.desc())
            .limit(20)
        )
        tasks = list(result.scalars().all())

    if not tasks:
        await msg.answer("🤷 Нет завершённых задач пока.")
        return

    lines = ["<b>✅ Завершённые задачи (последние 20):</b>\n"]
    for i, t in enumerate(tasks, 1):
        lines.append(_fmt_task(t, i))
    await msg.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("all"))
async def cmd_all(msg: Message) -> None:
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task)
            .where(Task.chat_id == msg.chat.id)
            .where(Task.status != TaskStatus.ARCHIVED)
            .order_by(Task.status, Task.priority.desc(), Task.created_at)
        )
        tasks = list(result.scalars().all())

    if not tasks:
        await msg.answer("📭 Задач пока нет.")
        return

    lines = ["<b>📑 Все задачи:</b>\n"]
    for i, t in enumerate(tasks, 1):
        lines.append(_fmt_task(t, i))
    await msg.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("projects"))
async def cmd_projects(msg: Message) -> None:
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task)
            .where(Task.chat_id == msg.chat.id)
            .where(Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]))
            .where(Task.project.is_not(None))
            .order_by(Task.project, Task.priority.desc())
        )
        tasks = list(result.scalars().all())

    if not tasks:
        await msg.answer("📭 Активных проектов пока нет.")
        return

    from itertools import groupby
    lines = ["<b>📁 Открытые проекты:</b>\n"]
    for project, group in groupby(tasks, key=lambda x: x.project):
        lines.append(f"<b>[{project}]</b>")
        for t in group:
            lines.append("  " + _fmt_task(t))
        lines.append("")
        
    await msg.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("stats"))
async def cmd_stats(msg: Message) -> None:
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task).where(Task.chat_id == msg.chat.id)
        )
        tasks = list(result.scalars().all())

    if not tasks:
        await msg.answer("📊 Пока нет данных.")
        return

    by_status = {}
    for t in tasks:
        by_status.setdefault(t.status, 0)
        by_status[t.status] += 1

    lines = ["<b>📊 Статистика:</b>\n"]
    for st, emoji in _STATUS_EMOJI.items():
        count = by_status.get(st, 0)
        if count:
            lines.append(f"{emoji} {st.value}: {count}")
    lines.append(f"\nВсего задач: {len(tasks)}")
    await msg.answer("\n".join(lines), parse_mode="HTML")


# ── callback queries (inline buttons) ──────────────────────────────────────


@router.callback_query(F.data.startswith("status:"))
async def cb_status(callback: CallbackQuery) -> None:
    _, task_id_str, new_status_str = callback.data.split(":")  # type: ignore[union-attr]
    task_id = int(task_id_str)
    new_status = TaskStatus(new_status_str)

    session = await get_session()
    async with session:
        task = await session.get(Task, task_id)
        if not task:
            await callback.answer("Задача не найдена", show_alert=True)
            return

        old_status = task.status
        task.status = new_status
        if new_status == TaskStatus.IN_PROGRESS and old_status != TaskStatus.IN_PROGRESS:
            task.started_at = dt.datetime.now(dt.timezone.utc)
        elif new_status == TaskStatus.DONE:
            task.completed_at = dt.datetime.now(dt.timezone.utc)
            if task.started_at:
                diff = task.completed_at - task.started_at
                task.time_spent += int(diff.total_seconds() / 60)
                task.started_at = None
                
        session.add(
            TaskHistory(
                task_id=task.id,
                action="status_change",
                details=f"{old_status.value} → {new_status.value}",
            )
        )
        await session.commit()

    emoji = _STATUS_EMOJI.get(new_status, "")
    await callback.answer(f"{emoji} Статус обновлён!")
    await callback.message.edit_text(  # type: ignore[union-attr]
        f"{emoji} <b>{task.title}</b> — {new_status.value}",
        parse_mode="HTML",
    )


# ── free-form text → AI processing ─────────────────────────────────────────


@router.message(F.text)
async def on_text(msg: Message) -> None:
    """Process any text message through the AI layer."""
    text = msg.text or ""
    if not text.strip():
        return

    await msg.chat.do("typing")  # type: ignore[arg-type]
    parsed = await parse_user_message(text)
    action = parsed.get("action", "unknown")

    if action == "add":
        await _handle_add(msg, parsed)
    elif action == "complete":
        await _handle_complete(msg, parsed)
    elif action == "delete":
        await _handle_delete(msg, parsed)
    elif action == "status_change":
        await _handle_status_change(msg, parsed)
    elif action == "list":
        await cmd_tasks(msg)
    else:
        reply = parsed.get("reply", "🤔 Не понял. Попробуй сформулировать иначе.")
        await msg.answer(reply, parse_mode="HTML")


# ── action handlers ─────────────────────────────────────────────────────────


async def _handle_add(msg: Message, parsed: dict) -> None:
    title = parsed.get("title", msg.text or "Без названия")
    description = parsed.get("description")
    priority_str = parsed.get("priority", "medium")
    tags = parsed.get("tags", [])
    project = parsed.get("project")
    due_date_str = parsed.get("due_date")
    
    due_date = None
    if due_date_str:
        try:
            # Handle standard ISO formats, including trailing Z
            due_date = dt.datetime.fromisoformat(due_date_str.replace("Z", "+00:00"))
        except ValueError:
            pass

    try:
        priority = TaskPriority(priority_str)
    except ValueError:
        priority = TaskPriority.MEDIUM

    task = Task(
        title=title,
        description=description,
        status=TaskStatus.TODO,
        priority=priority,
        tags=tags,
        project=project,
        due_date=due_date,
        source="telegram",
        chat_id=msg.chat.id,
    )

    session = await get_session()
    async with session:
        session.add(task)
        await session.flush()
        session.add(
            TaskHistory(task_id=task.id, action="created", details=f"from Telegram: {msg.text}")
        )
        await session.commit()

    pe = _PRIORITY_EMOJI.get(priority, "")
    details = []
    if project:
        details.append(f"📁 [{project}]")
    if due_date:
        details.append(f"⏰ {due_date.strftime('%d.%m %H:%M')}")
    if tags:
        details.append(" ".join(f"#{t}" for t in tags))
        
    details_str = "\n" + "\n".join(details) if details else ""
    
    await msg.answer(
        f"✅ Задача добавлена!\n\n"
        f"{pe} <b>{title}</b>{details_str}",
        parse_mode="HTML",
        reply_markup=_task_keyboard(task.id),
    )


async def _handle_complete(msg: Message, parsed: dict) -> None:
    target = parsed.get("target", "")
    task = await _find_task(msg.chat.id, target)
    if not task:
        await msg.answer(f"❌ Задача «{target}» не найдена.", parse_mode="HTML")
        return

    session = await get_session()
    async with session:
        task = await session.get(Task, task.id)
        if task:
            task.status = TaskStatus.DONE
            task.completed_at = dt.datetime.now(dt.timezone.utc)
            if task.started_at:
                diff = task.completed_at - task.started_at
                task.time_spent += int(diff.total_seconds() / 60)
                task.started_at = None
                
            session.add(
                TaskHistory(task_id=task.id, action="completed", details=f"via: {msg.text}")
            )
            await session.commit()

    reply = parsed.get("reply", f"✅ Задача «{task.title}» выполнена!")
    await msg.answer(reply, parse_mode="HTML")


async def _handle_delete(msg: Message, parsed: dict) -> None:
    target = parsed.get("target", "")
    task = await _find_task(msg.chat.id, target)
    if not task:
        await msg.answer(f"❌ Задача «{target}» не найдена.", parse_mode="HTML")
        return

    session = await get_session()
    async with session:
        task = await session.get(Task, task.id)
        if task:
            task.status = TaskStatus.ARCHIVED
            session.add(
                TaskHistory(task_id=task.id, action="archived", details=f"via: {msg.text}")
            )
            await session.commit()

    reply = parsed.get("reply", f"🗑 Задача «{task.title}» удалена.")
    await msg.answer(reply, parse_mode="HTML")


async def _handle_status_change(msg: Message, parsed: dict) -> None:
    target = parsed.get("target", "")
    new_status_str = parsed.get("new_status", "in_progress")
    task = await _find_task(msg.chat.id, target)
    if not task:
        await msg.answer(f"❌ Задача «{target}» не найдена.", parse_mode="HTML")
        return

    try:
        new_status = TaskStatus(new_status_str)
    except ValueError:
        new_status = TaskStatus.IN_PROGRESS

    session = await get_session()
    async with session:
        task = await session.get(Task, task.id)
        if task:
            old = task.status
            task.status = new_status
            if new_status == TaskStatus.IN_PROGRESS and old != TaskStatus.IN_PROGRESS:
                task.started_at = dt.datetime.now(dt.timezone.utc)
            elif new_status == TaskStatus.DONE:
                task.completed_at = dt.datetime.now(dt.timezone.utc)
                if task.started_at:
                    diff = task.completed_at - task.started_at
                    task.time_spent += int(diff.total_seconds() / 60)
                    task.started_at = None
                    
            session.add(
                TaskHistory(
                    task_id=task.id,
                    action="status_change",
                    details=f"{old.value} → {new_status.value}",
                )
            )
            await session.commit()

    emoji = _STATUS_EMOJI.get(new_status, "")
    reply = parsed.get("reply", f"{emoji} Задача «{task.title}» → {new_status.value}")
    await msg.answer(reply, parse_mode="HTML")


# ── helpers ─────────────────────────────────────────────────────────────────


async def _find_task(chat_id: int, target: str) -> Task | None:
    """Find the best-matching active task by keyword."""
    session = await get_session()
    async with session:
        result = await session.execute(
            select(Task)
            .where(Task.chat_id == chat_id)
            .where(Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]))
            .order_by(Task.created_at.desc())
        )
        tasks = list(result.scalars().all())

    if not tasks:
        return None

    target_lower = target.lower()
    # Exact title match
    for t in tasks:
        if t.title.lower() == target_lower:
            return t
    # Partial match
    for t in tasks:
        if target_lower in t.title.lower():
            return t
    # Fallback: first task
    return tasks[0] if len(tasks) == 1 else None
