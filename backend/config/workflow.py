"""HTTP-адаптер процесса. Объединяет сервисы без обратных импортов между приложениями."""

from apps.accounting import services as accounting
from apps.accounting.models import BankStatement, Payment
from apps.accounting.reports import turnover
from apps.accounts.access import ACCOUNTANT, DIRECTOR, WAREHOUSE_CLERK, require, role
from apps.catalog.models import Account, Product
from apps.sales import services as sales
from apps.sales.models import OrderItem, SalesOrder, StockBalance
from apps.warehouse import services as warehouse
from apps.warehouse.models import ProductionReceipt, Shipment
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .presenters import order_card, payment_data, shipment_data
from .serializers import (
    OperationDate,
    OrderDraft,
    OrderOperationInput,
    PaymentInput,
    ReceiptInput,
    StatementInput,
    validate_request,
    working_date,
)


@api_view(["GET"])
def calendar(request):
    """Единые для всех кабинетов границы учёта и день проведения."""
    return Response(
        {
            "today": timezone.localdate(),
            "working": working_date(),
            "opening": sales.OPENING_DATE,
        }
    )


@api_view(["GET"])
def stock(request):
    """Вернуть физический остаток за вычетом активных резервов отдельно по складам."""
    require(request.user, "stock")
    include_cost = role(request.user) in (ACCOUNTANT, DIRECTOR)
    rows = []
    for stock_balance in StockBalance.objects.select_related(
        "product", "warehouse"
    ).order_by("id"):
        reserved = stock_balance.reserved
        row = {
            "product": stock_balance.product_id,
            "code": stock_balance.product.code,
            "warehouse": stock_balance.warehouse_id,
            "name": stock_balance.warehouse.name,
            "quantity": stock_balance.quantity,
            "reserved": reserved,
            "available": stock_balance.quantity - reserved,
        }
        if include_cost:
            row["cost"] = stock_balance.cost
        rows.append(row)
    return Response(rows)


@api_view(["GET", "POST", "PATCH", "PUT"])
@transaction.atomic
def orders(request, pk=None):
    """Ограничить склад разрешёнными заказами, редактирование — черновиками."""
    require(request.user, "orders")
    user_role = role(request.user)
    if request.method == "GET":
        rows = SalesOrder.objects.order_by("-id").select_related(
            "customer",
            "warehouse",
            "contract__invoice",
            "author",
            "approval",
            "shipment",
        )
        if user_role == WAREHOUSE_CLERK:
            rows = rows.filter(approval__isnull=False)
        if pk is not None:
            return Response(order_card(get_object_or_404(rows, pk=pk), user_role))
        return Response([order_card(order, user_role) for order in rows])
    require(request.user, "sell")
    if request.method == "POST" and pk is not None:
        raise serializers.ValidationError(
            "Для создания заказа используйте список заказов"
        )
    if request.method != "POST" and pk is None:
        raise serializers.ValidationError("Проверьте адрес заказа")
    data = validate_request(OrderDraft, request)
    items = data.pop("items")
    data["amount"] = sum(item["quantity"] * item["unit_price"] for item in items)
    if data["amount"] < 2 or data["amount"] > 9223372036854775807:
        raise serializers.ValidationError("Недопустимая сумма заказа")
    if pk is not None:
        order = get_object_or_404(SalesOrder.objects.select_for_update(), pk=pk)
        sales.require_condition(order.stage == "draft")
    else:
        order = None
    registered = order.date if order else timezone.localdate()
    if data.pop("date", registered) != registered:
        raise serializers.ValidationError(
            "Дата регистрации заказа устанавливается автоматически"
        )
    pickup = data.get("planned_pickup")
    if (
        pickup
        and pickup != getattr(order, "planned_pickup", None)
        and pickup < max(registered, working_date())
    ):
        raise serializers.ValidationError("Выберите самовывоз не раньше рабочего дня")
    if order:
        order.items.all().delete()
        for key, value in data.items():
            setattr(order, key, value)
        sales.set_order_stage(order, "draft", order.date)
    else:
        order = SalesOrder.objects.create(
            **data, author=request.user, date=registered, last_date=registered
        )
    OrderItem.objects.bulk_create([OrderItem(order=order, **line) for line in items])
    return Response(order_card(order, user_role), status=200 if pk is not None else 201)


COMMANDS = {
    "issue-documents": ("sell", sales.issue_documents),
    "reserve": ("sell", sales.reserve_stock),
    "release": ("sell", sales.release_stock),
    "sign-contract": ("sell", sales.record_signature),
    "approve-shipment": ("post", accounting.authorize_shipment),
    "recognize": ("post", accounting.recognize_sale),
    "settle": ("post", accounting.record_settlement),
}


