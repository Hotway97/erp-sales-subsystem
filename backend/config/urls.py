"""Маршруты API кабинетов и проверка доступности PostgreSQL."""

from apps.accounting.reports import report
from apps.accounts import views as auth
from apps.catalog.views import TABLES, catalog
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.urls import include, path

from . import workflow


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
    path("calendar/", workflow.calendar),
    path("auth/login/", auth.login),
    path("auth/logout/", auth.logout),
    path("auth/me/", auth.me),
    path("users/", auth.users),
    path("users/<int:pk>/", auth.users),
    path("stock-balances/", workflow.stock),
    path("production-receipts/", workflow.receipts),
    path("sales-orders/", workflow.orders),
    path("sales-orders/<int:pk>/", workflow.orders),
    path("sales-orders/<int:pk>/items/", workflow.orders),
    path("shipments/", workflow.shipments),
    path("payments/", workflow.payments),
    path("payments/<int:pk>/post/", workflow.payments),
    path("bank-statements/", workflow.statements),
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
        path(f"sales-orders/<int:pk>/{action}/", workflow.command, {"action": action})
        for action in workflow.COMMANDS
    ],
    *[
        path(f"shipments/<int:pk>/{action}/", workflow.shipments, {"action": action})
        for action in ("documents", "post")
    ],
]
urlpatterns = [path("api/", include(routes))]
