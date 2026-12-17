"""Комплектация и фактическое списание со склада."""

from django.conf import settings
from django.db import models

from apps.catalog.models import Document
from apps.sales.models import Reservation, SalesOrder, StockBalance


class Shipment(models.Model):
    order = models.OneToOneField(SalesOrder, models.PROTECT)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="+"
    )
    date = models.DateField()
    posted_on = models.DateField(null=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True)


class ShipmentItem(models.Model):
    shipment = models.ForeignKey(Shipment, models.PROTECT, related_name="items")
    reservation = models.OneToOneField(Reservation, models.PROTECT)
    quantity = models.PositiveIntegerField()
    cost = models.PositiveBigIntegerField()


class ShipmentDocument(Document):
    shipment = models.ForeignKey(Shipment, models.PROTECT, related_name="documents")
    kind = models.CharField(max_length=48)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shipment", "kind"], name="unique_package_document"
            )
        ]


class StockMovement(models.Model):
    item = models.OneToOneField(ShipmentItem, models.PROTECT)
    stock = models.ForeignKey(StockBalance, models.PROTECT)
    date = models.DateField()
    quantity = models.PositiveIntegerField()
    cost = models.PositiveBigIntegerField()


class ProductionReceipt(models.Model):
    """Проведённое поступление готовой продукции из производства."""

    product = models.ForeignKey("catalog.Product", models.PROTECT)
    warehouse = models.ForeignKey("catalog.Warehouse", models.PROTECT)
    date = models.DateField()
    quantity = models.PositiveIntegerField()
    cost = models.PositiveBigIntegerField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="receipt_positive_qty"
            ),
            models.CheckConstraint(
                condition=models.Q(cost__gt=0), name="receipt_positive_cost"
            ),
        ]
