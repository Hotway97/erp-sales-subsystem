import React from "react";
import { money, date } from "../store/data";
import { Table, Print } from "./ui";

/** Вывести печатный экземпляр выбранного документа вместе с составом заказа. */
export function PrintDocument({ order, document, close }) {
  return (
    <section className="paper">
      <div className="line">
        <button className="secondary" onClick={close}>
          Назад
        </button>
        <Print />
      </div>
      <h1>
        {document.kind} № {document.number}
      </h1>
      <p>
        от {date(document.date)} · Заказ № {order.id}
      </p>
      <p>
        Получатель — {order.customer}. Самовывоз · {order.warehouse}.
      </p>
      <Table
        cols={[
          "Продукция",
          "Количество, шт.",
          ...(order.items.some((item) => item.unit_price != null)
            ? ["Цена за единицу"]
            : []),
        ]}
        rows={order.items.map((item) => [
          item.code,
          item.quantity,
          ...(order.items.some((line) => line.unit_price != null)
            ? [item.unit_price != null ? money(item.unit_price) : "—"]
            : []),
        ])}
      />
      {document.amount && <h2>Сумма · {money(document.amount)}</h2>}
      {document.kind === "Договор" && (
        <p>Предоплата 50% до отгрузки. Остаток оплачивается после отгрузки.</p>
      )}
      <p>
        {
          {
            Инструкция:
              "Сверить состав и количество при получении. Предъявить пропуск на выезде.",
            "Пропуск на вывоз":
              "Разрешён вывоз указанных позиций со склада по данному заказу.",
            Сертификат:
              "Учебный образец. Показатели качества и реквизиты органа сертификации в задании не указаны.",
          }[document.kind]
        }
      </p>
      <p>Передал ____________________ &nbsp; Получил ____________________</p>
    </section>
  );
}
