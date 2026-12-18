"""Журнал, оборотно-сальдовая ведомость и формы варианта 1."""

from collections import defaultdict

from django.db.models import Q
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.accounts.access import display_role, require
from apps.catalog.models import Account
from apps.sales.services import OPENING_DATE
from apps.warehouse.models import ProductionReceipt

from .models import AccountingEntry, OpeningBalance


def default_end():
    """Вернуть текущий рабочий день для периода отчёта по умолчанию."""
    from config.serializers import working_date

    return working_date()


class Period(serializers.Serializer):
    start = serializers.DateField(default=OPENING_DATE)
    end = serializers.DateField(default=default_end)
    account = serializers.CharField(required=False)
    order = serializers.IntegerField(required=False)

    def validate(self, attrs):
        """Проверить включительные границы учётного периода."""
        if not OPENING_DATE <= attrs["start"] <= attrs["end"]:
            raise serializers.ValidationError("Недопустимый период")
        return attrs


def turnover(start, end):
    """Перенести более ранние обороты в начальное сальдо периода."""
    opening = defaultdict(
        int,
        OpeningBalance.objects.filter(date=OPENING_DATE).values_list(
            "account__code", "amount"
        ),
    )
    debit = defaultdict(int)
    credit = defaultdict(int)
    for day, debit_code, credit_code, amount in AccountingEntry.objects.filter(
        date__lte=end
    ).values_list("date", "debit_id", "credit_id", "amount"):
        if day < start:
            opening[debit_code] += amount
            opening[credit_code] -= amount
        else:
            debit[debit_code] += amount
            credit[credit_code] += amount
    for receipt in ProductionReceipt.objects.filter(date__lte=end):
        amount = receipt.quantity * receipt.cost
        if receipt.date < start:
            opening["43"] += amount
            opening["20"] -= amount
        else:
            debit["43"] += amount
            credit["20"] += amount
    rows = []
    for code, name in Account.objects.order_by("id").values_list("code", "name"):
        initial = opening[code]
        closing = initial + debit[code] - credit[code]
        rows.append(
            {
                "code": code,
                "name": name,
                "opening_dt": max(initial, 0),
                "opening_kt": max(-initial, 0),
                "dt": debit[code],
                "kt": credit[code],
                "closing_dt": max(closing, 0),
                "closing_kt": max(-closing, 0),
            }
        )
    return rows


def balance(rows):
    """Включить накопленный результат продаж в строку 1370 без закрывающих записей."""
    closing_balance = {
        row["code"]: row["closing_dt"] - row["closing_kt"] for row in rows
    }
    # Знак сальдо в ОСВ положителен по дебету и отрицателен по кредиту.
    accumulated_profit = -sum(
        closing_balance[code] for code in ("90.1", "90.2", "90.3")
    )
    assets = {
        "1150": closing_balance["01"] + closing_balance["02"],
        "1210": closing_balance["10"] + closing_balance["20"] + closing_balance["43"],
        "1230": sum(max(closing_balance[code], 0) for code in ("60.1", "62.2")),
        "1250": closing_balance["51"],
    }
    liabilities = {
        "1310": -closing_balance["80"],
        "1370": -closing_balance["84"] + accumulated_profit,
        "1520": sum(
            max(-closing_balance[code], 0)
            for code in ("60.2", "62.1", "68.2", "68.3", "69", "70")
        ),
    }
    return {
        **assets,
        "1600": sum(assets.values()),
        **liabilities,
        "1700": sum(liabilities.values()),
    }


def income(rows):
    """Вычесть НДС из продаж и себестоимость из выручки за период."""
    by_code = {row["code"]: row for row in rows}
    revenue = by_code["90.1"]["kt"] - by_code["90.3"]["dt"]
    cost = by_code["90.2"]["dt"]
    profit = revenue - cost
    return {
        "2110": revenue,
        "2120": cost,
        "2100": profit,
        "2200": profit,
        "2300": profit,
        "2400": profit,
    }


def entry_source(entry):
    """Определить название основания и ответственного за проводку."""
    if entry.payment_id:
        statement = entry.payment.statement
        return (
            f"Платёж № {entry.payment_id} · выписка {statement.number}",
            entry.payment.posted_by,
        )
    if entry.recognition_id:
        shipment = entry.recognition.shipment
        waybill = shipment.documents.get(kind="Накладная")
        source = f"Продажа № {entry.recognition_id} · {entry.order.contract.number} · {waybill.number}"
        return source, entry.recognition.author
    source = f"Расчёт № {entry.settlement_id} · платёж № {entry.settlement.payment_id}"
    return source, entry.settlement.author


def journal(start, end, account=None, order=None):
    """Выбрать проводки за период с фильтрами по счёту и номеру заказа."""
    entries = AccountingEntry.objects.filter(date__range=(start, end))
    if account:
        entries = entries.filter(Q(debit_id=account) | Q(credit_id=account))
    if order is not None:
        entries = entries.filter(order_id=order)

    entries = entries.select_related(
        "payment__statement",
        "payment__posted_by",
        "order__contract",
        "recognition__shipment",
        "recognition__author",
        "settlement__author",
    )
    result = []
    for entry in entries.order_by("date", "id"):
        source, author = entry_source(entry)
        result.append(
            {
                "order": entry.order_id,
                "step": entry.step,
                "date": entry.date,
                "debit": entry.debit_id,
                "credit": entry.credit_id,
                "amount": entry.amount,
                "source": source,
                "author": author.username,
                "author_role": display_role(author),
            }
        )
    if order is None and (not account or account in ("20", "43")):
        receipts = ProductionReceipt.objects.filter(
            date__range=(start, end)
        ).select_related("author")
        result.extend(
            {
                "order": None,
                "step": None,
                "date": receipt.date,
                "debit": "43",
                "credit": "20",
                "amount": receipt.quantity * receipt.cost,
                "source": f"Поступление продукции № {receipt.pk}",
                "author": receipt.author.username,
                "author_role": display_role(receipt.author),
            }
            for receipt in receipts
        )
    return sorted(result, key=lambda row: row["date"])


@api_view(["GET"])
def report(request, kind):
    """Сформировать отчёт непосредственно по журналу на момент запроса."""
    require(request.user, "ledger" if kind == "entries" else "reports")
    form = Period(data=request.query_params)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    if kind == "entries":
        return Response(journal(**data))
    rows = turnover(data["start"], data["end"])
    if kind == "balance":
        return Response(balance(rows))
    if kind == "p-and-l":
        return Response(income(rows))
    return Response(rows)
