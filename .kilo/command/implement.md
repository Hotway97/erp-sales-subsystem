---
description: Реализовать согласованный шаг плана одним писателем
---

Реализуй шаг плана из `docs/plan.md`.

- Backend — агент `backend_dev`; frontend — агент `frontend_dev`; только один писатель на шаг.
- После стабилизации — read-only ревью агентом `reviewer`.
- Прогони проверки из `AGENTS.md`: ruff, makemigrations --check, scoped pytest (backend) или `npm run build` (frontend).
- Не коммить без явного запроса.

Шаг: `$1`; область: `$ARGUMENTS`.
