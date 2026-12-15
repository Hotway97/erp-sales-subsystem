---
description: Запустить тесты и линт проекта
---

Выполни проверки:

```bash
ruff check backend/ && ruff format --check backend/
pytest backend
```

При необходимости ограничь область через `$ARGUMENTS` (например `-k sales`). Верни точные команды и результат.