@api_view(["POST"])
@transaction.atomic
def command(request, pk, action):
    """Выполнить разрешённый переход с блокировкой заказа."""
    right, operation = COMMANDS[action]
    require(request.user, right)
    day = validate_request(OperationDate, request)["date"]
    order = sales.lock_order(pk, day)
    operation(order, day, request.user)
    if action == "reserve":
        later = ProductionReceipt.objects.filter(
            warehouse=order.warehouse,
            product_id__in=order.items.values("product_id"),
            date__gt=day,
        ).exists()
        sales.require_condition(not later, "Дата резерва раньше поступления продукции")
    return Response(order_card(SalesOrder.objects.get(pk=pk), role(request.user)))


@api_view(["GET", "POST"])
@transaction.atomic
def shipments(request, pk=None, action=None):
    """Подготовить, укомплектовать или провести отгрузку."""
    require(request.user, "shipments")
    user_role = role(request.user)
    if request.method == "GET":
        rows = Shipment.objects.select_related("author", "posted_by")
        if user_role == ACCOUNTANT:
            rows = rows.filter(posted_on__isnull=False)
        if pk is not None:
            rows = rows.filter(pk=pk)
        return Response(
            [shipment_data(shipment, user_role != WAREHOUSE_CLERK) for shipment in rows]
        )
    require(request.user, "ship")
    data = validate_request(
        OperationDate if pk is not None else OrderOperationInput, request
    )
    order_id = (
        get_object_or_404(Shipment, pk=pk).order_id if pk is not None else data["order"]
    )
    day = data["date"]
    order = sales.lock_order(order_id, day, for_shipment=True)
    operation = {
        None: warehouse.prepare_shipment,
        "documents": warehouse.issue_shipment_documents,
        "post": warehouse.post_shipment,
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
    data = validate_request(StatementInput, request)
    statement, created = BankStatement.objects.get_or_create(
        number=data["number"], defaults={"date": data["date"]}
    )
    sales.require_condition(created, "Такая выписка уже есть")
    return Response(dict(id=statement.pk, **data), status=201)


@api_view(["GET", "POST"])
@transaction.atomic
def payments(request, pk=None):
    """Сохранить черновик или провести его по дате операции."""
    require(request.user, "payments")
    if request.method == "GET":
        payment_list = Payment.objects.select_related(
            "statement", "author", "posted_by"
        ).order_by("id")
        if pk is not None:
            return Response(payment_data(get_object_or_404(payment_list, pk=pk)))
        return Response([payment_data(payment) for payment in payment_list])
    require(request.user, "post")
    if pk is not None:
        order_id = get_object_or_404(Payment, pk=pk).order_id
        order = get_object_or_404(SalesOrder.objects.select_for_update(), pk=order_id)
        payment = Payment.objects.get(pk=pk)
        sales.require_condition(
            max(order.last_date, sales.OPENING_DATE) <= payment.date <= working_date(),
            "Обновите дату черновика платежа",
        )
        accounting.post_payment(order, payment, request.user)
    else:
        data = validate_request(PaymentInput, request)
        day = data.pop("date")
        order = sales.lock_order(data.pop("order"), day)
        payment = accounting.save_payment(order, day, request.user, **data)
    return Response(payment_data(payment))


@api_view(["GET", "POST"])
@transaction.atomic
def receipts(request):
    """Показать и провести поступление продукции из производства."""
    require(request.user, "stock")
    if request.method == "GET":
        rows = ProductionReceipt.objects.select_related(
            "product", "warehouse", "author"
        ).order_by("-id")
        return Response(
            [
                {
                    "id": r.pk,
                    "date": r.date,
                    "product": r.product.code,
                    "warehouse": r.warehouse.name,
                    "quantity": r.quantity,
                    "cost": r.cost
                    if role(request.user) in (ACCOUNTANT, DIRECTOR)
                    else None,
                    "author": r.author.username,
                }
                for r in rows
            ]
        )
    require(request.user, "ship")
    data = validate_request(ReceiptInput, request)

    Account.objects.select_for_update().get(code="20")

    Product.objects.select_for_update().get(pk=data["product"].pk)
    stock = (
        StockBalance.objects.select_for_update()
        .filter(product=data["product"], warehouse=data["warehouse"])
        .first()
    )
    if "cost" not in data:
        sales.require_condition(
            stock is not None, "Для новой позиции укажите себестоимость"
        )
        data["cost"] = stock.cost
    sales.require_condition(
        not ProductionReceipt.objects.filter(date__gt=data["date"]).exists(),
        "Дата раньше уже проведённого поступления",
    )
    rows = turnover(sales.OPENING_DATE, data["date"])
    production = next(row for row in rows if row["code"] == "20")
    available = production["closing_dt"] - production["closing_kt"]
    sales.require_condition(
        data["quantity"] * data["cost"] <= available,
        "Недостаточно затрат на счёте 20 для поступления",
    )
    receipt = warehouse.receive_production(user=request.user, **data)
    return Response({"id": receipt.pk}, status=201)
