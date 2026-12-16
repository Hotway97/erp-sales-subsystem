"""Комплектация и фактическое списание со склада."""

from django.conf import settings
from django.db import models as m

from apps.catalog.models import Document
from apps.sales.models import Reservation, SalesOrder, StockBalance


class Shipment(m.Model):
    order = m.OneToOneField(SalesOrder, m.PROTECT)
    author = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT, related_name="+")
    date = m.DateField()
    posted_on = m.DateField(null=True)
    posted_by = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT, null=True)


class ShipmentItem(m.Model):
    shipment = m.ForeignKey(Shipment, m.PROTECT, related_name="items")
    reservation = m.OneToOneField(Reservation, m.PROTECT)
    quantity = m.PositiveIntegerField()
    cost = m.PositiveBigIntegerField()


class ShipmentDocument(Document):
    shipment = m.ForeignKey(Shipment, m.PROTECT, related_name="documents")
    kind = m.CharField(max_length=48)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["shipment", "kind"], name="unique_package_document"
            )
        ]


class StockMovement(m.Model):
    item = m.OneToOneField(ShipmentItem, m.PROTECT)
    stock = m.ForeignKey(StockBalance, m.PROTECT)
    date = m.DateField()
    quantity = m.PositiveIntegerField()
    cost = m.PositiveBigIntegerField()
