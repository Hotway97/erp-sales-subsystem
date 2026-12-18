"""Приёмочные сценарии на отдельной PostgreSQL, включая независимые подключения."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from apps.accounting.models import OpeningBalance, Payment
from apps.accounts.access import (
    ACCOUNTANT,
    ADMINISTRATOR,
    DIRECTOR,
    ROLE_PERMISSIONS,
    SALES_MANAGER,
    WAREHOUSE_CLERK,
)
from apps.catalog.models import Customer, Product, Warehouse
from apps.sales.models import Reservation, StockBalance
from apps.warehouse.models import StockMovement
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connections
from django.utils import timezone
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db
DAY = "2027-01-12"
PASSWORD = "local-test-password"


@pytest.fixture(autouse=True)
def seed(settings, monkeypatch):
    """Подготовить контрольный набор без паролей из локального окружения."""
    monkeypatch.setattr(timezone, "localdate", lambda: date.fromisoformat(DAY))
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    for name in ROLE_PERMISSIONS:
        monkeypatch.setenv(name.upper() + "_PASSWORD", PASSWORD)
    call_command("seed_demo_users")
    call_command("seed_initial_balances")


def api(name, url, data=None, status=200, method=None):
    """Выполнить один запрос с реальными правами группы."""
    client = APIClient()
    client.force_authenticate(User.objects.get(username=name))
    response = getattr(client, method or ("get" if data is None else "post"))(
        "/api/" + url, data, format="json"
    )
    assert response.status_code == status, (url, response.content)
    return response.json()


def create_order(second_quantity=2):
    """Оформить заказ с договором до распределения запаса."""
    lines = [
        {
            "product": Product.objects.get(code=code).pk,
            "quantity": quantity,
            "unit_price": price,
        }
        for code, quantity, price in [
            ("ГП1", 1, 2600000 - second_quantity * 100000),
            ("ГП2", second_quantity, 100000),
        ]
    ]
    order = api(
        SALES_MANAGER,
        "sales-orders/",
        {
            "customer": Customer.objects.get().pk,
            "warehouse": Warehouse.objects.get().pk,
            "date": DAY,
            "items": lines,
        },
        201,
    )
    url = f"sales-orders/{order['id']}/"
    assert (
        api(SALES_MANAGER, url + "issue-documents/", {"date": DAY})["contract"][
            "advance"
        ]
        == 1300000
    )
    return url


def create_payment_draft(url, kind="advance", day=DAY):
    """Зарегистрировать основание и платёж без проведения."""
    statement = api(ACCOUNTANT, "bank-statements/", {"number": kind, "date": day}, 201)
    data = {
        "order": int(url.split("/")[1]),
        "statement": statement["id"],
        "kind": kind,
        "date": day,
    }
    api(ACCOUNTANT, "payments/", dict(**data, amount=1), 400)
    document = api(ACCOUNTANT, "payments/", dict(**data, amount=1300000))
    return f"payments/{document['id']}/post/"


def prepare_shipment():
    """Пройти согласование и подготовить документы к отгрузке."""
    url = create_order()
    day = {"date": DAY}
    api(SALES_MANAGER, url + "reserve/", day)
    api(ACCOUNTANT, url + "approve-shipment/", day, 409)
    payment_url = create_payment_draft(url)
    api(ACCOUNTANT, payment_url, {})
    api(ACCOUNTANT, payment_url, {}, 409)
    api(ACCOUNTANT, url + "approve-shipment/", day, 409)
    api(SALES_MANAGER, url + "sign-contract/", day)
    api(ACCOUNTANT, url + "approve-shipment/", day)
    assert "contract" not in api(WAREHOUSE_CLERK, url)
    document = api(
        WAREHOUSE_CLERK, "shipments/", {"order": int(url.split("/")[1]), "date": DAY}
    )
    shipment_url = f"shipments/{document['id']}/"
    api(WAREHOUSE_CLERK, shipment_url + "post/", day, 409)
    api(WAREHOUSE_CLERK, shipment_url + "documents/", day)
    return url, shipment_url + "post/"


@pytest.mark.parametrize("name", ROLE_PERMISSIONS)
def test_auth_roles(name):
    """Проверить авторизацию, повторное создание ролей и отзыв токена."""
    call_command("seed_demo_users")
    client = APIClient()
    assert client.get("/api/auth/me/").status_code == 401
    result = client.post(
        "/api/auth/login/", {"username": name, "password": PASSWORD}
    ).json()
    assert result["role"] == name
    client.credentials(HTTP_AUTHORIZATION="Token " + result["token"])
    assert client.get("/api/auth/me/").status_code == 200
    assert client.post("/api/auth/logout/").status_code == 204
    assert client.get("/api/auth/me/").status_code == 401
    for resource, right in [
        ("stock-balances", "stock"),
        ("reports/osv", "reports"),
        ("users", "users"),
        ("accounts", "accounts"),
        ("customers", "customers"),
        ("sales-orders", "orders"),
        ("payments", "payments"),
    ]:
        api(
            name, resource + "/", status=200 if right in ROLE_PERMISSIONS[name] else 403
        )


def test_auth_roles_denials():
    """Проверить запреты команд и деактивацию пользователя."""
    for name, url in [
        (SALES_MANAGER, "payments/"),
        (ACCOUNTANT, "shipments/"),
        (DIRECTOR, "sales-orders/"),
        (ADMINISTRATOR, "sales-orders/1/recognize/"),
        (WAREHOUSE_CLERK, "products/"),
    ]:
        api(name, url, {}, 403)
    data = {"username": "new", "password": PASSWORD}
    user = api(ADMINISTRATOR, "users/", dict(**data, role=SALES_MANAGER), 201)
    api(ADMINISTRATOR, f"users/{user['id']}/", {"is_active": False}, method="patch")
    assert APIClient().post("/api/auth/login/", data).status_code == 401


def test_reference_data():
    """Сверить начальные суммы и ограничения на раскрытие себестоимости."""
    initial_stock = list(StockBalance.objects.order_by("pk").values())
    call_command("seed_initial_balances")
    assert initial_stock == list(StockBalance.objects.order_by("pk").values())
    assert sum(row["quantity"] * row["cost"] for row in initial_stock) == 22000000
    values = list(OpeningBalance.objects.values_list("amount", flat=True))
    assert (
        len(values) == 26
        and sum(values) == 0
        and sum(max(amount, 0) for amount in values) == 164247330
    )
    for name in (SALES_MANAGER, WAREHOUSE_CLERK):
        assert "cost" not in api(name, "stock-balances/")[0]
    api(ADMINISTRATOR, "products/", {"code": "ГП5", "name": "Проба"}, 201)


def test_sales_order_reservation():
    """Повтор, видимость, дефицит второй строки, снятие резерва."""
    url = create_order()
    other = create_order(5)
    assert api(WAREHOUSE_CLERK, "sales-orders/") == []
    api(WAREHOUSE_CLERK, url, status=404)
    api(
        WAREHOUSE_CLERK,
        "shipments/",
        {"order": int(url.split("/")[1]), "date": DAY},
        404,
    )
    day = {"date": DAY}
    api(SALES_MANAGER, url + "reserve/", day)
    api(SALES_MANAGER, url + "reserve/", day, 409)
    api(SALES_MANAGER, other + "reserve/", day, 409)
    rows = api(SALES_MANAGER, "stock-balances/")
    assert [(row["quantity"], row["available"]) for row in rows[:2]] == [(5, 4), (6, 4)]
    api(SALES_MANAGER, url + "release/", day)
    assert not Reservation.objects.filter(status="active").exists()


@pytest.mark.parametrize("race", ["reservation", "advance_payment", "shipment"])
@pytest.mark.django_db(transaction=True)
def test_parallel(race):
    """Из двух несовместимых транзакций завершается только одна."""
    day = {"date": DAY}
    if race == "reservation":
        calls = [(SALES_MANAGER, create_order(5) + "reserve/", day) for _ in range(2)]
    elif race == "advance_payment":
        url = create_order()
        api(SALES_MANAGER, url + "reserve/", day)
        calls = [
            (ACCOUNTANT, create_payment_draft(url), {}),
            (SALES_MANAGER, url + "release/", day),
        ]
    else:
        _, shipment_url = prepare_shipment()
        calls = [(WAREHOUSE_CLERK, shipment_url, day)] * 2
    gate = Barrier(2)

    def run(args):
        """Синхронизировать старт двух HTTP-запросов в разных соединениях."""
        name, path, data = args
        try:
            client = APIClient()
            client.force_authenticate(User.objects.get(username=name))
            gate.wait(timeout=10)
            return client.post("/api/" + path, data, format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run, calls)) == [200, 409]
    if race == "shipment":
        assert StockMovement.objects.count() == 2


def test_stock_movement_after_shipment():
    """Повторная отгрузка и повторная загрузка остатков не меняют списание."""
    assert api(DIRECTOR, "reports/balance/")["1600"] == 141244880
    url, shipment_url = prepare_shipment()
    day = {"date": DAY}
    api(ACCOUNTANT, url + "recognize/", day, 409)
    api(WAREHOUSE_CLERK, shipment_url, day)
    api(WAREHOUSE_CLERK, shipment_url, day, 409)
    call_command("seed_initial_balances")
    assert [row["quantity"] for row in api(ACCOUNTANT, "stock-balances/")] == [
        4,
        4,
        20,
        30,
    ]
    assert (
        sum(
            movement.quantity * movement.cost
            for movement in StockMovement.objects.all()
        )
        == 1400000
    )


def test_sales_recognition_final_payment_and_settlement(monkeypatch):
    """Проверить даты, порядок учёта продажи и шесть проводок заказа."""
    url, shipment_url = prepare_shipment()
    day = {"date": DAY}
    api(WAREHOUSE_CLERK, shipment_url, day)
    api(ACCOUNTANT, url + "recognize/", day)
    api(ACCOUNTANT, url + "recognize/", day, 409)
    api(ACCOUNTANT, url + "settle/", day, 409)
    assert api(DIRECTOR, "reports/balance/")["1250"] == 32500000
    monkeypatch.setattr(timezone, "localdate", lambda: date(2027, 1, 20))
    api(ACCOUNTANT, create_payment_draft(url, "final", "2027-01-20"), {})
    api(ACCOUNTANT, url + "settle/", day, 400)
    api(ACCOUNTANT, url + "settle/", {"date": "2027-01-20"})
    warehouse_view = api(WAREHOUSE_CLERK, url)
    assert warehouse_view["stage"] == "shipped" and warehouse_view["last_date"] == DAY
    entries = api(ACCOUNTANT, "accounting/entries/")
    assert [(row["debit"], row["credit"], row["amount"]) for row in entries] == [
        ("51", "62.1", 1300000),
        ("62.2", "90.1", 2600000),
        ("90.2", "43", 1400000),
        ("90.3", "68.3", 468852),
        ("51", "62.2", 1300000),
        ("62.2", "62.1", 2600000),
    ]
    assert all(row["source"] for row in entries)
    statement_entries = api(DIRECTOR, "accounting/entries/?account=51")
    assert [entry["step"] for entry in statement_entries] == [1, 5]
    assert api(DIRECTOR, "accounting/entries/?order=0") == []


def test_variant_1_reports():
    """Сверить строки трёх отчётов с январским расчётом учебного варианта."""
    call_command("seed_demo_sale")
    rows = api(DIRECTOR, "reports/osv/")
    for column in ("dt", "kt"):
        assert sum(row[column] for row in rows) == 9_668_852
    for column in ("closing_dt", "closing_kt"):
        assert sum(row[column] for row in rows) == 171_216_182

    closing = {row["code"]: row["closing_dt"] - row["closing_kt"] for row in rows}
    expected_balances = {
        "51": 33_800_000,
        "43": 20_600_000,
        "62.1": -5_610_000,
        "62.2": 24_240_000,
        "68.3": -468_852,
        "90.1": -2_600_000,
        "90.2": 1_400_000,
        "90.3": 468_852,
    }
    for code, amount in expected_balances.items():
        assert closing[code] == amount, code
    assert api(DIRECTOR, "reports/balance/") == {
        "1150": 55_398_550,
        "1210": 32_895_630,
        "1230": 24_250_700,
        "1250": 33_800_000,
        "1600": 146_344_880,
        "1310": 10_000_000,
        "1370": 122_810_757,
        "1520": 13_534_123,
        "1700": 146_344_880,
    }
    assert api(ACCOUNTANT, "reports/p-and-l/") == {
        "2110": 2_131_148,
        "2120": 1_400_000,
        "2100": 731_148,
        "2200": 731_148,
        "2300": 731_148,
        "2400": 731_148,
    }
    february = api(ACCOUNTANT, "reports/p-and-l/?start=2027-02-01&end=2027-02-28")
    assert all(value == 0 for value in february.values())


def test_shipment_approval_requires_all_lines():
    """Без полного резерва запрещены в том числе разрешение и списание."""
    url = create_order()
    day = {"date": DAY}
    api(SALES_MANAGER, url + "reserve/", day)
    api(SALES_MANAGER, url + "sign-contract/", day)
    api(SALES_MANAGER, url + "release/", day, 409)
    payment_url = create_payment_draft(url)
    api(ACCOUNTANT, payment_url, {})
    row = Reservation.objects.first()
    row.status = "released"
    row.save()
    api(ACCOUNTANT, url + "approve-shipment/", day, 409)
    assert api(WAREHOUSE_CLERK, "sales-orders/") == []
    row.status = "active"
    row.save()
    api(ACCOUNTANT, url + "approve-shipment/", day)
    shipment = api(
        WAREHOUSE_CLERK, "shipments/", {"order": int(url.split("/")[1]), "date": DAY}
    )
    path = f"shipments/{shipment['id']}/"
    api(WAREHOUSE_CLERK, path + "documents/", day)
    row.status = "released"
    row.save()
    api(WAREHOUSE_CLERK, path + "post/", day, 409)
    assert not StockMovement.objects.exists()


def test_sales_order_draft_lock():
    """Проверить изменение строк, дефицит и запрет правки выпущенного заказа."""
    url = create_order()
    draft = {
        "customer": Customer.objects.get().pk,
        "warehouse": Warehouse.objects.get().pk,
        "date": DAY,
        "items": [
            {
                "product": Product.objects.get(code="ГП1").pk,
                "quantity": 6,
                "unit_price": 100000,
            }
        ],
    }
    api(SALES_MANAGER, url, draft, 409, "put")
    result = api(SALES_MANAGER, "sales-orders/", draft, 201)
    assert result["missing"] == {"ГП1": 1}
    path = f"sales-orders/{result['id']}/"
    api(SALES_MANAGER, path + "issue-documents/", {"date": DAY}, 409)
    draft["items"][0]["quantity"] = 3
    assert not api(SALES_MANAGER, path, draft, method="put")["missing"]


def test_reports_carry_forward():
    """Убедиться, что прибыль переносится в баланс без оборотов в феврале."""
    url, shipment_url = prepare_shipment()
    api(WAREHOUSE_CLERK, shipment_url, {"date": DAY})
    api(ACCOUNTANT, url + "recognize/", {"date": DAY})
    period = "?start=2027-02-01&end=2027-02-28"
    assert api(ACCOUNTANT, "reports/balance/" + period)["1370"] == 122810757
    rows = api(DIRECTOR, "reports/osv/" + period)
    assert all(
        row["dt"] == row["kt"] == 0
        and row["opening_dt"] == row["closing_dt"]
        and row["opening_kt"] == row["closing_kt"]
        for row in rows
    )


def test_auth_roles_token_change():
    """Смена роли отзывает старый ключ доступа немедленно."""
    client = APIClient()
    data = client.post(
        "/api/auth/login/", {"username": SALES_MANAGER, "password": PASSWORD}
    ).json()
    client.credentials(HTTP_AUTHORIZATION="Token " + data["token"])
    api(
        ADMINISTRATOR, f"users/{data['id']}/", {"role": WAREHOUSE_CLERK}, method="patch"
    )
    assert client.get("/api/auth/me/").status_code == 401


def test_demo_sale_repeat():
    """Два запуска оставляют один заказ, две оплаты и шесть проводок."""
    call_command("seed_demo_sale")
    call_command("seed_demo_sale")
    (order,) = api(DIRECTOR, "sales-orders/")
    assert order["stage"] == "settled"
    assert order["paid"] == 2_600_000
    assert len(order["payments"]) == 2
    assert len(api(DIRECTOR, "accounting/entries/")) == 6
    assert StockMovement.objects.count() == 2
    assert api(DIRECTOR, "reports/balance/")["1600"] == 146_344_880
    assert api(DIRECTOR, "reports/p-and-l/")["2400"] == 731_148


def test_demo_sale_preserves_existing_work():
    """Загрузка не продолжает начатую пользователем сделку."""
    create_order()
    orders = api(SALES_MANAGER, "sales-orders/")
    call_command("seed_demo_sale")
    assert api(SALES_MANAGER, "sales-orders/") == orders
    assert api(ACCOUNTANT, "accounting/entries/") == []


def test_demo_sale_rollback():
    """Дефицит продукции отменяет создание заказа и связанных документов."""
    from django.core.management.base import CommandError

    StockBalance.objects.filter(product__code="ГП2").update(quantity=1)
    with pytest.raises(CommandError, match="Не хватает"):
        call_command("seed_demo_sale")
    assert not api(SALES_MANAGER, "sales-orders/")
    assert not api(ACCOUNTANT, "bank-statements/")


def test_demo_sale_preserves_statement():
    """Одна введённая выписка исключает автоматическое проведение продажи."""
    statement = api(
        ACCOUNTANT, "bank-statements/", {"number": "БВ-01", "date": DAY}, 201
    )
    call_command("seed_demo_sale")
    assert api(ACCOUNTANT, "bank-statements/") == [statement]
    assert not api(ACCOUNTANT, "sales-orders/")
    assert not api(ACCOUNTANT, "accounting/entries/")


def test_missing_record_is_not_a_collection():
    """Номер 0 в адресе карточки не должен возвращать весь список."""
    api(SALES_MANAGER, "customers/0/", status=404)
    api(SALES_MANAGER, "sales-orders/0/", status=404)
    api(ADMINISTRATOR, "users/0/", status=404)
    api(ACCOUNTANT, "payments/0/post/", {}, status=404)


def test_login_requires_an_object():
    """Неверная структура запроса должна дать ошибку валидации."""
    response = APIClient().post("/api/auth/login/", ["invalid"], format="json")
    assert response.status_code == 400


def test_production_receipt_and_accounting():
    """Приход меняет склад и ОСВ только при допустимых остатках и правах."""
    product = Product.objects.get(code="ГП1")
    warehouse = Warehouse.objects.get()
    payload = {
        "product": product.pk,
        "warehouse": warehouse.pk,
        "quantity": 2,
        "date": DAY,
    }
    api(SALES_MANAGER, "production-receipts/", payload, 403)
    api(WAREHOUSE_CLERK, "production-receipts/", payload, 201)
    stock = StockBalance.objects.get(product=product, warehouse=warehouse)
    assert stock.quantity == 7
    rows = {row["code"]: row for row in api(ACCOUNTANT, "reports/osv/")}
    assert rows["43"]["dt"] == rows["20"]["kt"] == 1000000
    entries = api(ACCOUNTANT, "accounting/entries/?account=43")
    assert any(row["order"] is None and row["amount"] == 1000000 for row in entries)
    api(WAREHOUSE_CLERK, "production-receipts/", {**payload, "quantity": 100}, 409)
    stock.refresh_from_db()
    assert stock.quantity == 7


def test_order_prices_are_required_and_determine_amount():
    """Сумма заказа зависит от цен и количества, пустая цена не принимается."""
    product = Product.objects.get(code="ГП1")
    payload = {
        "customer": Customer.objects.get().pk,
        "warehouse": Warehouse.objects.get().pk,
        "date": DAY,
        "items": [{"product": product.pk, "quantity": 2}],
    }
    api(SALES_MANAGER, "sales-orders/", payload, 400)
    payload["items"][0]["unit_price"] = 610001
    order = api(SALES_MANAGER, "sales-orders/", payload, 201)
    assert order["amount"] == 1220002
    assert order["items"][0]["unit_price"] == 610001


def test_registration_before_opening_and_pickup_plan(monkeypatch):
    """Заявка до начала учёта не меняет сальдо и не проводит будущую отгрузку."""
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 17))
    assert api(SALES_MANAGER, "calendar/") == {
        "today": "2026-12-17",
        "opening": "2026-12-18",
        "working": "2026-12-18",
    }
    product = Product.objects.get(code="ГП1")
    payload = {
        "customer": Customer.objects.get().pk,
        "warehouse": Warehouse.objects.get().pk,
        "items": [{"product": product.pk, "quantity": 1, "unit_price": 500000}],
        "planned_pickup": "2027-02-10",
    }
    for day in ("2026-12-16", "2027-02-10"):
        api(SALES_MANAGER, "sales-orders/", dict(payload, date=day), 400)
    api(SALES_MANAGER, "sales-orders/", dict(payload, planned_pickup="2026-12-16"), 400)
    order = api(SALES_MANAGER, "sales-orders/", payload, 201)
    assert order["date"] == order["last_date"] == "2026-12-17"
    assert order["planned_pickup"] == "2027-02-10"
    url = f"sales-orders/{order['id']}/"
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 18))
    assert api(SALES_MANAGER, url, payload, method="put")["date"] == "2026-12-17"
    for day in ("2026-12-17", "2027-02-10"):
        api(SALES_MANAGER, url + "issue-documents/", {"date": day}, 400)
    assert (
        api(SALES_MANAGER, url + "issue-documents/", {})["contract"]["date"]
        == "2026-12-18"
    )
    assert not api(ACCOUNTANT, "accounting/entries/")
    assert not StockMovement.objects.exists()
    assert set(OpeningBalance.objects.values_list("date", flat=True)) == {
        date(2026, 12, 18)
    }
    api(ACCOUNTANT, "reports/osv/?start=2026-12-17&end=2026-12-31", status=400)
    assert api(ACCOUNTANT, "reports/balance/?end=2027-01-31")["1600"] == 141244880


def test_bank_date_and_working_day(monkeypatch):
    """Учесть выписку её датой, сохранив хронологию и рабочий день склада."""
    url = create_order()
    api(SALES_MANAGER, url + "reserve/", {})
    monkeypatch.setattr(timezone, "localdate", lambda: date(2027, 1, 15))
    api(ACCOUNTANT, "bank-statements/", {"number": "БВ", "date": "2026-12-17"}, 400)
    api(ACCOUNTANT, "bank-statements/", {"number": "БВ", "date": "2027-01-16"}, 201)
    payment = create_payment_draft(url, day="2027-01-13")
    api(ACCOUNTANT, payment, {})
    assert api(DIRECTOR, "accounting/entries/")[0]["date"] == "2027-01-13"
    assert (
        api(SALES_MANAGER, url + "sign-contract/", {})["contract"]["signed"]
        == "2027-01-15"
    )
    receipt = {
        "product": Product.objects.get(code="ГП1").pk,
        "warehouse": Warehouse.objects.get().pk,
        "quantity": 1,
    }
    for day in ("2027-01-14", "2027-01-16"):
        api(WAREHOUSE_CLERK, "production-receipts/", dict(receipt, date=day), 400)
    assert StockBalance.objects.get(product__code="ГП1").quantity == 5


def test_future_payment_date_advances_working_day():
    """Выписка и платёж могут быть датированы позже текущего рабочего дня."""
    url = create_order()
    api(SALES_MANAGER, url + "reserve/", {})
    payment = create_payment_draft(url, day="2027-01-20")
    api(ACCOUNTANT, payment, {})
    assert api(DIRECTOR, "accounting/entries/")[0]["date"] == "2027-01-20"
    assert api(ACCOUNTANT, "calendar/")["working"] == "2027-01-20"


def test_old_payment_draft_requires_matching_statement_date(monkeypatch):
    """Проверить даты при проведении черновика, сохранённого до обновления."""
    url = create_order()
    api(SALES_MANAGER, url + "reserve/", {})
    payment = create_payment_draft(url)
    monkeypatch.setattr(timezone, "localdate", lambda: date(2027, 1, 13))
    Payment.objects.update(date="2027-01-13")
    api(ACCOUNTANT, payment, {}, 400)
    assert not api(ACCOUNTANT, "accounting/entries/")
    assert api(ACCOUNTANT, url)["stage"] == "reserved"
