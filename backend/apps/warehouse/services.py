"""Отгрузка целиком по действующему разрешению."""

from apps.sales.services import (
    get_active_reservations,
    require_condition,
    set_order_stage,
    stock_by_product,
)

from .models import Shipment, ShipmentDocument, ShipmentItem, StockMovement

REQUIRED_DOCUMENTS = [
    "Накладная",
    "Инструкция",
    "Упаковочный лист",
    "Сертификат",
    "Пропуск на вывоз",
]


def prepare_shipment(order, day, user):
    """Зафиксировать состав и себестоимость резерва на момент комплектации."""
    require_condition(order.stage == "approved" and hasattr(order, "approval"))
    shipment = Shipment.objects.create(order=order, date=day, author=user)
    for reservation in get_active_reservations(order):
        ShipmentItem.objects.create(
            shipment=shipment,
            reservation=reservation,
            quantity=reservation.quantity,
            cost=reservation.stock.cost,
        )
    set_order_stage(order, "packing", day)
    return shipment


def issue_shipment_documents(order, day, user):
    """Выпустить полный комплект с индивидуальными номерами."""
    require_condition(
        order.stage == "packing" and not order.shipment.documents.exists()
    )
    for position, kind in enumerate(REQUIRED_DOCUMENTS, 1):
        ShipmentDocument.objects.create(
            shipment=order.shipment,
            kind=kind,
            date=day,
            number=f"ОТ-{order.pk}/{position}",
        )
    set_order_stage(order, "packing", day)


def check_shipment_documents(shipment):
    """Сверить виды документов перед списанием и признанием продажи."""
    require_condition(
        set(shipment.documents.values_list("kind", flat=True))
        == set(REQUIRED_DOCUMENTS),
        "Неполный комплект документов",
    )


def post_shipment(order, day, user):
    """Закрыть резервы, списать товар и сформировать расходные движения."""
    require_condition(order.stage == "packing" and hasattr(order, "approval"))
    shipment = order.shipment
    check_shipment_documents(shipment)
    rows = stock_by_product(order, lock=True)
    reservations = {
        reservation.pk: reservation for reservation in get_active_reservations(order)
    }
    items = list(shipment.items.all())
    require_condition({item.reservation_id for item in items} == set(reservations))
    for item in items:
        reservation = reservations[item.reservation_id]
        stock = rows[reservation.item.product_id]
        require_condition(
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
    set_order_stage(order, "shipped", day)


def receive_production(product, warehouse, date, quantity, cost, user):
    """Провести поступление по неизменной себестоимости существующего остатка."""
    from apps.catalog.models import Product
    from apps.sales.models import StockBalance

    from .models import ProductionReceipt

    Product.objects.select_for_update().get(pk=product.pk)
    stock = (
        StockBalance.objects.select_for_update()
        .filter(product=product, warehouse=warehouse)
        .first()
    )
    if stock:
        require_condition(
            stock.cost == cost,
            "Себестоимость должна совпадать с учётной стоимостью товара на складе",
        )
        require_condition(
            stock.quantity + quantity <= 2147483647, "Превышено допустимое количество"
        )
    latest_movement = (
        StockMovement.objects.filter(stock__product=product, stock__warehouse=warehouse)
        .order_by("-date")
        .first()
    )
    latest_receipt = (
        ProductionReceipt.objects.filter(product=product, warehouse=warehouse)
        .order_by("-date")
        .first()
    )
    for previous in (latest_movement, latest_receipt):
        require_condition(
            not previous or date >= previous.date,
            "Дата поступления раньше складского движения",
        )
    if stock:
        stock.quantity += quantity
        stock.save(update_fields=["quantity"])
    else:
        StockBalance.objects.create(
            product=product, warehouse=warehouse, quantity=quantity, cost=cost
        )
    return ProductionReceipt.objects.create(
        product=product,
        warehouse=warehouse,
        date=date,
        quantity=quantity,
        cost=cost,
        author=user,
    )
