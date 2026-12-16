"""Справочники ERP с неизменяемыми ключами после создания."""

from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.accounts.access import require

from .models import Account, Customer, Product, Warehouse

TABLES = {
    "customers": Customer,
    "products": Product,
    "warehouses": Warehouse,
    "accounts": Account,
}


@api_view(["GET", "POST", "PATCH"])
def catalog(request, resource, pk=None):
    """Показать справочник или проверить и записать поля администратора."""
    require(request.user, resource)
    table = TABLES[resource]

    class Record(serializers.ModelSerializer):
        class Meta:
            model = table
            fields = "__all__"

    item = get_object_or_404(table, pk=pk) if pk is not None else None
    if request.method == "GET":
        return Response(
            Record(item or table.objects.order_by("code"), many=pk is None).data
        )
    require(request.user, "edit_catalog")
    if request.method == "POST" and item is not None:
        raise serializers.ValidationError("Для создания используйте список")
    if request.method == "PATCH" and item is None:
        raise serializers.ValidationError("Укажите номер записи")
    if item is not None and "code" in request.data:
        raise serializers.ValidationError("Код неизменяем")
    form = Record(item, data=request.data, partial=bool(pk))
    form.is_valid(raise_exception=True)
    form.save()
    return Response(form.data, status=200 if pk else 201)
