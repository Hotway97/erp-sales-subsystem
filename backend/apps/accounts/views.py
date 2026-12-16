"""Вход и управление пользователями через рабочие группы."""

from django.contrib.auth import authenticate
from django.contrib.auth.models import Group, User
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .access import ROLE_PERMISSIONS, require, role


class UserInput(serializers.ModelSerializer):
    password = serializers.CharField(
        min_length=8, trim_whitespace=False, write_only=True
    )
    role = serializers.ChoiceField(choices=list(ROLE_PERMISSIONS))

    class Meta:
        model = User
        fields = ("username", "password", "role", "is_active")


def profile(user):
    """Вернуть только публичные поля учётной записи."""
    name = role(user)
    return {
        "id": user.pk,
        "username": user.username,
        "is_active": user.is_active,
        "role": name,
        "rights": sorted(ROLE_PERMISSIONS[name]),
    }


@api_view(["POST"])
@permission_classes([])
def login(request):
    """Проверить пароль и активность, выдать токен рабочего кабинета."""
    data = request.data
    if not isinstance(data, dict) or not all(
        isinstance(data.get(field), str) for field in ("username", "password")
    ):
        raise serializers.ValidationError("Введите логин и пароль")
    user = authenticate(username=data["username"], password=data["password"])
    if not user:
        return Response({"detail": "Проверьте логин и пароль"}, status=401)
    return Response(
        {**profile(user), "token": Token.objects.get_or_create(user=user)[0].key}
    )


@api_view(["POST"])
def logout(request):
    """Отозвать действующий токен."""
    request.auth.delete()
    return Response(status=204)


@api_view(["GET"])
def me(request):
    """Восстановить кабинет текущей сессии."""
    return Response(profile(request.user))


@api_view(["GET", "POST", "PATCH"])
@transaction.atomic
def users(request, pk=None):
    """Создать пользователя или изменить роль и активность с отзывом токена."""
    require(request.user, "users")
    if request.method == "GET":
        employees = (
            User.objects.filter(groups__name__in=ROLE_PERMISSIONS)
            .distinct()
            .order_by("id")
        )
        if pk is not None:
            return Response(profile(get_object_or_404(employees, pk=pk)))
        return Response([profile(employee) for employee in employees])

    if request.method == "POST":
        if pk is not None:
            raise serializers.ValidationError("Создайте пользователя через список")
        form = UserInput(data=request.data)
        form.is_valid(raise_exception=True)
        fields = form.validated_data
        group = Group.objects.get(name=fields.pop("role"))
        user = User.objects.create_user(**fields)
        user.groups.set([group])
        return Response(profile(user), status=201)

    if pk is None or pk == request.user.pk:
        raise serializers.ValidationError("Укажите другую учётную запись")
    if not isinstance(request.data, dict) or set(request.data) - {"role", "is_active"}:
        raise serializers.ValidationError("Доступны роль и статус")
    user = get_object_or_404(
        User.objects.select_for_update(), pk=pk, is_superuser=False, is_staff=False
    )
    role(user)
    form = UserInput(user, data=request.data, partial=True)
    form.is_valid(raise_exception=True)
    fields = form.validated_data
    if "is_active" in fields:
        user.is_active = fields["is_active"]
        user.save(update_fields=["is_active"])
    if "role" in fields:
        user.groups.set([Group.objects.get(name=fields["role"])])
    Token.objects.filter(user=user).delete()
    return Response(profile(user))
