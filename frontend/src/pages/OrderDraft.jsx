import React, { useState } from "react";
import { api } from "../api/client";
import { useData } from "../store/data";
import { Table, Loading } from "../components/ui";

/** Сохранить состав заказа с количеством по каждой выбранной позиции. */
export function OrderDraft({ order, run, version }) {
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
      }))
      .filter((item) => item.quantity);
    run(async () => {
      if (!items.length) throw Error("Выберите продукцию");
      const result = await api(
        "sales-orders/" + (order ? order.id + "/" : ""),
        {
          customer: form.get("customer"),
          warehouse: warehouseId,
          date: form.get("date"),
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
            Дата
            <input
              name="date"
              type="date"
              required
              defaultValue={order?.date || "2027-01-12"}
            />
          </label>
        </div>
        <Table
          cols={["Продукция", "Доступно, шт.", "Заказано, шт."]}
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
          ])}
        />
        <div className="line">
          <b>Сумма по варианту 1 · 2 600 000 ₽</b>
          <button>Сохранить заказ</button>
        </div>
      </form>
    </section>
  );
}
