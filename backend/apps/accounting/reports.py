"""Журнал, оборотно-сальдовая ведомость и формы варианта 1."""

from collections import defaultdict
from datetime import date

from rest_framework import serializers as s
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.accounts.access import require
from apps.catalog.models import Account
from apps.sales.services import START

from .models import AccountingEntry, OpeningBalance


class Period(s.Serializer):
    start = s.DateField(default=START)
    end = s.DateField(default=date(2027, 1, 31))
    account = s.CharField(required=False)
    order = s.IntegerField(required=False)

    def validate(self, attrs):
        """Проверить включительные границы учётного периода."""
        if not START <= attrs["start"] <= attrs["end"]:
            raise s.ValidationError("Недопустимый период")
        return attrs


def turnover(start, end):
    """Перенести более ранние обороты в начальное сальдо периода."""
    opening = defaultdict(
        int,
        OpeningBalance.objects.filter(date=START).values_list(
            "account__code", "amount"
        ),
    )
    debit = defaultdict(int)
    credit = defaultdict(int)
    for day, dt, kt, value in AccountingEntry.objects.filter(date__lte=end).values_list(
        "date", "debit_id", "credit_id", "amount"
    ):
        if day < start:
            opening[dt] += value
            opening[kt] -= value
        else:
            debit[dt] += value
            credit[kt] += value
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
    net = {r["code"]: r["closing_dt"] - r["closing_kt"] for r in rows}
    assets = {
        "1150": net["01"] + net["02"],
        "1210": net["10"] + net["20"] + net["43"],
        "1230": sum(max(net[k], 0) for k in ("60.1", "62.2")),
        "1250": net["51"],
    }
    liabilities = {
        "1310": -net["80"],
        "1370": -sum(net[k] for k in ("84", "90.1", "90.2", "90.3")),
        "1520": sum(
            max(-net[k], 0) for k in ("60.2", "62.1", "68.2", "68.3", "69", "70")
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
    by_code = {r["code"]: r for r in rows}
    revenue = by_code["90.1"]["kt"] - by_code["90.3"]["dt"]
    cost = by_code["90.2"]["dt"]
    return {
        "2110": revenue,
        "2120": cost,
        **dict.fromkeys(("2100", "2200", "2300", "2400"), revenue - cost),
    }


def journal(start, end, account=None, order=None):
    """Раскрыть основание, дату и автора каждой записи."""
    result = []
    for e in AccountingEntry.objects.filter(date__range=(start, end)).order_by(
        "date", "id"
    ):
        if (
            account
            and account not in (e.debit_id, e.credit_id)
            or order
            and order != e.order_id
        ):
            continue
        if e.payment_id:
            source = f"Платёж № {e.payment_id} · выписка {e.payment.statement.number}"
            author = e.payment.posted_by
        elif e.recognition_id:
            source = f"Продажа № {e.recognition_id} · {e.order.contract.number} · {e.recognition.shipment.documents.get(kind='Накладная').number}"
            author = e.recognition.author
        else:
            source = f"Расчёт № {e.settlement_id} · платёж № {e.settlement.payment_id}"
            author = e.settlement.author
        result.append(
            {
                "order": e.order_id,
                "step": e.step,
                "date": e.date,
                "debit": e.debit_id,
                "credit": e.credit_id,
                "amount": e.amount,
                "source": source,
                "author": author.username,
            }
        )
    return result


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
