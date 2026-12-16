"""HTTP-адаптер процесса. Объединяет сервисы без обратных импортов между приложениями."""

from apps.accounting import services as ledger
from apps.accounting.models import BankStatement, Payment
from apps.accounts.access import BOOK, CLERK, DIRECTOR, require, role
from apps.catalog.models import Customer, Product, Warehouse
from apps.sales import services as sales
from apps.sales.models import OrderItem, SalesOrder, StockBalance
from apps.warehouse import services as warehouse
from apps.warehouse.models import Shipment
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.decorators import api_view
from rest_framework.response import Response


class Dated(s.Serializer):
    date = s.DateField()

    def validate_date(self, value):
        """Отсечь операции до ввода остатков."""
        if value < sales.START:
            raise s.ValidationError("Дата ранее ввода остатков")
        return value


class Line(s.Serializer):
    product = s.PrimaryKeyRelatedField(queryset=Product.objects.all())
    quantity = s.IntegerField(min_value=1, max_value=2147483647)


class Draft(Dated):
    customer = s.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    warehouse = s.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    items = Line(many=True, allow_empty=False)

    def validate_items(self, items):
        """Не допустить повтор товара в табличной части."""
        if len({r["product"] for r in items}) != len(items):
            raise s.ValidationError("Повтор продукции")
        return items


class ByOrder(Dated):
    order = s.IntegerField(min_value=1)


class PaymentInput(ByOrder):
    statement = s.PrimaryKeyRelatedField(queryset=BankStatement.objects.all())
    amount = s.IntegerField(min_value=1)
    kind = s.ChoiceField(choices=["advance", "final"])


class StatementInput(Dated):
    number = s.CharField(max_length=48)


def validated(schema, request):
    """Проверить поля перед обращением к бизнес-логике."""
    form = schema(data=request.data)
    form.is_valid(raise_exception=True)
    return form.validated_data


def payment_data(p):
    """Показать источник и исполнителей платежа."""
    return {
        "id": p.pk,
        "order": p.order_id,
        "statement": p.statement.number,
        "statement_id": p.statement_id,
        "date": p.date,
        "kind": p.kind,
        "amount": p.amount,
        "author": p.author.username,
        "posted": p.posted_at,
        "posted_by": p.posted_by.username if p.posted_by else None,
    }


def shipment_data(doc, finance):
    """Скрыть стоимость списания от кладовщика."""
    result = {
        "id": doc.pk,
        "order": doc.order_id,
        "author": doc.author.username,
        "date": doc.date,
        "posted": doc.posted_on,
        "posted_by": doc.posted_by.username if doc.posted_by else None,
        "documents": list(
            doc.documents.order_by("id").values("kind", "number", "date")
        ),
    }
    if finance and doc.posted_on:
        result["movements"] = [
            {
                "product": i.reservation.item.product.code,
                "quantity": i.stockmovement.quantity,
                "cost": i.stockmovement.cost,
                "date": i.stockmovement.date,
            }
            for i in doc.items.all()
        ]
    return result


def card(order, name):
    """Собрать ролевую карточку с документами и этапами."""
    ship = getattr(order, "shipment", None)
    result = {
        "id": order.pk,
        "date": order.date,
        "last_date": order.last_date,
        "stage": order.stage,
        "customer": order.customer.name,
        "warehouse": order.warehouse.name,
        "items": [
            {"product": i.product_id, "code": i.product.code, "quantity": i.quantity}
            for i in order.items.select_related("product").order_by("id")
        ],
    }
    if hasattr(order, "approval"):
        result["approval"] = {
            "date": order.approval.date,
            "author": order.approval.author.username,
        }
    if ship and (name in (CLERK, DIRECTOR) or (name == BOOK and ship.posted_on)):
        result["shipment"] = shipment_data(ship, name != CLERK)
    if name == CLERK:
        if ship and ship.posted_on:
            result.update(stage="shipped", last_date=ship.posted_on)
        return result
    result.update(
        author=order.author.username,
        amount=order.amount,
        customer_id=order.customer_id,
        warehouse_id=order.warehouse_id,
    )
    if order.stage in ("draft", "issued"):
        result["missing"] = sales.shortages(order, sales.stock_rows(order))
    if order.contract:
        c = order.contract
        result["contract"] = {
            "number": c.number,
            "date": c.date,
            "signed": c.signed_on,
            "signed_by": c.signed_by.username if c.signed_by else None,
            "invoice": c.invoice.number,
            "advance": c.invoice.amount,
        }
    if name in (BOOK, DIRECTOR):
        result["payments"] = [payment_data(p) for p in order.payments.order_by("id")]
        result["paid"] = sum(p["amount"] for p in result["payments"] if p["posted"])
    return result


