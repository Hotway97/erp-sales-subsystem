"""Переходы по заказу. Вызываются в транзакции под блокировкой заказа."""

from datetime import date

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException

from apps.catalog.models import Contract, Invoice

from .models import Reservation, SalesOrder, ShipmentApproval, StockBalance

START = date(2027, 1, 1)


class Conflict(APIException):
    status_code = 409
    default_detail = "Операция недоступна на текущем этапе"


def check(condition, message=None):
    """Прервать переход без частичного сохранения данных."""
    if not condition:
        raise Conflict(message)


def locked(pk, day, *, for_shipment=False):
    """Сериализовать конкурирующие операции и проверить дату основания."""
    rows = SalesOrder.objects.select_for_update(of=("self",))
    if for_shipment:
        rows = rows.filter(approval__isnull=False)
    order = get_object_or_404(rows, pk=pk)
    if for_shipment:
        check(order.stage in ("approved", "packing"))
    check(
        day >= order.last_date, f"Дата операции должна быть не ранее {order.last_date}"
    )
    return order


def advance(order, stage, day):
    """Сохранить этап и нижнюю границу следующей даты."""
    order.stage = stage
    order.last_date = day
    order.save()


def stock_rows(order, lock=False):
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


def issue(order, day, user):
    """Зафиксировать состав заказа и выпустить счёт на половину договора."""
    check(order.stage == "draft")
    missing = shortages(order, stock_rows(order))
    check(not missing, {"Не хватает": missing})
    order.contract = Contract.objects.create(
        number=f"Д-{order.pk}", date=day, amount=order.amount
    )
    Invoice.objects.create(
        contract=order.contract,
        number=f"С-{order.pk}",
        date=day,
        amount=order.amount // 2,
    )
    advance(order, "issued", day)


def reserve(order, day, user):
    """После блокировки повторно проверить наличие и зарезервировать весь заказ."""
    check(order.stage == "issued")
    rows = stock_rows(order, True)
    missing = shortages(order, rows)
    check(not missing, {"Не хватает": missing})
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
    advance(order, "reserved", day)


def active(order):
    """Проверить соответствие резерва каждой строке, товару и складу."""
    rows = list(
        Reservation.objects.filter(item__order=order, status="active").select_related(
            "item", "stock"
        )
    )
    check(
        rows
        and len(rows) == order.items.count()
        and all(
            r.quantity == r.item.quantity
            and r.stock.product_id == r.item.product_id
            and r.stock.warehouse_id == order.warehouse_id
            for r in rows
        ),
        "Требуется полный резерв",
    )
    return rows


def release(order, day, user):
    """Снять резерв до подписи и проведения первого платежа."""
    check(order.stage == "reserved" and not order.contract.signed_on)
    active(order)
    Reservation.objects.filter(item__order=order).update(status="released")
    advance(order, "issued", day)


def sign(order, day, user):
    """Зарегистрировать возврат подписанного бумажного договора."""
    check(order.stage in ("reserved", "advanced") and not order.contract.signed_on)
    active(order)
    order.contract.signed_on = day
    order.contract.signed_by = user
    order.contract.save()
    advance(order, order.stage, day)


def approve(order, day, user):
    """Выдать разрешение складу после подтверждения оплаты бухгалтерией."""
    check(
        order.stage == "advanced" and order.contract.signed_on,
        "Нужны аванс и подписанный договор",
    )
    active(order)
    ShipmentApproval.objects.create(order=order, date=day, author=user)
    advance(order, "approved", day)
