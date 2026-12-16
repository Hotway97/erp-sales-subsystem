# Frontend (React)

Vite передаёт /api/ в Django на порту 8000. Для изолированного прогона адрес переопределяется через ERP_PROXY. Токен хранится в sessionStorage вкладки. При выходе API отзывает его. Навигация использует фрагменты URL, например #orders/1 и #reports/balance.

```text
frontend/
└── src/
    ├── api/          # модули запросов к REST API Django
    ├── components/   # общие компоненты интерфейса
    ├── pages/        # страницы личных кабинетов и модулей по ролям
    └── store/        # состояние приложения (авторизация, справочники, документы)
```

Роли и доступные действия: [`docs/analysis/users-and-roles.md`](../docs/analysis/users-and-roles.md).
