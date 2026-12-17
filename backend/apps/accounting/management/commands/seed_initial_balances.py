"""Загрузка исходных данных Excel без перезаписи текущего состояния."""

import csv
from pathlib import Path

from apps.accounting.models import OpeningBalance
from apps.catalog.models import Account, Customer, Product, Warehouse
from apps.sales.models import StockBalance
from apps.sales.services import OPENING_DATE
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **options):
        """Создать отсутствующие позиции, счета и начальные сальдо."""
        Customer.objects.get_or_create(code="001", defaults={"name": "ООО «Меридиан»"})
        warehouse, _ = Warehouse.objects.get_or_create(
            code="ГП", defaults={"name": "Склад готовой продукции"}
        )
        for number, (quantity, cost) in enumerate(
            [(5, 500000), (6, 450000), (20, 360000), (30, 320000)], 1
        ):
            product, _ = Product.objects.get_or_create(
                code=f"ГП{number}", defaults={"name": f"Готовая продукция {number}"}
            )
            StockBalance.objects.get_or_create(
                product=product,
                warehouse=warehouse,
                defaults={"quantity": quantity, "cost": cost},
            )
        with (Path(__file__).resolve().parents[2] / "opening.csv").open(
            encoding="utf-8"
        ) as source:
            for code, name, kind, amount in csv.reader(source):
                account, _ = Account.objects.get_or_create(
                    code=code, defaults={"name": name, "kind": kind}
                )
                OpeningBalance.objects.get_or_create(
                    account=account, date=OPENING_DATE, defaults={"amount": int(amount)}
                )
