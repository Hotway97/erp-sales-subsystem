# Frontend (React)

Планируемая структура клиентской части ERP-системы.

```text
frontend/
└── src/
    ├── api/          # модули запросов к REST API Django
    ├── components/   # общие компоненты интерфейса
    ├── pages/        # страницы личных кабинетов и модулей по ролям
    └── store/        # состояние приложения (авторизация, справочники, документы)
```

Роли и доступные действия: [`docs/analysis/users-and-roles.md`](../docs/analysis/users-and-roles.md).
