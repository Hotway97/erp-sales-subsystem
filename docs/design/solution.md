# Решение подсистемы автоматизации процесса продаж продукции

Дисциплина «Проектирование систем управления ресурсами и взаимоотношениями предприятия» (ПСУРиВП). Курсовая работа, вариант 1.

## 1. Назначение

ERP-подсистема автоматизирует процесс продажи готовой продукции (ГП) на условиях самовывоза и покрывает полный цикл: заявка клиента → заказ продаж → резервирование → договор и счёт → предоплата → отгрузка → учёт и проводки → окончательная оплата → отчётность (ОСВ, баланс, ОФР).

## 2. Технологический стек

| Слой | Технология | Версия/примечание |
|---|---|---|
| БД | **PostgreSQL** | 16 (Docker `postgres:16-alpine`); локально доступен `psql 14.20`. **SQLite не используется** |
| Backend | Python + Django | Django 5.1.x, Django REST Framework |
| Драйвер БД | psycopg 3 | `psycopg[binary]` |
| Конфигурация | django-environ | чтение `.env`, обязательные поля БД |
| Миграции | Django migrations | схема и seed-данные (начальные остатки) |
| Frontend | React + Vite | JavaScript (по МУ), Vite dev-server с proxy на API |
| Auth | DRF + token/JWT | роли: менеджер, кладовщик, бухгалтер, администратор |
| Тесты | pytest + pytest-django | + `django.test` для миграций; ruff для линта |
| Запуск | Docker Compose | postgres (+ опционально backend/frontend) |
| Деплой | gunicorn + nginx (опция) | для демонстрации на занятии |

**Ограничение:** в проекте запрещён SQLite. Все настройки и миграции используют только `django.db.backends.postgresql`.

## 3. Архитектура

```text
Browser (React SPA)
      │  REST/JSON (DRF)
      ▼
Django (backend/)
      │  ORM (psycopg3)
      ▼
PostgreSQL
```

Трёхзвенная структура: клиент → приложение (Django REST API) → БД PostgreSQL.

### Django-приложения

| Приложение | Ответственность |
|---|---|
| `accounts` | пользователи, роли, авторизация, права доступа |
| `catalog` | справочники: клиенты/контрагенты, продукция, склады, план счетов, договоры, счета-фактуры |
| `sales` | заказ продаж, строки заказа, счета на оплату, резервы |
| `warehouse` | склад ГП, отгрузки, товаросопроводительные документы, движения остатков |
| `accounting` | проводки, начальные остатки, банковские выписки, отчёты ОСВ/баланс/ОФР |

Направление зависимостей строгое: `sales`/`warehouse` зависят от `catalog`; `accounting` читает документы из `sales`/`warehouse` и формирует проводки; приложения не импортируют друг друга циклически.

## 4. Модель данных (ключевые сущности)

См. также [`docs/analysis/domain-model.md`](../analysis/domain-model.md).

- **users**: `User`, `Role`, `Permission`.
- **catalog**: `Customer`, `Product` (ГП1/ГП2 с себестоимостью), `Warehouse`, `Account` (план счетов), `Contract`, `Invoice`.
- **sales**: `SalesOrder` (клиент, менеджер, статус, сумма, доля предоплаты, условие «самовывоз»), `SalesOrderItem` (продукция, количество, цена, себестоимость, резерв), `Reservation`.
- **warehouse**: `Shipment`, `ShipmentItem`, `ShipmentDocument` (накладные, сертификаты, пропуск), `StockMovement`.
- **accounting**: `BankStatement`, `Payment`, `AccountingEntry` (дебет, кредит, сумма, аналитика по клиенту, документ-основание), `OpeningBalance`, `ReportSnapshot`.

## 5. Бухгалтерский учёт (по варианту 1)

Проводки строго по согласованному варианту (см. [`docs/analysis/accounting.md`](../analysis/accounting.md)):

| № | Операция | Дебет | Кредит | Сумма |
|---|---:|---|---|---:|
| 1 | Аванс клиента | 51 | 62.1 | 1 300 000 |
| 2 | Выручка | 62.2 | 90.1 | 2 600 000 |
| 3 | Себестоимость | 90.2 | 43 | 1 400 000 |
| 4 | НДС | 90.3 | 68.3 | 468 852 |
| 5 | Оставшаяся оплата | 51 | 62.2 | 1 300 000 |
| 6 | Последняя проводка по условию | 62.2 | 62.1 | 2 600 000 |

Отчёты (ОСВ, бухгалтерский баланс, ОФР) вычисляются из `OpeningBalance` + `AccountingEntry`, а не хранятся жёстко, чтобы система демонстрировала реальный расчёт. Проводка № 6 формируется строго по условию задания (с комментарием-пояснением о корректном зачёте аванса, согласованном с преподавателем).

## 6. REST API (основные эндпоинты)

- `/api/auth/` — регистрация/вход, профиль, роли.
- `/api/customers/`, `/api/products/`, `/api/warehouses/`, `/api/accounts/` — справочники.
- `/api/sales-orders/` + `/api/sales-orders/{id}/items/` — заказы и строки.
- `/api/sales-orders/{id}/reserve/`, `/release/` — резервирование/снятие резерва.
- `/api/shipments/` — отгрузки и документы.
- `/api/payments/`, `/api/bank-statements/` — платежи и выписки.
- `/api/accounting/entries/` — проводки.
- `/api/reports/osv/`, `/balance/`, `/p-and-l/` — отчёты на дату.

Права доступа по ролям — согласно [`docs/analysis/users-and-roles.md`](../analysis/users-and-roles.md).

## 7. Развёртывание (локально)

```bash
docker compose up -d postgres      # только PostgreSQL
# создать .env из .env.example, затем
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
python backend/manage.py migrate
python backend/manage.py seed_initial_balances
python backend/manage.py runserver
```

Frontend: `npm install && npm run dev` (Vite proxy `/api` → `http://localhost:8000`).

## 8. Принципы качества

- Одна операция — одна проводка/документ, прослеживаемость «документ → проводка → отчёт».
- Тесты на каждый шаг плана; приёмочный критерий каждого шага проверяется командами (см. [`docs/plan.md`](../plan.md)).
- Линт `ruff`, форматирование `ruff format --check`, миграции без потерь данных.
