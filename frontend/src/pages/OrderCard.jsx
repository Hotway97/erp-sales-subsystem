import React, { useState } from "react";
import { money, date, stages, employee } from "../store/data";
import { Table } from "../components/ui";
import { PrintDocument } from "../components/PrintDocument";
import { PaymentForm } from "./PaymentForm";
import { OrderActions } from "./OrderActions";

/** Карточка сделки с доступными текущему отделу документами и переходами. */
export function OrderCard(props) {
  const { order, user, run, calendar } = props;
  const [printDocument, setPrintDocument] = useState(null);
  const ledgerStart =
    order.date < calendar.opening ? calendar.opening : order.date;
  if (printDocument)
    return (
      <PrintDocument
        order={order}
        document={printDocument}
        close={() => setPrintDocument(null)}
      />
    );
  const { stage, contract, shipment } = order;
  const documents = contract
    ? [
        {
          kind: "Договор",
          number: contract.number,
          date: contract.date,
          amount: order.amount,
        },
        {
          kind: "Счёт",
          number: contract.invoice,
          date: contract.date,
          amount: contract.advance,
        },
      ]
    : [];
  documents.push(...(shipment?.documents || []));
  return (
    <>
      <a href="#orders">← Все заказы</a>
      <section>
        <div className="line">
          <h2>
            Заказ № {order.id} · {order.customer}
          </h2>
          <span className="badge">{stages[stage]}</span>
        </div>
        <p>
          Зарегистрирован {date(order.date)} · {order.warehouse} · Самовывоз{" "}
          {order.author && " · " + employee(order.author_role, order.author)}
        </p>
        {order.planned_pickup && (
          <p>План самовывоза · {date(order.planned_pickup)}</p>
        )}
        <Table
          cols={[
            "Продукция",
            "Количество, шт.",
            "Дефицит, шт.",
            ...(order.items.some((item) => item.unit_price != null)
              ? ["Цена за единицу"]
              : []),
          ]}
          rows={order.items.map((item) => [
            item.code,
            item.quantity,
            order.missing?.[item.code] || "—",
            ...(order.items.some((line) => line.unit_price != null)
              ? [item.unit_price != null ? money(item.unit_price) : "—"]
              : []),
          ])}
        />
        <div className="line">
          {order.amount && <b>Сумма · {money(order.amount)}</b>}
          {order.payments && <b>Получено · {money(order.paid)}</b>}
        </div>
        {contract && (
          <p>
            {contract.signed
              ? "Подписано · " +
                date(contract.signed) +
                " · " +
                employee(contract.signed_by_role, contract.signed_by)
              : "Ожидается подписанный договор"}
          </p>
        )}
        {order.approval && (
          <p>
            Отгрузку разрешил{" "}
            {employee(order.approval.author_role, order.approval.author)} ·{" "}
            {date(order.approval.date)}
          </p>
        )}
        {shipment && (
          <p>
            Комплектация · {employee(shipment.author_role, shipment.author)} ·{" "}
            {date(shipment.date)}{" "}
            {shipment.posted &&
              " / Отгрузка · " +
                employee(shipment.posted_by_role, shipment.posted_by) +
                " · " +
                date(shipment.posted)}
          </p>
        )}
        {documents.length > 0 && (
          <div className="fields">
            {documents.map((document) => (
              <button
                key={document.number}
                className="secondary"
                onClick={() => setPrintDocument(document)}
              >
                {document.kind} {document.number}
              </button>
            ))}
          </div>
        )}
        {shipment?.movements && (
          <Table
            cols={["Расход", "Количество", "Стоимость"]}
            rows={shipment.movements.map((item) => [
              item.product,
              item.quantity,
              money(item.quantity * item.cost),
            ])}
          />
        )}
        {!!order.payments?.length && (
          <Table
            cols={["Выписка", "Дата", "Сумма", "Исполнитель"]}
            rows={order.payments.map((payment) => [
              payment.statement,
              date(payment.date),
              money(payment.amount),
              payment.posted_by
                ? employee(payment.posted_by_role, payment.posted_by)
                : "Черновик",
            ])}
          />
        )}
        {order.payments && (
          <a
            href={`#ledger/order/${order.id}/${ledgerStart}/${order.last_date < ledgerStart ? ledgerStart : order.last_date}`}
          >
            Проводки заказа →
          </a>
        )}
      </section>
      <OrderActions
        order={order}
        user={user}
        run={run}
        day={calendar.working}
      />
      {user.rights.includes("post") &&
        ["reserved", "recognized"].includes(stage) && (
          <PaymentForm key={stage} {...props} />
        )}
    </>
  );
}
