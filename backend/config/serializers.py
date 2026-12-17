"""Проверка полей, полученных из форм заказов, отгрузок и платежей."""

from apps.accounting.models import BankStatement
from apps.catalog.models import Customer, Product, Warehouse
from apps.sales.models import SalesOrder
from apps.sales.services import OPENING_DATE
from apps.warehouse.models import ProductionReceipt
from django.db.models import Max
from django.utils import timezone
from rest_framework import serializers


def working_date():
    """В учебной базе нельзя вернуться за уже выполненные операции."""
    orders = SalesOrder.objects.exclude(stage="draft")
    return max(
        timezone.localdate(),
        OPENING_DATE,
        orders.aggregate(day=Max("last_date"))["day"] or OPENING_DATE,
        ProductionReceipt.objects.aggregate(day=Max("date"))["day"] or OPENING_DATE,
    )


class OperationDate(serializers.Serializer):
    date = serializers.DateField(required=False)

    def validate(self, attrs):
        """Складские движения и команды проводятся одним рабочим днём."""
        day = working_date()
        if attrs.setdefault("date", day) != day:
            raise serializers.ValidationError(
                "Дата операции изменилась. Обновите страницу."
            )
        return attrs


class BankDate(serializers.Serializer):
    date = serializers.DateField()

    def validate_date(self, value):
        """Проверить дату банковского документа до создания проводок."""
        if not OPENING_DATE <= value <= working_date():
            raise serializers.ValidationError("Дата вне доступного периода выписок")
        return value


class OrderLineInput(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    quantity = serializers.IntegerField(min_value=1, max_value=2147483647)
    unit_price = serializers.IntegerField(min_value=1, max_value=1000000000)


class OrderDraft(serializers.Serializer):
    date = serializers.DateField(required=False)
    planned_pickup = serializers.DateField(required=False, allow_null=True)
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    items = OrderLineInput(many=True, allow_empty=False)

    def validate_items(self, items):
        """Не допустить повтор товара в табличной части."""
        if len({item["product"] for item in items}) != len(items):
            raise serializers.ValidationError("Повтор продукции")
        return items


class OrderOperationInput(OperationDate):
    order = serializers.IntegerField(min_value=1)


class PaymentInput(BankDate):
    order = serializers.IntegerField(min_value=1)
    statement = serializers.PrimaryKeyRelatedField(queryset=BankStatement.objects.all())
    amount = serializers.IntegerField(min_value=1)
    kind = serializers.ChoiceField(choices=["advance", "final"])


class StatementInput(BankDate):
    number = serializers.CharField(max_length=48)


def validate_request(serializer_class, request):
    """Проверить поля перед обращением к бизнес-логике."""
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class ReceiptInput(OperationDate):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    quantity = serializers.IntegerField(min_value=1, max_value=2147483647)
    cost = serializers.IntegerField(min_value=1, max_value=1000000000, required=False)
