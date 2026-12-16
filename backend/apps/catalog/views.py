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

    item = get_object_or_404(table, pk=pk) if pk else None
    if request.method == "GET":
        return Response(
            Record(item or table.objects.order_by("code"), many=not pk).data
        )
    require(request.user, "edit_catalog")
    if (request.method == "POST") == bool(pk) or (pk and "code" in request.data):
        raise serializers.ValidationError("Код неизменяем")
    form = Record(item, data=request.data, partial=bool(pk))
    form.is_valid(raise_exception=True)
    form.save()
    return Response(form.data, status=200 if pk else 201)
