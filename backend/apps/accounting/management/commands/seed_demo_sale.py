"""Полная учебная продажа на базе с загруженными справочниками и пользователями."""

from apps.accounting import services as accounting
from apps.accounting.models import BankStatement
from apps.accounts.access import ACCOUNTANT, SALES_MANAGER, WAREHOUSE_CLERK
from apps.catalog.models import Customer, Product, Warehouse
from apps.sales import services as sales
from apps.sales.models import OrderItem, SalesOrder
from apps.warehouse import services as warehouse
from django.contrib.auth.models import User
from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException


def employee(name):
    """Найти активного исполнителя с соответствующей рабочей ролью."""
    return User.objects.get(username=name, is_active=True, groups__name=name)


def pay(order, accountant, number, kind, day):
    """Сохранить выписку, затем провести платёж через сервис бухгалтерии."""
    statement = BankStatement.objects.create(number=number, date=day)
    amount = order.contract.invoice.amount
    payment = accounting.save_payment(order, day, accountant, statement, kind, amount)
    accounting.post_payment(order, payment, accountant)


def complete_sale():
    """Выполнить те же переходы, что и при работе через кабинеты."""
    day = timezone.localdate()
    manager = employee(SALES_MANAGER)
    accountant = employee(ACCOUNTANT)
    clerk = employee(WAREHOUSE_CLERK)
    order = SalesOrder.objects.create(
        customer=Customer.objects.get(code="001"),
        warehouse=Warehouse.objects.get(code="ГП"),
        author=manager,
        date=day,
        last_date=day,
    )
    for code, quantity, unit_price in (
        ("ГП1", 1, 1_000_000),
        ("ГП2", 2, 800_000),
    ):
        OrderItem.objects.create(
            order=order,
            product=Product.objects.get(code=code),
            quantity=quantity,
            unit_price=unit_price,
        )
    sales.issue_documents(order, day, manager)
    sales.reserve_stock(order, day, manager)
    pay(order, accountant, "БВ-01", "advance", day)
    sales.record_signature(order, day, manager)
    accounting.authorize_shipment(order, day, accountant)
    warehouse.prepare_shipment(order, day, clerk)
    warehouse.issue_shipment_documents(order, day, clerk)
    warehouse.post_shipment(order, day, clerk)
    accounting.recognize_sale(order, day, accountant)
    pay(order, accountant, "БВ-02", "final", day)
    accounting.record_settlement(order, day, accountant)
    return order


class Command(BaseCommand):
    help = "Провести вариант 1, если в базе ещё нет заказов и выписок."

    @transaction.atomic
    def handle(self, *args, **options):
        """Исключить параллельную загрузку и откатить весь пример при ошибке."""
        # До первого заказа нет строки для SELECT FOR UPDATE.
        with connection.cursor() as cursor:
            cursor.execute(
                "LOCK TABLE sales_salesorder, accounting_bankstatement "
                "IN SHARE ROW EXCLUSIVE MODE"
            )
        if SalesOrder.objects.exists() or BankStatement.objects.exists():
            self.stdout.write(
                "В базе уже есть заказы или выписки. Данные сохранены без изменений."
            )
            return
        try:
            order = complete_sale()
        except ObjectDoesNotExist as error:
            raise CommandError(
                "Проверьте справочники и рабочие роли. Выполните seed_initial_balances и seed_demo_users."
            ) from error
        except APIException as error:
            raise CommandError(f"Продажа отменена. {error.detail}") from error
        self.stdout.write(
            self.style.SUCCESS(
                f"Заказ № {order.pk} завершён. Откройте отчёты за {order.date:%d.%m.%Y}."
            )
        )
