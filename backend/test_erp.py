"""Приёмочные сценарии на отдельной PostgreSQL, включая независимые подключения."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from apps.accounting.models import OpeningBalance
from apps.accounts.access import ADMIN, BOOK, CLERK, DIRECTOR, MANAGER, ROLES
from apps.catalog.models import Customer, Product, Warehouse
from apps.sales.models import Reservation, StockBalance
from apps.warehouse.models import StockMovement
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connections
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db
DAY = "2027-01-12"
PASSWORD = "local-test-password"


@pytest.fixture(autouse=True)
def seed(settings, monkeypatch):
    """Подготовить контрольный набор без паролей из локального окружения."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    for name in ROLES:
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


def create(qty=2):
    """Оформить заказ с договором до распределения запаса."""
    lines = [
        {"product": Product.objects.get(code=code).pk, "quantity": q}
        for code, q in [("ГП1", 1), ("ГП2", qty)]
    ]
    order = api(
        MANAGER,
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
        api(MANAGER, url + "issue-documents/", {"date": DAY})["contract"]["advance"]
        == 1300000
    )
    return url


def payment(url, kind="advance", day=DAY):
    """Зарегистрировать основание и платёж без проведения."""
    statement = api(BOOK, "bank-statements/", {"number": kind, "date": day}, 201)
    data = {
        "order": int(url.split("/")[1]),
        "statement": statement["id"],
        "kind": kind,
        "date": day,
    }
    api(BOOK, "payments/", dict(**data, amount=1), 400)
    doc = api(BOOK, "payments/", dict(**data, amount=1300000))
    return f"payments/{doc['id']}/post/"


def packing():
    """Пройти согласование и подготовить документы к отгрузке."""
    url = create()
    day = {"date": DAY}
    api(MANAGER, url + "reserve/", day)
    api(BOOK, url + "approve-shipment/", day, 409)
    pay = payment(url)
    api(BOOK, pay, {})
    api(BOOK, pay, {}, 409)
    api(BOOK, url + "approve-shipment/", day, 409)
    api(MANAGER, url + "sign-contract/", day)
    api(BOOK, url + "approve-shipment/", day)
    assert "contract" not in api(CLERK, url)
    doc = api(CLERK, "shipments/", {"order": int(url.split("/")[1]), "date": DAY})
    ship = f"shipments/{doc['id']}/"
    api(CLERK, ship + "post/", day, 409)
    api(CLERK, ship + "documents/", day)
    return url, ship + "post/"


@pytest.mark.parametrize("name", ROLES)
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
        api(name, resource + "/", status=200 if right in ROLES[name] else 403)


def test_auth_roles_denials():
    """Проверить запреты команд и деактивацию пользователя."""
    for name, url in [
        (MANAGER, "payments/"),
        (BOOK, "shipments/"),
        (DIRECTOR, "sales-orders/"),
        (ADMIN, "sales-orders/1/recognize/"),
        (CLERK, "products/"),
    ]:
        api(name, url, {}, 403)
    data = {"username": "new", "password": PASSWORD}
    user = api(ADMIN, "users/", dict(**data, role=MANAGER), 201)
    api(ADMIN, f"users/{user['id']}/", {"is_active": False}, method="patch")
    assert APIClient().post("/api/auth/login/", data).status_code == 401


def test_reference_data():
    """Сверить начальные суммы и ограничения на раскрытие себестоимости."""
    old = list(StockBalance.objects.order_by("pk").values())
    call_command("seed_initial_balances")
    assert old == list(StockBalance.objects.order_by("pk").values())
    assert sum(r["quantity"] * r["cost"] for r in old) == 22000000
    values = list(OpeningBalance.objects.values_list("amount", flat=True))
    assert (
        len(values) == 26
        and sum(values) == 0
        and sum(max(x, 0) for x in values) == 164247330
    )
    for name in (MANAGER, CLERK):
        assert "cost" not in api(name, "stock-balances/")[0]
    api(ADMIN, "products/", {"code": "ГП5", "name": "Проба"}, 201)


