# Codex настройки проекта (ERP, вариант 1)

Проектные инструкции — в корневом [`AGENTS.md`](../AGENTS.md). Конфигурация — в `config.toml`; агенты — в `agents/*.toml`.

## Включённые возможности

- **Multi-agent** (`[agents] enabled = true`) — делегирование подзадачам (`architect`, `project_mapper`, `backend_dev`, `frontend_dev`, `accounting_domain`, `reviewer`).
- **Hooks** (`[features] hooks = true`) — при необходимости можно добавить guard-хуки (см. пример из `~/PycharmProjects/qa-api-autotest/.codex/hooks/`).
- **Serena** (`serena` MCP) — семантический поиск определений и ссылок по коду. Установлено локально.
- **Context7** (отключено) — документация публичных библиотек по запросу.

## Опциональные плагины/навыки

Устанавливаются при необходимости (не входят в репозиторий и не коммитятся):

- Graphify (граф зависимостей): установлен `graphify`; инициализация `graphify install --project --platform codex`, запросы `graphify query "..."`.
- Agent Skills (методология TDD, debugging, code review): `codex plugin marketplace add addyosmani/agent-skills` + `codex plugin add agent-skills@agent-skills`.
- Ruff/тесты — по `AGENTS.md` (`ruff check backend/`, `pytest backend`).

## Примечания

- `codex` CLI в этой среде не установлен; конфигурация сработает при запуске Codex (CLI/приложение).
- Первый запуск может запросить доверие к каталогу проекта.
- БД — только PostgreSQL: не добавляйте SQLite-настроек.
