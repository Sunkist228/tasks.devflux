# tasks.devflux — Telegram Task Manager Bot

Автономный Telegram-бот для управления задачами с AI-обработкой (OpenRouter) и ежедневными саммари.

## Стек

- **Python 3.13** + aiogram 3.x
- **SQLAlchemy 2.0** (async, SQLite / PostgreSQL)
- **APScheduler** — ежедневные брифинги
- **httpx** → OpenRouter API (LLM)
- **Docker** + **Jenkins CI/CD** (Kaniko → Harbor)
- **Kubernetes** (Kustomize manifests)

## Возможности

| Функция | Описание |
|---------|----------|
| ➕ Добавить задачу | Напиши любым текстом — AI распознает |
| ✅ Завершить | «сделал X», «готово X» |
| 🗑 Удалить | «удали X», «убери X» |
| ▶️ В работу | «начал X», «в работу X» |
| 📋 Список | `/tasks`, `/done`, `/all` |
| 📊 Статистика | `/stats` |
| ☀️ Саммари | Автоматически по будням в 8:00 |

## Быстрый старт

```bash
# 1. Клонировать
git clone https://github.com/Sunkist228/tasks-devflux.git
cd tasks-devflux

# 2. Настроить
cp .env.example .env
# Заполнить .env: TELEGRAM_BOT_TOKEN, OPENROUTER_API_KEY

# 3. Запустить
docker-compose up --build
```

## Структура

```
├── app/
│   ├── __init__.py
│   ├── config.py       # pydantic-settings конфиг
│   ├── models.py       # SQLAlchemy модели (Task, TaskHistory)
│   ├── database.py     # Async engine & session
│   ├── ai.py           # OpenRouter AI обработка
│   ├── handlers.py     # Telegram handlers (aiogram)
│   ├── scheduler.py    # APScheduler daily summary
│   └── main.py         # Entry point
├── k8s/                # Kubernetes manifests
├── Dockerfile
├── Jenkinsfile         # CI/CD pipeline
├── docker-compose.yml
├── requirements.txt
└── VERSION
```

## CI/CD

**Jenkins Multibranch Pipeline:**
1. `ruff check` — линтинг
2. Kaniko → `harbor.devflux.ru/tasks-devflux/bot-{dev|prod}:{BUILD_NUMBER}`
3. GitOps — обновление манифестов в `k8s-gitops` → ArgoCD подхватывает

## Переменные окружения

| Переменная | По умолчанию | Описание |
|-----------|-------------|----------|
| `TELEGRAM_BOT_TOKEN` | — | Токен бота |
| `OPENROUTER_API_KEY` | — | Ключ OpenRouter |
| `OPENROUTER_MODEL` | `stepfun/step-3.5-flash:free` | Модель |
| `DATABASE_URL` | `sqlite+aiosqlite:///data/tasks.db` | БД |
| `ADMIN_CHAT_ID` | `1320865933` | Chat ID для саммари |
| `SUMMARY_HOUR` | `8` | Час отправки |
| `SUMMARY_DAYS` | `mon,tue,wed,thu,fri` | Дни отправки |