def test_sales_order_reservation():
    """Повтор, видимость, дефицит второй строки, снятие резерва."""
    url = create()
    other = create(5)
    assert api(CLERK, "sales-orders/") == []
    api(CLERK, url, status=404)
    api(
        CLERK,
        "shipments/",
        {"order": int(url.split("/")[1]), "date": "2027-01-01"},
        404,
    )
    day = {"date": DAY}
    api(MANAGER, url + "reserve/", day)
    api(MANAGER, url + "reserve/", day, 409)
    api(MANAGER, other + "reserve/", day, 409)
    rows = api(MANAGER, "stock-balances/")
    assert [(r["quantity"], r["available"]) for r in rows[:2]] == [(5, 4), (6, 4)]
    api(MANAGER, url + "release/", day)
    assert not Reservation.objects.filter(status="active").exists()


@pytest.mark.parametrize("race", ["reservation", "advance_payment", "shipment"])
@pytest.mark.django_db(transaction=True)
def test_parallel(race):
    """Из двух несовместимых транзакций завершается только одна."""
    day = {"date": DAY}
    if race == "reservation":
        calls = [(MANAGER, create(5) + "reserve/", day) for _ in range(2)]
    elif race == "advance_payment":
        url = create()
        api(MANAGER, url + "reserve/", day)
        calls = [(BOOK, payment(url), {}), (MANAGER, url + "release/", day)]
    else:
        _, ship = packing()
        calls = [(CLERK, ship, day)] * 2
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


def test_variant_1_reports_shipment_approval_stock_movement_sales_recognition_final_payment_settlement():
    """Сверить шесть оснований, остатки и формы с согласованным расчётом."""
    assert api(DIRECTOR, "reports/balance/")["1600"] == 141244880
    url, ship = packing()
    day = {"date": DAY}
    api(BOOK, url + "recognize/", day, 409)
    api(CLERK, ship, day)
    api(CLERK, ship, day, 409)
    call_command("seed_initial_balances")
    assert [r["quantity"] for r in api(BOOK, "stock-balances/")] == [4, 4, 20, 30]
    assert sum(i.quantity * i.cost for i in StockMovement.objects.all()) == 1400000
    api(BOOK, url + "recognize/", day)
    api(BOOK, url + "recognize/", day, 409)
    api(BOOK, url + "settle/", day, 409)
    assert api(DIRECTOR, "reports/balance/")["1250"] == 32500000
    api(BOOK, payment(url, "final", "2027-01-20"), {})
    api(BOOK, url + "settle/", day, 409)
    api(BOOK, url + "settle/", {"date": "2027-01-20"})
    warehouse_view = api(CLERK, url)
    assert warehouse_view["stage"] == "shipped" and warehouse_view["last_date"] == DAY
    entries = api(BOOK, "accounting/entries/")
    assert [(r["debit"], r["credit"], r["amount"]) for r in entries] == [
        ("51", "62.1", 1300000),
        ("62.2", "90.1", 2600000),
        ("90.2", "43", 1400000),
        ("90.3", "68.3", 468852),
        ("51", "62.2", 1300000),
        ("62.2", "62.1", 2600000),
    ]
    assert all(r["source"] for r in entries)
    rows = api(DIRECTOR, "reports/osv/")
    assert [
        sum(r[k] for r in rows) for k in ("dt", "kt", "closing_dt", "closing_kt")
    ] == [9668852, 9668852, 171216182, 171216182]
    net = {r["code"]: r["closing_dt"] - r["closing_kt"] for r in rows}
    assert [
        net[k] for k in ("51", "43", "62.1", "62.2", "68.3", "90.1", "90.2", "90.3")
    ] == [33800000, 20600000, -5610000, 24240000, -468852, -2600000, 1400000, 468852]
    assert api(DIRECTOR, "reports/balance/") == dict(
        zip(
            ["1150", "1210", "1230", "1250", "1600", "1310", "1370", "1520", "1700"],
            [
                55398550,
                32895630,
                24250700,
                33800000,
                146344880,
                10000000,
                122810757,
                13534123,
                146344880,
            ],
            strict=True,
        )
    )
    assert api(BOOK, "reports/p-and-l/") == dict(
        zip(
            ["2110", "2120", "2100", "2200", "2300", "2400"],
            [2131148, 1400000, 731148, 731148, 731148, 731148],
            strict=True,
        )
    )
    assert not any(
        api(BOOK, "reports/p-and-l/?start=2027-02-01&end=2027-02-28").values()
    )


