---
description: Подготовить PostgreSQL и миграции
---

```bash
docker compose up -d postgres
python backend/manage.py migrate
python backend/manage.py seed_initial_balances
```

БД — только PostgreSQL. Проверь `makemigrations --check --dry-run` на несохранённые миграции. Аргументы: `$ARGUMENTS`.
