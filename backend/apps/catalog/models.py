"""Справочники и коммерческие документы. Суммы варианта указаны в целых рублях."""

from django.conf import settings
from django.db import models


class Reference(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=180)

    class Meta:
        abstract = True


class Customer(Reference):
    inn = models.CharField(max_length=12, blank=True)


class Product(Reference):
    unit = models.CharField(max_length=12, default="шт.")


class Warehouse(Reference):
    pass


class Account(Reference):
    kind = models.CharField(
        max_length=3, choices=[("А", "А"), ("П", "П"), ("А/П", "А/П")]
    )


class Document(models.Model):
    number = models.CharField(max_length=48, unique=True)
    date = models.DateField()

    class Meta:
        abstract = True


class Contract(Document):
    amount = models.PositiveBigIntegerField()
    advance_percent = models.PositiveSmallIntegerField(default=50)
    signed_on = models.DateField(null=True)
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True)


class Invoice(Document):
    contract = models.OneToOneField(Contract, models.PROTECT)
    amount = models.PositiveBigIntegerField()
