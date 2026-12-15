# Модель данных (ER-диаграмма)

Источник: `docs/Алексеев_Диаграммы КР (1).drawio` (страница «ER-диаграмма») и `docs/Алексеев_КР_вариант_1_итог.xlsx` (лист «ER диаграмма»).
Изображение выгружено в [`diagrams/er/er-diagram.png`](../../diagrams/er/er-diagram.png).

## Сущности и атрибуты

### Справочники

**customers — Клиент**
- `client_id` PK
- `name`
- `inn`

**products — Продукция**
- `product_id` PK
- `name`
- `unit`

**warehouses — Склад**
- `warehouse_id` PK
- `name`

**accounts — Счёт учёта**
- `account_id` PK
- `code`
- `name`

### Документы продажи

**sales_orders — Заказ продаж**
- `order_id` PK
- `client_id` FK
- `number`, `order_date`, `delivery_method`, `status`, `total_amount`

**order_items — Строка заказа**
- `order_line_id` PK
- `order_id` FK, `product_id` FK
- `quantity`, `sale_price` (NULL)

**contracts — Договор**
- `contract_id` PK
- `order_id` FK
- `number`, `contract_date`, `amount`

**invoices — Счёт на оплату**
- `invoice_id` PK
- `contract_id` FK
- `number`, `amount`, `prepayment_percent`

### Склад и отгрузка

**stock_balances — Остаток продукции**
- `stock_id` PK
- `product_id` FK, `warehouse_id` FK
- `quantity`, `unit_cost`

**reservations — Резерв продукции**
- `reservation_id` PK
- `order_line_id` FK
- `quantity`, `status`

**shipments — Отгрузка заказа**
- `shipment_id` PK
- `order_id` FK UNIQUE
- `shipment_date`, `status`

**shipment_documents — Документ отгрузки**
- `document_id` PK
- `shipment_id` FK
- `document_type`, `document_number`

### Деньги и учёт

**payments — Поступление денег**
- `payment_id` PK
- `order_id` FK, `statement_id` FK
- `amount`, `payment_type`

**bank_statements — Банковская выписка**
- `statement_id` PK
- `number`, `statement_date`

**journal_entries — Бухгалтерская проводка**
- `entry_id` PK
- `order_id` FK, `debit_account_id` FK, `credit_account_id` FK
- `amount`, `entry_date`

## Связи

| Связь | Кардинальность |
|---|---|
| sales_orders → customers | N : 1 |
| sales_orders → contracts | 1 : N |
| sales_orders → order_items | 1 : N |
| sales_orders → shipments | 1 : 0..1 |
| sales_orders → payments | 1 : N |
| sales_orders → journal_entries | 1 : N |
| contracts → invoices | 1 : N |
| order_items → products | N : 1 |
| order_items → reservations | 1 : N |
| products → stock_balances | 1 : N |
| stock_balances → warehouses | N : 1 |
| shipments → shipment_documents | 1 : N |
| payments → bank_statements | N : 1 |
| journal_entries → accounts (дебет) | N : 1 |
| journal_entries → accounts (кредит) | N : 1 |

## Расширение для реализации ERP (дополнительно к ER)

ER-диаграмма покрывает ядро процесса продаж. Для реализации по плану `docs/plan.md` добавляются сущности авторизации и отчётности:

- **users / roles** — пользователи и роли (менеджер, кладовщик, бухгалтер, администратор) и права доступа.
- **opening_balances** — начальные остатки 01.01.2027 по счетам.
- **report_snapshot** — при необходимости сохранённые ОСВ/баланс/ОФР на дату.

Эти сущности не дублируют ER-диаграмму, а дополняют её до полной системы.

## Начальные остатки (01.01.2027)

Ключевые сальдо из `docs/Алексеев_КР_вариант_1_итог.xlsx`:

| Счёт | Наименование | Сальдо, руб. |
|---|---|---:|
| 01 | Основные средства | 78 401 000 |
| 02 | Амортизация основных средств | −23 002 450 |
| 10 | Материалы | 8 865 630 |
| 20 | Основное производство | 3 430 000 |
| 43 | Готовая продукция | 22 000 000 |
| 51 | Расчётные счета | 31 200 000 |
| 60.1 | Авансы выданные | 10 700 |
| 60.2 | Расчёты с поставщиками | −208 145 |
| 62.1 | Авансы полученные | −1 710 000 |
| 62.2 | Расчёты с покупателями | 20 340 000 |
| 68.2 | НДФЛ | −650 000 |
| 69 | Расчёты по соцстрахованию | −1 597 126 |
| 70 | Расчёты с персоналом | −5 000 000 |
| 80 | Уставный капитал | −10 000 000 |
| 84 | Нераспределённая прибыль | −122 079 609 |
