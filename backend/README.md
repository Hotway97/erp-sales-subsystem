# Backend (Django)

Планируемая структура Django-приложения подсистемы продаж.

```text
backend/
├── config/            # settings, urls, wsgi/asgi, celery (при необходимости)
└── apps/
    ├── accounts/      # пользователи, роли, авторизация, права доступа
    ├── catalog/       # клиенты, продукция, склады, план счетов, договоры
    ├── sales/         # заказ продаж, строки заказа, счета, резервы
    ├── warehouse/     # склад ГП, отгрузки, товаросопроводительные документы
    └── accounting/    # проводки, начальные остатки, ОСВ, баланс, ОФР
```

Планируемые сущности и связи описаны в [`docs/analysis/domain-model.md`](../docs/analysis/domain-model.md), проводки — в [`docs/analysis/accounting.md`](../docs/analysis/accounting.md).
