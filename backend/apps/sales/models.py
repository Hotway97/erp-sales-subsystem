"""Заказы самовывоза и распределение складского запаса."""

from django.conf import settings
from django.db import models as m

from apps.catalog.models import Contract, Customer, Product, Warehouse


class SalesOrder(m.Model):
    customer = m.ForeignKey(Customer, m.PROTECT)
    warehouse = m.ForeignKey(Warehouse, m.PROTECT)
    author = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT)
    contract = m.OneToOneField(Contract, m.PROTECT, null=True)
    date = m.DateField()
    last_date = m.DateField()
    amount = m.PositiveBigIntegerField(default=2600000)
    stage = m.CharField(max_length=20, default="draft")


class OrderItem(m.Model):
    order = m.ForeignKey(SalesOrder, m.CASCADE, related_name="items")
    product = m.ForeignKey(Product, m.PROTECT)
    quantity = m.PositiveIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["order", "product"], name="one_product_line"),
            m.CheckConstraint(condition=m.Q(quantity__gt=0), name="positive_order_qty"),
        ]


class StockBalance(m.Model):
    product = m.ForeignKey(Product, m.PROTECT)
    warehouse = m.ForeignKey(Warehouse, m.PROTECT)
    quantity = m.PositiveIntegerField()
    cost = m.PositiveBigIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["warehouse", "product"], name="unique_stock")
        ]

    @property
    def reserved(self):
        """Суммировать только действующие резервы этой позиции."""
        return self.reservations.filter(status="active").aggregate(
            total=m.Sum("quantity", default=0)
        )["total"]


class Reservation(m.Model):
    item = m.OneToOneField(OrderItem, m.PROTECT)
    stock = m.ForeignKey(StockBalance, m.PROTECT, related_name="reservations")
    quantity = m.PositiveIntegerField()
    status = m.CharField(max_length=12)
    author = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT)
    date = m.DateField()


class ShipmentApproval(m.Model):
    order = m.OneToOneField(SalesOrder, m.PROTECT, related_name="approval")
    author = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT)
    date = m.DateField()
