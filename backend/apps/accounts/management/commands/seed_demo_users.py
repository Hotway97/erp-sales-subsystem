"""Подготовить кабинеты без сброса паролей и статусов существующих записей."""

import os

from apps.accounts.access import ROLES, sync_groups
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **options):
        """Назначить каждому новому пользователю одноимённую рабочую группу."""
        sync_groups()
        for name in ROLES:
            if User.objects.filter(username=name).exists():
                continue
            key = name.upper() + "_PASSWORD"
            password = os.getenv(key)
            if not password or password == "change-me":
                raise CommandError(f"Заполните {key}")
            User.objects.create_user(name, password=password).groups.set(
                [Group.objects.get(name=name)]
            )
