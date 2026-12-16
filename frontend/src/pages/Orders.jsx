import React from "react";
import { Plus, ChevronRight } from "lucide-react";
import { useData, money, date, stages } from "../store/data";
import { Table, Loading } from "../components/ui";
import { OrderDraft } from "./OrderDraft";
import { OrderCard } from "./OrderCard";

/** Отдельно загрузить список заказов или карточку по номеру из адреса. */
export function Orders(props) {
  if (props.id === "new" && props.user.rights.includes("sell")) {
    return <OrderDraft {...props} />;
  }
  if (props.id && !/^\d+$/.test(props.id)) return <p>Заказ недоступен</p>;
  return <SavedOrders {...props} />;
}

/** Показать редактор только для черновика, доступного менеджеру. */
function SavedOrders(props) {
  const { user, page, id, version } = props;
  const path = id ? `sales-orders/${id}/` : "sales-orders/";
  const state = useData([path], version);
  if (!state.data) return <Loading state={state} />;
  const [result] = state.data;
  const canSell = user.rights.includes("sell");
  if (id) {
    if (
      canSell &&
      result.stage === "draft" &&
      location.hash.endsWith("/edit")
    ) {
      return <OrderDraft {...props} order={result} />;
    }
    // После перехода другого отдела новая дата становится начальной для формы.
    return <OrderCard key={result.last_date} {...props} order={result} />;
  }
  const orders = result;
  const isWarehouse = user.rights.includes("ship");
  let emptyMessage = "Заказы появятся после регистрации заявки менеджером.";
  if (isWarehouse)
    emptyMessage = "Здесь появятся заказы после разрешения бухгалтера.";
  if (canSell)
    emptyMessage = "Создайте первый заказ для проверки наличия продукции.";

  return (
    <>
      {page === "overview" && (
        <div className="metrics">
          {[
            ["Заказов", orders.length],
            [
              "По договорам",
              money(
                orders.reduce(
                  (total, order) => total + (order.contract ? order.amount : 0),
                  0,
                ),
              ),
            ],
            [
              "Поступило",
              money(orders.reduce((total, order) => total + order.paid, 0)),
            ],
          ].map(([label, value]) => (
            <article key={label}>
              {label}
              <strong>{value}</strong>
            </article>
          ))}
        </div>
      )}
      <section>
        <div className="line">
          <h2>
            Заказы продаж <small> · {orders.length}</small>
          </h2>
          {canSell && (
            <a className="primary" href="#orders/new">
              <Plus size={16} />
              Новый заказ
            </a>
          )}
        </div>
        <Table
          cols={[
            "Номер",
            "Дата",
            "Клиент",
            "Состояние",
            isWarehouse ? "Мест, шт." : "Сумма",
            "Карточка",
          ]}
          rows={orders.map((order) => [
            <a href={"#orders/" + order.id}>№ {order.id}</a>,
            date(order.date),
            order.customer,
            <span className="badge">{stages[order.stage]}</span>,
            isWarehouse
              ? order.items.reduce((total, item) => total + item.quantity, 0)
              : money(order.amount),
            <a href={"#orders/" + order.id}>
              Открыть <ChevronRight size={14} />
            </a>,
          ])}
        />
        {!orders.length && <p>{emptyMessage}</p>}
      </section>
    </>
  );
}
