"""Формирование ответов API с учётом доступных роли полей."""

from apps.accounts.access import ACCOUNTANT, DIRECTOR, WAREHOUSE_CLERK, display_role
from apps.sales import services as sales


def payment_data(payment):
    """Показать источник и исполнителей платежа."""
    return {
        "id": payment.pk,
        "order": payment.order_id,
        "statement": payment.statement.number,
        "statement_id": payment.statement_id,
        "date": payment.date,
        "kind": payment.kind,
        "amount": payment.amount,
        "author": payment.author.username,
        "author_role": display_role(payment.author),
        "posted": payment.posted_at,
        "posted_by": payment.posted_by.username if payment.posted_by else None,
        "posted_by_role": display_role(payment.posted_by),
    }


def shipment_data(shipment, include_cost):
    """Скрыть стоимость списания от кладовщика."""
    result = {
        "id": shipment.pk,
        "order": shipment.order_id,
        "author": shipment.author.username,
        "author_role": display_role(shipment.author),
        "date": shipment.date,
        "posted": shipment.posted_on,
        "posted_by": shipment.posted_by.username if shipment.posted_by else None,
        "posted_by_role": display_role(shipment.posted_by),
        "documents": list(
            shipment.documents.order_by("id").values("kind", "number", "date")
        ),
    }
    if include_cost and shipment.posted_on:
        result["movements"] = [
            {
                "product": item.reservation.item.product.code,
                "quantity": item.stockmovement.quantity,
                "cost": item.stockmovement.cost,
                "date": item.stockmovement.date,
            }
            for item in shipment.items.select_related(
                "reservation__item__product", "stockmovement"
            )
        ]
    return result


def order_card(order, user_role):
    """Собрать ролевую карточку с документами и этапами."""
    shipment = getattr(order, "shipment", None)
    result = {
        "id": order.pk,
        "date": order.date,
        "last_date": order.last_date,
        "planned_pickup": order.planned_pickup,
        "stage": order.stage,
        "customer": order.customer.name,
        "warehouse": order.warehouse.name,
        "items": [
            {
                "product": item.product_id,
                "code": item.product.code,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
            }
            for item in order.items.select_related("product").order_by("id")
        ],
    }
    if hasattr(order, "approval"):
        result["approval"] = {
            "date": order.approval.date,
            "author": order.approval.author.username,
            "author_role": display_role(order.approval.author),
        }
    can_view_shipment = user_role in (WAREHOUSE_CLERK, DIRECTOR)
    if user_role == ACCOUNTANT and shipment:
        can_view_shipment = bool(shipment.posted_on)
    if shipment and can_view_shipment:
        result["shipment"] = shipment_data(shipment, user_role != WAREHOUSE_CLERK)
    if user_role == WAREHOUSE_CLERK:
        if shipment and shipment.posted_on:
            result.update(stage="shipped", last_date=shipment.posted_on)
        return result
    result.update(
        author=order.author.username,
        author_role=display_role(order.author),
        amount=order.amount,
        customer_id=order.customer_id,
        warehouse_id=order.warehouse_id,
    )
    if order.stage in ("draft", "issued"):
        result["missing"] = sales.shortages(order, sales.stock_by_product(order))
    if order.contract:
        contract = order.contract
        result["contract"] = {
            "number": contract.number,
            "date": contract.date,
            "signed": contract.signed_on,
            "signed_by": contract.signed_by.username if contract.signed_by else None,
            "signed_by_role": display_role(contract.signed_by),
            "invoice": contract.invoice.number,
            "advance": contract.invoice.amount,
        }
    if user_role in (ACCOUNTANT, DIRECTOR):
        result["payments"] = [
            payment_data(payment)
            for payment in order.payments.select_related(
                "statement", "author", "posted_by"
            ).order_by("id")
        ]
        result["paid"] = sum(
            payment["amount"] for payment in result["payments"] if payment["posted"]
        )
    return result
