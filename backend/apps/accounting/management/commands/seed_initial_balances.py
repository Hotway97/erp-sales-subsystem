"""Загрузка исходных данных Excel без перезаписи текущего состояния."""

import csv
from datetime import timedelta
from pathlib import Path

from apps.accounting.models import OpeningBalance
from apps.accounts.access import WAREHOUSE_CLERK
from apps.catalog.models import Account, Customer, Product, Warehouse
from apps.sales.models import StockBalance
from apps.sales.services import OPENING_DATE
from apps.warehouse.services import receive_production
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction


def warehouse_author():
    """Найти кладовщика, при необходимости создав учебные кабинеты."""
    author = User.objects.filter(
        username=WAREHOUSE_CLERK, is_active=True, groups__name=WAREHOUSE_CLERK
    ).first()
    if author is None:
        call_command("seed_demo_users")
        author = User.objects.get(username=WAREHOUSE_CLERK)
    return author


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **options):
        """Создать отсутствующие позиции, счета и начальные сальдо."""
        Customer.objects.get_or_create(code="001", defaults={"name": "ООО «Меридиан»"})
        warehouse, _ = Warehouse.objects.get_or_create(
            code="ГП", defaults={"name": "Склад готовой продукции"}
        )
        author = warehouse_author()
        receipt_day = OPENING_DATE - timedelta(days=1)
        for number, (quantity, cost) in enumerate(
            [(5, 500000), (6, 450000), (20, 360000), (30, 320000)], 1
        ):
            product, _ = Product.objects.get_or_create(
                code=f"ГП{number}", defaults={"name": f"Готовая продукция {number}"}
            )
            if not StockBalance.objects.filter(
                product=product, warehouse=warehouse
            ).exists():
                receive_production(
                    product=product,
                    warehouse=warehouse,
                    date=receipt_day,
                    quantity=quantity,
                    cost=cost,
                    user=author,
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
