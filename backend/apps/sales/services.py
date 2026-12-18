"""Переходы по заказу. Вызываются в транзакции под блокировкой заказа."""

from datetime import date

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException

from apps.catalog.models import Contract, Invoice

from .models import Reservation, SalesOrder, ShipmentApproval, StockBalance

OPENING_DATE = date(2026, 12, 18)


class Conflict(APIException):
    status_code = 409
    default_detail = "Операция недоступна на текущем этапе"


def require_condition(condition, message=None):
    """Прервать переход без частичного сохранения данных."""
    if not condition:
        raise Conflict(message)


def lock_order(pk, day, *, for_shipment=False):
    """Сериализовать конкурирующие операции и проверить дату основания."""
    rows = SalesOrder.objects.select_for_update(of=("self",))
    if for_shipment:
        rows = rows.filter(approval__isnull=False)
    order = get_object_or_404(rows, pk=pk)
    if for_shipment:
        require_condition(order.stage in ("approved", "packing"))
    require_condition(
        day >= order.last_date, f"Дата операции должна быть не ранее {order.last_date}"
    )
    return order


def set_order_stage(order, stage, day):
    """Сохранить этап и нижнюю границу следующей даты."""
    order.stage = stage
    order.last_date = day
    order.save()


def stock_by_product(order, lock=False):
    """Взять строки в стабильном порядке для предотвращения взаимных блокировок."""
    rows = StockBalance.objects.filter(
        warehouse=order.warehouse, product_id__in=order.items.values("product_id")
    ).order_by("id")
    if lock:
        rows = rows.select_for_update()
    return {row.product_id: row for row in rows}


def shortages(order, rows):
    """Вернуть все недостающие количества до изменения хотя бы одной строки."""
    missing = {}
    for line in order.items.select_related("product"):
        row = rows.get(line.product_id)
        available = row.quantity - row.reserved if row else 0
        if available < line.quantity:
            missing[line.product.code] = line.quantity - available
    return missing


def issue_documents(order, day, user):
    """Зафиксировать состав заказа и выпустить счёт на половину договора."""
    require_condition(order.stage == "draft")
    missing = shortages(order, stock_by_product(order))
    require_condition(not missing, {"Не хватает": missing})
    order.contract = Contract.objects.create(
        number=f"Д-{order.pk}", date=day, amount=order.amount
    )
    Invoice.objects.create(
        contract=order.contract,
        number=f"С-{order.pk}",
        date=day,
        amount=order.amount // 2,
    )
    set_order_stage(order, "issued", day)


def reserve_stock(order, day, user):
    """После блокировки повторно проверить наличие и зарезервировать весь заказ."""
    require_condition(order.stage == "issued")
    rows = stock_by_product(order, lock=True)
    missing = shortages(order, rows)
    require_condition(not missing, {"Не хватает": missing})
    for item in order.items.all():
        Reservation.objects.update_or_create(
            item=item,
            defaults={
                "stock": rows[item.product_id],
                "quantity": item.quantity,
                "status": "active",
                "author": user,
                "date": day,
            },
        )
    set_order_stage(order, "reserved", day)


def get_active_reservations(order):
    """Проверить соответствие резерва каждой строке, товару и складу."""
    rows = list(
        Reservation.objects.filter(item__order=order, status="active").select_related(
            "item", "stock"
        )
    )
    require_condition(
        rows
        and len(rows) == order.items.count()
        and all(
            reservation.quantity == reservation.item.quantity
            and reservation.stock.product_id == reservation.item.product_id
            and reservation.stock.warehouse_id == order.warehouse_id
            for reservation in rows
        ),
        "Требуется полный резерв",
    )
    return rows


def release_stock(order, day, user):
    """Снять резерв до подписи и проведения первого платежа."""
    require_condition(order.stage == "reserved" and not order.contract.signed_on)
    get_active_reservations(order)
    Reservation.objects.filter(item__order=order).update(status="released")
    set_order_stage(order, "issued", day)


def record_signature(order, day, user):
    """Зарегистрировать возврат подписанного бумажного договора."""
    require_condition(
        order.stage in ("reserved", "advanced") and not order.contract.signed_on
    )
    get_active_reservations(order)
    order.contract.signed_on = day
    order.contract.signed_by = user
    order.contract.save()
    set_order_stage(order, order.stage, day)


def approve_shipment(order, day, user):
    """Выдать разрешение складу после подтверждения оплаты бухгалтерией."""
    require_condition(
        order.stage == "advanced" and order.contract.signed_on,
        "Нужны аванс и подписанный договор",
    )
    get_active_reservations(order)
    ShipmentApproval.objects.create(order=order, date=day, author=user)
    set_order_stage(order, "approved", day)
