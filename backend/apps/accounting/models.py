"""Основания операций и регистр двойной записи."""

from django.conf import settings
from django.db import models as m

from apps.catalog.models import Account, Document
from apps.sales.models import SalesOrder
from apps.warehouse.models import Shipment


class OpeningBalance(m.Model):
    account = m.ForeignKey(Account, m.PROTECT, related_name="balances")
    date = m.DateField()
    amount = m.BigIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["account", "date"], name="unique_opening")
        ]


class BankStatement(Document):
    pass


class Payment(m.Model):
    statement = m.ForeignKey(BankStatement, m.PROTECT)
    order = m.ForeignKey(SalesOrder, m.PROTECT, related_name="payments")
    kind = m.CharField(
        max_length=10, choices=[("advance", "Аванс"), ("final", "Доплата")]
    )
    amount = m.PositiveBigIntegerField()
    date = m.DateField()
    author = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT, related_name="+")
    posted_by = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT, null=True)
    posted_at = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["order", "kind"], name="one_payment_per_kind")
        ]


class Operation(m.Model):
    date = m.DateField()
    author = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT)

    class Meta:
        abstract = True


class SalesRecognition(Operation):
    shipment = m.OneToOneField(Shipment, m.PROTECT, related_name="recognition")


class Settlement(Operation):
    recognition = m.OneToOneField(SalesRecognition, m.PROTECT)
    payment = m.OneToOneField(Payment, m.PROTECT)


class AccountingEntry(m.Model):
    order = m.ForeignKey(SalesOrder, m.PROTECT, related_name="entries")
    date = m.DateField()
    step = m.PositiveSmallIntegerField()
    debit = m.ForeignKey(Account, m.PROTECT, to_field="code", related_name="debits")
    credit = m.ForeignKey(Account, m.PROTECT, to_field="code", related_name="credits")
    amount = m.PositiveBigIntegerField()
    payment = m.OneToOneField(Payment, m.PROTECT, null=True)
    recognition = m.ForeignKey(SalesRecognition, m.PROTECT, null=True)
    settlement = m.OneToOneField(Settlement, m.PROTECT, null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["order", "step"], name="one_entry_per_step"),
            m.CheckConstraint(
                name="entry_source",
                condition=(
                    m.Q(
                        step__in=[1, 5],
                        payment__isnull=False,
                        recognition__isnull=True,
                        settlement__isnull=True,
                    )
                    | m.Q(
                        step__in=[2, 3, 4],
                        payment__isnull=True,
                        recognition__isnull=False,
                        settlement__isnull=True,
                    )
                    | m.Q(
                        step=6,
                        payment__isnull=True,
                        recognition__isnull=True,
                        settlement__isnull=False,
                    )
                ),
            ),
        ]
