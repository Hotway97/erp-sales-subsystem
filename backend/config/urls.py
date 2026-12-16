"""Маршруты API кабинетов и проверка доступности PostgreSQL."""

from apps.accounting.reports import report
from apps.accounts import views as auth
from apps.catalog.views import TABLES, catalog
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.urls import include, path

from . import workflow as flow


def health(request):
    """Проверить соединение без раскрытия параметров БД."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


routes = [
    path("health/", health),
    path("auth/login/", auth.login),
    path("auth/logout/", auth.logout),
    path("auth/me/", auth.me),
    path("users/", auth.users),
    path("users/<int:pk>/", auth.users),
    path("stock-balances/", flow.stock),
    path("sales-orders/", flow.orders),
    path("sales-orders/<int:pk>/", flow.orders),
    path("sales-orders/<int:pk>/items/", flow.orders),
    path("shipments/", flow.shipments),
    path("payments/", flow.payments),
    path("payments/<int:pk>/post/", flow.payments),
    path("bank-statements/", flow.statements),
    path("accounting/entries/", report, {"kind": "entries"}),
    *[
        path(f"reports/{kind}/", report, {"kind": kind})
        for kind in ("osv", "balance", "p-and-l")
    ],
    *[
        path(f"{resource}/{suffix}", catalog, {"resource": resource})
        for resource in TABLES
        for suffix in ("", "<int:pk>/")
    ],
    *[
        path(f"sales-orders/<int:pk>/{action}/", flow.command, {"action": action})
        for action in flow.COMMANDS
    ],
    *[
        path(f"shipments/<int:pk>/{action}/", flow.shipments, {"action": action})
        for action in ("documents", "post")
    ],
]
urlpatterns = [path("api/", include(routes))]
