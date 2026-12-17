"""Проведение оснований варианта 1 под общей блокировкой заказа."""

from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.sales.services import (
    approve_shipment,
    get_active_reservations,
    require_condition,
    set_order_stage,
)
from apps.warehouse.services import check_shipment_documents

from .models import AccountingEntry, Payment, SalesRecognition, Settlement

VARIANT_VAT = 468_852
POSTING_ACCOUNTS = {
    1: ("51", "62.1"),
    2: ("62.2", "90.1"),
    3: ("90.2", "43"),
    4: ("90.3", "68.3"),
    5: ("51", "62.2"),
    6: ("62.2", "62.1"),
}


def create_entry(order, day, step, amount, **source):
    """Записать одну пару счетов со ссылкой на документ."""
    debit, credit = POSTING_ACCOUNTS[step]
    AccountingEntry.objects.create(
        order=order,
        date=day,
        step=step,
        amount=amount,
        debit_id=debit,
        credit_id=credit,
        **source,
    )


def validate_payment(order, kind, amount, day, statement):
    """Сопоставить этап и сумму со счётом либо остатком по договору."""
    if kind == "advance":
        require_condition(order.stage == "reserved")
        get_active_reservations(order)
        expected_amount = order.contract.invoice.amount
    else:
        require_condition(order.stage == "recognized")
        expected_amount = order.amount - order.contract.invoice.amount
    if statement.date != day:
        raise ValidationError("Дата платежа должна совпадать с датой выписки")
    if amount != expected_amount:
        raise ValidationError("Сумма расходится с условиями договора")


def save_payment(order, day, user, statement, kind, amount):
    """Сохранить выписку в платеже без изменения оборотов."""
    validate_payment(order, kind, amount, day, statement)
    require_condition(
        not order.payments.filter(kind=kind, posted_at__isnull=False).exists()
    )
    payment, _ = Payment.objects.update_or_create(
        order=order,
        kind=kind,
        defaults={
            "date": day,
            "author": user,
            "statement": statement,
            "amount": amount,
        },
    )
    return payment


def post_payment(order, payment, user):
    """Перепроверить черновик и отразить поступление на расчётный счёт."""
    require_condition(payment.order_id == order.pk and not payment.posted_at)
    validate_payment(
        order, payment.kind, payment.amount, payment.date, payment.statement
    )
    payment.posted_by = user
    payment.posted_at = timezone.now()
    payment.save()
    is_advance = payment.kind == "advance"
    create_entry(
        order, payment.date, 1 if is_advance else 5, payment.amount, payment=payment
    )
    set_order_stage(order, "advanced" if is_advance else "paid", payment.date)


def authorize_shipment(order, day, user):
    """Проверить проведённый аванс перед выдачей разрешения."""
    require_condition(
        order.contract_id
        and order.payments.filter(
            kind="advance",
            posted_at__isnull=False,
            amount=order.contract.invoice.amount,
        ).exists(),
        "Не проведён аванс",
    )
    approve_shipment(order, day, user)


def recognize_sale(order, day, user):
    """Одновременно признать выручку, фактическую себестоимость и НДС варианта."""
    require_condition(
        order.stage == "shipped"
        and order.contract.signed_on
        and order.shipment.posted_on
    )
    shipment = order.shipment
    check_shipment_documents(shipment)
    document = SalesRecognition.objects.create(shipment=shipment, date=day, author=user)
    cost = sum(item.quantity * item.cost for item in shipment.items.all())
    vat = int(
        (Decimal(order.contract.amount) * Decimal(22) / Decimal(122)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    for step, amount in [(2, order.contract.amount), (3, cost), (4, vat)]:
        create_entry(order, day, step, amount, recognition=document)
    set_order_stage(order, "recognized", day)


def record_settlement(order, day, user):
    """Выполнить № 6 на полную сумму договора без нового поступления денег."""
    require_condition(order.stage == "paid")
    payment = order.payments.get(kind="final", posted_at__isnull=False)
    document = Settlement.objects.create(
        payment=payment, recognition=order.shipment.recognition, date=day, author=user
    )
    create_entry(order, day, 6, order.amount, settlement=document)
    set_order_stage(order, "settled", day)
