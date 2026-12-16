"""Отгрузка целиком по действующему разрешению."""

from apps.sales.services import active, advance, check, stock_rows

from .models import Shipment, ShipmentDocument, ShipmentItem, StockMovement

PACKAGE = [
    "Накладная",
    "Инструкция",
    "Упаковочный лист",
    "Сертификат",
    "Пропуск на вывоз",
]


def prepare(order, day, user):
    """Зафиксировать состав и себестоимость резерва на момент комплектации."""
    check(order.stage == "approved" and hasattr(order, "approval"))
    shipment = Shipment.objects.create(order=order, date=day, author=user)
    for row in active(order):
        ShipmentItem.objects.create(
            shipment=shipment,
            reservation=row,
            quantity=row.quantity,
            cost=row.stock.cost,
        )
    advance(order, "packing", day)
    return shipment


def documents(order, day, user):
    """Выпустить полный комплект с индивидуальными номерами."""
    check(order.stage == "packing" and not order.shipment.documents.exists())
    for i, kind in enumerate(PACKAGE, 1):
        ShipmentDocument.objects.create(
            shipment=order.shipment, kind=kind, date=day, number=f"ОТ-{order.pk}/{i}"
        )
    advance(order, "packing", day)


def check_package(shipment):
    """Сверить виды документов перед списанием и признанием продажи."""
    check(
        set(shipment.documents.values_list("kind", flat=True)) == set(PACKAGE),
        "Неполный комплект документов",
    )


def ship(order, day, user):
    """Закрыть резервы, списать товар и сформировать расходные движения."""
    check(order.stage == "packing" and hasattr(order, "approval"))
    shipment = order.shipment
    check_package(shipment)
    rows = stock_rows(order, True)
    reservations = {r.pk: r for r in active(order)}
    items = list(shipment.items.all())
    check({i.reservation_id for i in items} == set(reservations))
    for item in items:
        reservation = reservations[item.reservation_id]
        stock = rows[reservation.item.product_id]
        check(
            stock.quantity >= stock.reserved and reservation.quantity == item.quantity
        )
        stock.quantity -= item.quantity
        stock.save()
        reservation.status = "consumed"
        reservation.save()
        StockMovement.objects.create(
            item=item, stock=stock, date=day, quantity=item.quantity, cost=item.cost
        )
    shipment.posted_on = day
    shipment.posted_by = user
    shipment.save()
    advance(order, "shipped", day)
