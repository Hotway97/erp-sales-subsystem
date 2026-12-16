"""Справочники и коммерческие документы. Суммы варианта указаны в целых рублях."""

from django.conf import settings
from django.db import models as m


class Reference(m.Model):
    code = m.CharField(max_length=32, unique=True)
    name = m.CharField(max_length=180)

    class Meta:
        abstract = True


class Customer(Reference):
    inn = m.CharField(max_length=12, blank=True)


class Product(Reference):
    unit = m.CharField(max_length=12, default="шт.")


class Warehouse(Reference):
    pass


class Account(Reference):
    kind = m.CharField(max_length=3, choices=[("А", "А"), ("П", "П"), ("А/П", "А/П")])


class Document(m.Model):
    number = m.CharField(max_length=48, unique=True)
    date = m.DateField()

    class Meta:
        abstract = True


class Contract(Document):
    amount = m.PositiveBigIntegerField()
    advance_percent = m.PositiveSmallIntegerField(default=50)
    signed_on = m.DateField(null=True)
    signed_by = m.ForeignKey(settings.AUTH_USER_MODEL, m.PROTECT, null=True)


class Invoice(Document):
    contract = m.OneToOneField(Contract, m.PROTECT)
    amount = m.PositiveBigIntegerField()
