"""Проведение оснований варианта 1 под общей блокировкой заказа."""

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.sales.services import active, advance, approve, check
from apps.warehouse.services import check_package

from .models import AccountingEntry, Payment, SalesRecognition, Settlement

PAIRS = {
    1: ("51", "62.1"),
    2: ("62.2", "90.1"),
    3: ("90.2", "43"),
    4: ("90.3", "68.3"),
    5: ("51", "62.2"),
    6: ("62.2", "62.1"),
}


def entry(order, day, step, amount, **source):
    """Записать одну пару счетов со ссылкой на документ."""
    debit, credit = PAIRS[step]
    AccountingEntry.objects.create(
        order=order,
        date=day,
        step=step,
        amount=amount,
        debit_id=debit,
        credit_id=credit,
        **source,
    )


def validate_payment(order, kind, amount):
    """Сопоставить этап и сумму со счётом либо остатком по договору."""
    check(order.stage == ("reserved" if kind == "advance" else "recognized"))
    invoice = order.contract.invoice.amount
    if kind == "advance":
        active(order)
    if amount != (invoice if kind == "advance" else order.amount - invoice):
        raise ValidationError("Сумма расходится с условиями договора")


def save_payment(order, day, user, statement, kind, amount):
    """Сохранить выписку в платеже без изменения оборотов."""
    validate_payment(order, kind, amount)
    check(statement.date <= day, "Выписка датирована позже платежа")
    check(not order.payments.filter(kind=kind, posted_at__isnull=False).exists())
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
    check(payment.order_id == order.pk and not payment.posted_at)
    validate_payment(order, payment.kind, payment.amount)
    payment.posted_by = user
    payment.posted_at = timezone.now()
    payment.save()
    first = payment.kind == "advance"
    entry(order, payment.date, 1 if first else 5, payment.amount, payment=payment)
    advance(order, "advanced" if first else "paid", payment.date)


def authorize(order, day, user):
    """Проверить проведённый аванс перед выдачей разрешения."""
    check(
        order.contract_id
        and order.payments.filter(
            kind="advance",
            posted_at__isnull=False,
            amount=order.contract.invoice.amount,
        ).exists(),
        "Не проведён аванс",
    )
    approve(order, day, user)


def recognize(order, day, user):
    """Одновременно признать выручку, фактическую себестоимость и НДС варианта."""
    check(
        order.stage == "shipped"
        and order.contract.signed_on
        and order.shipment.posted_on
    )
    shipment = order.shipment
    check_package(shipment)
    doc = SalesRecognition.objects.create(shipment=shipment, date=day, author=user)
    cost = sum(i.quantity * i.cost for i in shipment.items.all())
    for step, amount in [(2, order.contract.amount), (3, cost), (4, 468852)]:
        entry(order, day, step, amount, recognition=doc)
    advance(order, "recognized", day)


def settle(order, day, user):
    """Выполнить № 6 на полную сумму договора без нового поступления денег."""
    check(order.stage == "paid")
    payment = order.payments.get(kind="final", posted_at__isnull=False)
    doc = Settlement.objects.create(
        payment=payment, recognition=order.shipment.recognition, date=day, author=user
    )
    entry(order, day, 6, order.amount, settlement=doc)
    advance(order, "settled", day)
