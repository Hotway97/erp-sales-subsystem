"""Заказы самовывоза и распределение складского запаса."""

from django.conf import settings
from django.db import models

from apps.catalog.models import Contract, Customer, Product, Warehouse


class SalesOrder(models.Model):
    customer = models.ForeignKey(Customer, models.PROTECT)
    warehouse = models.ForeignKey(Warehouse, models.PROTECT)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    contract = models.OneToOneField(Contract, models.PROTECT, null=True)
    date = models.DateField()
    last_date = models.DateField()
    planned_pickup = models.DateField(null=True, blank=True)
    amount = models.PositiveBigIntegerField(default=2600000)
    stage = models.CharField(max_length=20, default="draft")


class OrderItem(models.Model):
    order = models.ForeignKey(SalesOrder, models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "product"], name="one_product_line"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="positive_order_qty"
            ),
        ]


class StockBalance(models.Model):
    product = models.ForeignKey(Product, models.PROTECT)
    warehouse = models.ForeignKey(Warehouse, models.PROTECT)
    quantity = models.PositiveIntegerField()
    cost = models.PositiveBigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "product"], name="unique_stock"
            )
        ]

    @property
    def reserved(self):
        """Суммировать только действующие резервы этой позиции."""
        return self.reservations.filter(status="active").aggregate(
            total=models.Sum("quantity", default=0)
        )["total"]


class Reservation(models.Model):
    item = models.OneToOneField(OrderItem, models.PROTECT)
    stock = models.ForeignKey(StockBalance, models.PROTECT, related_name="reservations")
    quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=12)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    date = models.DateField()


class ShipmentApproval(models.Model):
    order = models.OneToOneField(SalesOrder, models.PROTECT, related_name="approval")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    date = models.DateField()