def test_shipment_approval_requires_all_lines():
    """Без полного резерва запрещены в том числе разрешение и списание."""
    url = create()
    day = {"date": DAY}
    api(MANAGER, url + "reserve/", day)
    api(MANAGER, url + "sign-contract/", day)
    api(MANAGER, url + "release/", day, 409)
    pay = payment(url)
    api(BOOK, pay, {})
    row = Reservation.objects.first()
    row.status = "released"
    row.save()
    api(BOOK, url + "approve-shipment/", day, 409)
    assert api(CLERK, "sales-orders/") == []
    row.status = "active"
    row.save()
    api(BOOK, url + "approve-shipment/", day)
    shipment = api(CLERK, "shipments/", {"order": int(url.split("/")[1]), "date": DAY})
    path = f"shipments/{shipment['id']}/"
    api(CLERK, path + "documents/", day)
    row.status = "released"
    row.save()
    api(CLERK, path + "post/", day, 409)
    assert not StockMovement.objects.exists()


def test_sales_order_draft_lock():
    """Проверить изменение строк, дефицит и запрет правки выпущенного заказа."""
    url = create()
    draft = {
        "customer": Customer.objects.get().pk,
        "warehouse": Warehouse.objects.get().pk,
        "date": DAY,
        "items": [{"product": Product.objects.get(code="ГП1").pk, "quantity": 6}],
    }
    api(MANAGER, url, draft, 409, "put")
    result = api(MANAGER, "sales-orders/", draft, 201)
    assert result["missing"] == {"ГП1": 1}
    path = f"sales-orders/{result['id']}/"
    api(MANAGER, path + "issue-documents/", {"date": DAY}, 409)
    draft["items"][0]["quantity"] = 3
    assert not api(MANAGER, path, draft, method="put")["missing"]


def test_reports_carry_forward():
    """Убедиться, что прибыль переносится в баланс без оборотов в феврале."""
    url, ship = packing()
    api(CLERK, ship, {"date": DAY})
    api(BOOK, url + "recognize/", {"date": DAY})
    period = "?start=2027-02-01&end=2027-02-28"
    assert api(BOOK, "reports/balance/" + period)["1370"] == 122810757
    rows = api(DIRECTOR, "reports/osv/" + period)
    assert all(
        r["dt"] == r["kt"] == 0
        and r["opening_dt"] == r["closing_dt"]
        and r["opening_kt"] == r["closing_kt"]
        for r in rows
    )


def test_auth_roles_token_change():
    """Смена роли отзывает старый ключ доступа немедленно."""
    client = APIClient()
    data = client.post(
        "/api/auth/login/", {"username": MANAGER, "password": PASSWORD}
    ).json()
    client.credentials(HTTP_AUTHORIZATION="Token " + data["token"])
    api(ADMIN, f"users/{data['id']}/", {"role": CLERK}, method="patch")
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
    create()
    orders = api(MANAGER, "sales-orders/")
    call_command("seed_demo_sale")
    assert api(MANAGER, "sales-orders/") == orders
    assert api(BOOK, "accounting/entries/") == []


def test_demo_sale_rollback():
    """Дефицит продукции отменяет создание заказа и связанных документов."""
    from django.core.management.base import CommandError

    StockBalance.objects.filter(product__code="ГП2").update(quantity=1)
    with pytest.raises(CommandError, match="Не хватает"):
        call_command("seed_demo_sale")
    assert not api(MANAGER, "sales-orders/")
    assert not api(BOOK, "bank-statements/")


def test_demo_sale_preserves_statement():
    """Одна введённая выписка исключает автоматическое проведение продажи."""
    statement = api(BOOK, "bank-statements/", {"number": "БВ-01", "date": DAY}, 201)
    call_command("seed_demo_sale")
    assert api(BOOK, "bank-statements/") == [statement]
    assert not api(BOOK, "sales-orders/")
    assert not api(BOOK, "accounting/entries/")
