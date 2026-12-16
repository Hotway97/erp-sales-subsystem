"""Матрица прав. Одни и те же коды используются API и меню кабинета."""

from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from rest_framework.exceptions import PermissionDenied

MANAGER = "sales_manager"
CLERK = "warehouse_clerk"
BOOK = "accountant"
DIRECTOR = "director"
ADMIN = "administrator"
COMMON = {"products", "warehouses"}
BUSINESS = COMMON | {"orders", "stock"}
FINANCE = BUSINESS | {"customers", "accounts", "ledger", "reports", "payments"}
ROLES = {
    MANAGER: BUSINESS | {"customers", "sell"},
    CLERK: BUSINESS | {"ship", "shipments"},
    BOOK: FINANCE | {"post", "shipments"},
    DIRECTOR: FINANCE | {"shipments", "overview"},
    ADMIN: COMMON | {"users", "customers", "accounts", "edit_catalog"},
}


def sync_groups():
    """Создать или обновить только рабочие группы подсистемы."""
    content = ContentType.objects.get_for_model(User)
    for name, codes in ROLES.items():
        group, _ = Group.objects.get_or_create(name=name)
        group.permissions.set(
            [
                Permission.objects.get_or_create(
                    content_type=content,
                    codename="erp_" + code,
                    defaults={"name": "ERP " + code},
                )[0]
                for code in codes
            ]
        )


def role(user):
    """При неоднозначной роли закрыть доступ."""
    names = list(user.groups.filter(name__in=ROLES).values_list("name", flat=True))
    if len(names) != 1:
        raise PermissionDenied()
    return names[0]


def require(user, code):
    """Проверить право роли и фактическое разрешение Django."""
    if code not in ROLES[role(user)] or not user.has_perm("auth.erp_" + code):
        raise PermissionDenied()