@api_view(["GET"])
def stock(request):
    """Вернуть физический остаток за вычетом активных резервов отдельно по складам."""
    require(request.user, "stock")
    finance = role(request.user) in (BOOK, DIRECTOR)
    rows = []
    for r in StockBalance.objects.select_related("product", "warehouse").order_by("id"):
        reserved = r.reserved
        row = {
            "product": r.product_id,
            "code": r.product.code,
            "warehouse": r.warehouse_id,
            "name": r.warehouse.name,
            "quantity": r.quantity,
            "reserved": reserved,
            "available": r.quantity - reserved,
        }
        if finance:
            row["cost"] = r.cost
        rows.append(row)
    return Response(rows)


@api_view(["GET", "POST", "PATCH", "PUT"])
@transaction.atomic
def orders(request, pk=None):
    """Ограничить склад разрешёнными заказами, редактирование — черновиками."""
    require(request.user, "orders")
    name = role(request.user)
    if request.method == "GET":
        rows = SalesOrder.objects.order_by("-id").select_related(
            "customer",
            "warehouse",
            "contract__invoice",
            "author",
            "approval",
            "shipment",
        )
        if name == CLERK:
            rows = rows.filter(approval__isnull=False)
        if pk:
            return Response(card(get_object_or_404(rows, pk=pk), name))
        return Response([card(o, name) for o in rows])
    require(request.user, "sell")
    if (request.method == "POST") == bool(pk):
        raise s.ValidationError("Проверьте адрес заказа")
    data = validated(Draft, request)
    items = data.pop("items")
    if pk:
        order = get_object_or_404(SalesOrder.objects.select_for_update(), pk=pk)
        sales.check(order.stage == "draft")
        order.items.all().delete()
        for key, value in data.items():
            setattr(order, key, value)
        sales.advance(order, "draft", order.date)
    else:
        order = SalesOrder.objects.create(
            **data, author=request.user, last_date=data["date"]
        )
    OrderItem.objects.bulk_create([OrderItem(order=order, **line) for line in items])
    return Response(card(order, name), status=200 if pk else 201)


COMMANDS = {
    "issue-documents": ("sell", sales.issue),
    "reserve": ("sell", sales.reserve),
    "release": ("sell", sales.release),
    "sign-contract": ("sell", sales.sign),
    "approve-shipment": ("post", ledger.authorize),
    "recognize": ("post", ledger.recognize),
    "settle": ("post", ledger.settle),
}


@api_view(["POST"])
@transaction.atomic
def command(request, pk, action):
    """Выполнить разрешённый переход с блокировкой заказа."""
    right, operation = COMMANDS[action]
    require(request.user, right)
    day = validated(Dated, request)["date"]
    order = sales.locked(pk, day)
    operation(order, day, request.user)
    return Response(card(SalesOrder.objects.get(pk=pk), role(request.user)))


@api_view(["GET", "POST"])
@transaction.atomic
def shipments(request, pk=None, action=None):
    """Подготовить, укомплектовать или провести отгрузку."""
    require(request.user, "shipments")
    if request.method == "GET":
        rows = Shipment.objects.all()
        if role(request.user) == BOOK:
            rows = rows.filter(posted_on__isnull=False)
        if pk:
            rows = rows.filter(pk=pk)
        return Response([shipment_data(d, role(request.user) != CLERK) for d in rows])
    require(request.user, "ship")
    data = validated(Dated if pk else ByOrder, request)
    order_id = get_object_or_404(Shipment, pk=pk).order_id if pk else data["order"]
    day = data["date"]
    order = sales.locked(order_id, day, for_shipment=True)
    operation = {
        None: warehouse.prepare,
        "documents": warehouse.documents,
        "post": warehouse.ship,
    }[action]
    operation(order, day, request.user)
    return Response(shipment_data(Shipment.objects.get(order=order), False))


@api_view(["GET", "POST"])
def statements(request):
    """Зарегистрировать уникальный номер выписки."""
    require(request.user, "payments")
    if request.method == "GET":
        return Response(list(BankStatement.objects.order_by("-id").values()))
    require(request.user, "post")
    data = validated(StatementInput, request)
    doc, created = BankStatement.objects.get_or_create(
        number=data["number"], defaults={"date": data["date"]}
    )
    sales.check(created, "Такая выписка уже есть")
    return Response(dict(id=doc.pk, **data), status=201)


@api_view(["GET", "POST"])
@transaction.atomic
def payments(request, pk=None):
    """Сохранить черновик или провести его по дате операции."""
    require(request.user, "payments")
    if request.method == "GET":
        return Response([payment_data(p) for p in Payment.objects.all()])
    require(request.user, "post")
    if pk:
        order_id = get_object_or_404(Payment, pk=pk).order_id
        order = get_object_or_404(SalesOrder.objects.select_for_update(), pk=order_id)
        payment = Payment.objects.get(pk=pk)
        sales.check(payment.date >= order.last_date, "Обновите дату черновика")
        ledger.post_payment(order, payment, request.user)
    else:
        data = validated(PaymentInput, request)
        day = data.pop("date")
        order = sales.locked(data.pop("order"), day)
        payment = ledger.save_payment(order, day, request.user, **data)
    return Response(payment_data(payment))
