"""HTTP-адаптер процесса. Объединяет сервисы без обратных импортов между приложениями."""

from apps.accounting import services as accounting
from apps.accounting.models import BankStatement, Payment
from apps.accounts.access import ACCOUNTANT, DIRECTOR, WAREHOUSE_CLERK, require, role
from apps.sales import services as sales
from apps.sales.models import OrderItem, SalesOrder, StockBalance
from apps.warehouse import services as warehouse
from apps.warehouse.models import Shipment
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .presenters import order_card, payment_data, shipment_data
from .serializers import (
    OperationDate,
    OrderDraft,
    OrderOperationInput,
    PaymentInput,
    StatementInput,
    validate_request,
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
    if pk is not None:
        order = get_object_or_404(SalesOrder.objects.select_for_update(), pk=pk)
        sales.require_condition(order.stage == "draft")
        order.items.all().delete()
        for key, value in data.items():
            setattr(order, key, value)
        sales.set_order_stage(order, "draft", order.date)
    else:
        order = SalesOrder.objects.create(
            **data, author=request.user, last_date=data["date"]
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
            payment.date >= order.last_date, "Обновите дату черновика"
        )
        accounting.post_payment(order, payment, request.user)
    else:
        data = validate_request(PaymentInput, request)
        day = data.pop("date")
        order = sales.lock_order(data.pop("order"), day)
        payment = accounting.save_payment(order, day, request.user, **data)
    return Response(payment_data(payment))
