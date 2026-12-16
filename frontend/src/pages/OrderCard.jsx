import React, { useState } from "react";
import { money, date, stages } from "../store/data";
import { Table } from "../components/ui";
import { PrintDocument } from "../components/PrintDocument";
import { PaymentForm } from "./PaymentForm";
import { OrderActions } from "./OrderActions";

/** Карточка сделки с доступными текущему отделу документами и переходами. */
export function OrderCard(props) {
  const { order, user, run } = props;
  const [day, setDay] = useState(order.last_date),
    [printDocument, setPrintDocument] = useState(null);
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
          {date(order.date)} · {order.warehouse} · Самовывоз{" "}
          {order.author && " · " + order.author}
        </p>
        <Table
          cols={["Продукция", "Количество, шт.", "Дефицит, шт."]}
          rows={order.items.map((item) => [
            item.code,
            item.quantity,
            order.missing?.[item.code] || "—",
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
                contract.signed_by
              : "Ожидается подписанный договор"}
          </p>
        )}
        {order.approval && (
          <p>
            Отгрузку разрешил {order.approval.author} ·{" "}
            {date(order.approval.date)}
          </p>
        )}
        {shipment && (
          <p>
            Комплектация · {shipment.author} · {date(shipment.date)}{" "}
            {shipment.posted &&
              " / Отгрузка · " +
                shipment.posted_by +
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
              payment.posted_by || "Черновик",
            ])}
          />
        )}
        {order.payments && (
          <a
            href={`#ledger/order/${order.id}/${order.date}/${order.last_date}`}
          >
            Проводки заказа →
          </a>
        )}
      </section>
      <OrderActions
        order={order}
        user={user}
        run={run}
        day={day}
        setDay={setDay}
      />
      {user.rights.includes("post") &&
        ["reserved", "recognized"].includes(stage) && (
          <PaymentForm key={stage} {...props} day={day} />
        )}
    </>
  );
}
