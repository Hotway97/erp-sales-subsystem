"""Основания операций и регистр двойной записи."""

from django.conf import settings
from django.db import models

from apps.catalog.models import Account, Document
from apps.sales.models import SalesOrder
from apps.warehouse.models import Shipment


class OpeningBalance(models.Model):
    account = models.ForeignKey(Account, models.PROTECT, related_name="balances")
    date = models.DateField()
    amount = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account", "date"], name="unique_opening")
        ]


class BankStatement(Document):
    pass


class Payment(models.Model):
    statement = models.ForeignKey(BankStatement, models.PROTECT)
    order = models.ForeignKey(SalesOrder, models.PROTECT, related_name="payments")
    kind = models.CharField(
        max_length=10, choices=[("advance", "Аванс"), ("final", "Доплата")]
    )
    amount = models.PositiveBigIntegerField()
    date = models.DateField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="+"
    )
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True)
    posted_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "kind"], name="one_payment_per_kind"
            )
        ]


class Operation(models.Model):
    date = models.DateField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)

    class Meta:
        abstract = True


class SalesRecognition(Operation):
    shipment = models.OneToOneField(
        Shipment, models.PROTECT, related_name="recognition"
    )


class Settlement(Operation):
    recognition = models.OneToOneField(SalesRecognition, models.PROTECT)
    payment = models.OneToOneField(Payment, models.PROTECT)


class AccountingEntry(models.Model):
    order = models.ForeignKey(SalesOrder, models.PROTECT, related_name="entries")
    date = models.DateField()
    step = models.PositiveSmallIntegerField()
    debit = models.ForeignKey(
        Account, models.PROTECT, to_field="code", related_name="debits"
    )
    credit = models.ForeignKey(
        Account, models.PROTECT, to_field="code", related_name="credits"
    )
    amount = models.PositiveBigIntegerField()
    payment = models.OneToOneField(Payment, models.PROTECT, null=True)
    recognition = models.ForeignKey(SalesRecognition, models.PROTECT, null=True)
    settlement = models.OneToOneField(Settlement, models.PROTECT, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "step"], name="one_entry_per_step"
            ),
            models.CheckConstraint(
                name="entry_source",
                condition=(
                    models.Q(
                        step__in=[1, 5],
                        payment__isnull=False,
                        recognition__isnull=True,
                        settlement__isnull=True,
                    )
                    | models.Q(
                        step__in=[2, 3, 4],
                        payment__isnull=True,
                        recognition__isnull=False,
                        settlement__isnull=True,
                    )
                    | models.Q(
                        step=6,
                        payment__isnull=True,
                        recognition__isnull=True,
                        settlement__isnull=False,
                    )
                ),
            ),
        ]
