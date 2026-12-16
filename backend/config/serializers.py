"""Проверка полей, полученных из форм заказов, отгрузок и платежей."""

from apps.accounting.models import BankStatement
from apps.catalog.models import Customer, Product, Warehouse
from apps.sales import services as sales
from rest_framework import serializers


class OperationDate(serializers.Serializer):
    date = serializers.DateField()

    def validate_date(self, value):
        """Отсечь операции до ввода остатков."""
        if value < sales.OPENING_DATE:
            raise serializers.ValidationError("Дата ранее ввода остатков")
        return value


class OrderLineInput(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    quantity = serializers.IntegerField(min_value=1, max_value=2147483647)


class OrderDraft(OperationDate):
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


class PaymentInput(OrderOperationInput):
    statement = serializers.PrimaryKeyRelatedField(queryset=BankStatement.objects.all())
    amount = serializers.IntegerField(min_value=1)
    kind = serializers.ChoiceField(choices=["advance", "final"])


class StatementInput(OperationDate):
    number = serializers.CharField(max_length=48)


def validate_request(serializer_class, request):
    """Проверить поля перед обращением к бизнес-логике."""
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data
