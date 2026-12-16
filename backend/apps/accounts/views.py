"""Вход и управление пользователями через рабочие группы."""

from django.contrib.auth import authenticate
from django.contrib.auth.models import Group, User
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .access import ROLES, require, role


class UserInput(s.ModelSerializer):
    password = s.CharField(min_length=8, trim_whitespace=False, write_only=True)
    role = s.ChoiceField(choices=list(ROLES))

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
        "rights": sorted(ROLES[name]),
    }


@api_view(["POST"])
@permission_classes([])
def login(request):
    """Проверить пароль и активность, выдать токен рабочего кабинета."""
    data = request.data
    if not all(isinstance(data.get(k), str) for k in ("username", "password")):
        raise s.ValidationError("Введите логин и пароль")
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
        return Response(
            [
                profile(u)
                for u in User.objects.filter(groups__name__in=ROLES)
                .distinct()
                .order_by("id")
            ]
        )
    if (pk is None) != (request.method == "POST") or pk == request.user.pk:
        raise s.ValidationError("Недопустимая операция")
    user = (
        get_object_or_404(
            User.objects.select_for_update(), pk=pk, is_superuser=False, is_staff=False
        )
        if pk
        else None
    )
    if user:
        role(user)
        if set(request.data) - {"role", "is_active"}:
            raise s.ValidationError("Доступны роль и статус")
    form = UserInput(user, data=request.data, partial=bool(user))
    form.is_valid(raise_exception=True)
    fields = form.validated_data
    name = fields.pop("role", None)
    if user:
        Token.objects.filter(user=user).delete()
        if "is_active" in fields:
            user.is_active = fields["is_active"]
        user.save()
    else:
        user = User.objects.create_user(**fields)
    if name:
        user.groups.set([Group.objects.get(name=name)])
    return Response(profile(user), status=200 if pk else 201)
