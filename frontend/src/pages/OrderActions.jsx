import React from "react";
import { api } from "../api/client";
import { date } from "../store/data";

/** Выбрать действия менеджера по этапу заказа и подписи покупателя. */
function salesActions(order, command) {
  switch (order.stage) {
    case "draft":
      return (
        <>
          <a className="primary secondary" href={`#orders/${order.id}/edit`}>
            Изменить заказ
          </a>
          {command("Выпустить договор и счёт", "issue-documents")}
        </>
      );
    case "issued":
      return command("Зарезервировать", "reserve");
    case "reserved":
    case "advanced":
      if (order.contract.signed) return null;
      return (
        <>
          {order.stage === "reserved" && command("Снять резерв", "release")}
          {command("Отметить подпись", "sign-contract")}
        </>
      );
    default:
      return null;
  }
}

/** Показать бухгалтеру следующее действие или недостающее условие. */
function accountingActions(order, command) {
  switch (order.stage) {
    case "draft":
    case "issued":
      return <p>Для аванса требуется резерв.</p>;
    case "reserved":
      return <p>Для отгрузки требуется аванс.</p>;
    case "advanced":
      if (!order.contract.signed)
        return (
          <p>
            Подпись не отмечена: менеджер должен нажать «Отметить подпись» в
            карточке заказа.
          </p>
        );
      return command("Разрешить отгрузку", "approve-shipment");
    case "shipped":
      return command("Учесть продажу", "recognize");
    case "recognized":
      return null;
    case "paid":
      return command("Провести операцию № 6", "settle");
    default:
      return null;
  }
}

/** Провести отгрузку можно после комплектации и выпуска документов. */
function warehouseActions(order, button) {
  if (order.stage === "approved")
    return button("Подготовить отгрузку", "shipments/");
  if (order.stage !== "packing") return null;
  const shipmentPath = `shipments/${order.shipment.id}/`;
  if (!order.shipment.documents.length) {
    return button("Оформить комплект", shipmentPath + "documents/");
  }
  return button("Провести отгрузку", shipmentPath + "post/");
}

/** Показать команды текущего отдела с общей датой проведения. */
export function OrderActions({ order, user, run, day }) {
  const invalidDate = day < order.last_date;
  /** Отправить одну операцию через API при нажатии на кнопку. */
  function button(label, path) {
    return (
      <button
        disabled={invalidDate}
        onClick={() => run(() => api(path, { date: day, order: order.id }))}
      >
        {label}
      </button>
    );
  }

  /** Сформировать путь команды, относящейся к заказу. */
  function orderCommand(label, action) {
    return button(label, `sales-orders/${order.id}/${action}/`);
  }

  let actions = null;
  if (user.rights.includes("sell")) actions = salesActions(order, orderCommand);
  if (user.rights.includes("post"))
    actions = accountingActions(order, orderCommand);
  if (user.rights.includes("ship")) actions = warehouseActions(order, button);
  if (!actions) return null;

  return (
    <section>
      <div className="fields">{actions}</div>
      {invalidDate && (
        <p role="status">
          Следующая операция доступна с {date(order.last_date)}.
        </p>
      )}
    </section>
  );
}
