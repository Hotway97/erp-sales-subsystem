import React, { useState } from "react";
import { api } from "../api/client";
import { useData, date } from "../store/data";
import { Table, Loading } from "../components/ui";

/** Сохранить состав заказа с количеством по каждой выбранной позиции. */
export function OrderDraft({ order, run, version, calendar }) {
  const state = useData(
    ["customers/", "warehouses/", "stock-balances/"],
    version,
  );
  const [warehouse, setWarehouse] = useState(order?.warehouse_id);
  if (!state.data) return <Loading state={state} />;
  const [customers, warehouses, stock] = state.data;
  const warehouseId = warehouse || warehouses[0]?.id;
  const rows = stock.filter((stockItem) => stockItem.warehouse === warehouseId);
  /** Передать только ненулевые строки, не рассчитывая цену отдельных изделий. */
  function save(event) {
    event.preventDefault();
    const form = new FormData(event.target);
    const items = rows
      .map(({ product }) => ({
        product,
        quantity: Number(form.get("product-" + product)),
        unit_price: Number(form.get("price-" + product)),
      }))
      .filter((item) => item.quantity);
    run(async () => {
      if (!items.length) throw Error("Выберите продукцию");
      const result = await api(
        "sales-orders/" + (order ? order.id + "/" : ""),
        {
          customer: form.get("customer"),
          warehouse: warehouseId,
          planned_pickup: form.get("planned_pickup") || null,
          items,
        },
        order ? "PUT" : "POST",
      );
      location.hash = "orders/" + result.id;
    });
  }
  return (
    <section>
      <h2>{order ? "Изменить заказ" : "Новый заказ"}</h2>
      <form onSubmit={save}>
        <div className="fields">
          <label>
            Клиент
            <select name="customer" defaultValue={order?.customer_id}>
              {customers.map((customer) => (
                <option key={customer.id} value={customer.id}>
                  {customer.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Склад
            <select
              value={warehouseId}
              onChange={(event) => setWarehouse(Number(event.target.value))}
            >
              {warehouses.map((warehouseOption) => (
                <option key={warehouseOption.id} value={warehouseOption.id}>
                  {warehouseOption.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            План самовывоза
            <input
              name="planned_pickup"
              type="date"
              min={calendar.working}
              defaultValue={order?.planned_pickup || ""}
            />
          </label>
        </div>
        <p>
          Дата регистрации · {date(order?.date || calendar.today)}. План
          самовывоза можно оставить пустым.
        </p>
        <Table
          cols={[
            "Продукция",
            "Доступно, шт.",
            "Заказано, шт.",
            "Цена за единицу, ₽",
          ]}
          rows={rows.map((stockItem) => [
            stockItem.code,
            stockItem.available,
            <input
              key={stockItem.product}
              aria-label={stockItem.code}
              name={"product-" + stockItem.product}
              type="number"
              min="0"
              defaultValue={
                order
                  ? order.items.find(
                      (item) => item.product === stockItem.product,
                    )?.quantity || 0
                  : { ГП1: 1, ГП2: 2 }[stockItem.code] || 0
              }
            />,
            <input
              key={"price-" + stockItem.product}
              aria-label={"Цена " + stockItem.code}
              name={"price-" + stockItem.product}
              type="number"
              min="1"
              placeholder="Цена, ₽"
              defaultValue={
                order?.items.find((item) => item.product === stockItem.product)
                  ?.unit_price || ""
              }
            />,
          ])}
        />
        <div className="line">
          <b>Укажите цену для каждой выбранной позиции</b>
          <button>Сохранить заказ</button>
        </div>
      </form>
    </section>
  );
}
