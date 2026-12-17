"""Матрица прав. Одни и те же коды используются API и меню кабинета."""

from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from rest_framework.exceptions import PermissionDenied

SALES_MANAGER = "sales_manager"
WAREHOUSE_CLERK = "warehouse_clerk"
ACCOUNTANT = "accountant"
DIRECTOR = "director"
ADMINISTRATOR = "administrator"
COMMON = {"products", "warehouses"}
BUSINESS = COMMON | {"orders", "stock"}
FINANCE = BUSINESS | {"customers", "accounts", "ledger", "reports", "payments"}
ROLE_PERMISSIONS = {
    SALES_MANAGER: BUSINESS | {"customers", "sell"},
    WAREHOUSE_CLERK: BUSINESS | {"ship", "shipments"},
    ACCOUNTANT: FINANCE | {"post", "shipments"},
    DIRECTOR: FINANCE | {"shipments", "overview"},
    ADMINISTRATOR: COMMON | {"users", "customers", "accounts", "edit_catalog"},
}


def sync_groups():
    """Создать или обновить только рабочие группы подсистемы."""
    user_type = ContentType.objects.get_for_model(User)
    for name, codes in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=name)
        permissions = []
        for code in codes:
            permission, _ = Permission.objects.get_or_create(
                content_type=user_type,
                codename="erp_" + code,
                defaults={"name": "ERP " + code},
            )
            permissions.append(permission)
        group.permissions.set(permissions)


def role(user):
    """При неоднозначной роли закрыть доступ."""
    names = list(
        user.groups.filter(name__in=ROLE_PERMISSIONS).values_list("name", flat=True)
    )
    if len(names) != 1:
        raise PermissionDenied()
    return names[0]


def display_role(user):
    """Вернуть текущую роль для отображения без проверки доступа."""
    if user is None:
        return None
    names = list(
        user.groups.filter(name__in=ROLE_PERMISSIONS).values_list("name", flat=True)
    )
    return names[0] if len(names) == 1 else None


def require(user, code):
    """Проверить право роли и фактическое разрешение Django."""
    if code not in ROLE_PERMISSIONS[role(user)] or not user.has_perm(
        "auth.erp_" + code
    ):
        raise PermissionDenied()
