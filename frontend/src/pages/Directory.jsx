import React, { useState } from "react";
import { Table, Loading } from "../components/ui";
import { money, date, useData, roles } from "../store/data";
import { api } from "../api/client";
const fields = {
  customers: ["code", "name", "inn"],
  products: ["code", "name", "unit"],
  warehouses: ["code", "name"],
  accounts: ["code", "name", "kind"],
  users: ["username", "role", "is_active"],
};
const titles = {
  code: "Код",
  name: "Наименование",
  inn: "ИНН",
  unit: "Ед. изм.",
  kind: "Тип счёта",
  username: "Логин",
  role: "Роль",
  is_active: "Активен",
  password: "Пароль",
};
/** Отобразить данные справочника в пользовательском формате. */
function displayValue(record, field) {
  if (field === "role") return roles[record.role];
  if (field === "is_active") return record.is_active ? "Да" : "Нет";
  return record[field] || "—";
}

/** Ограничить набор полей при редактировании существующей записи. */
function editableFields(page, record) {
  if (page === "users") {
    return record.id ? ["role", "is_active"] : ["username", "password", "role"];
  }
  return fields[page].filter((field) => !record.id || field !== "code");
}

/** Выбрать элемент ввода по типу поля. */
function EditorField({ field, record }) {
  if (field === "role")
    return (
      <select name={field} defaultValue={record.role}>
        {Object.entries(roles).map(([roleName, label]) => (
          <option key={roleName} value={roleName}>
            {label}
          </option>
        ))}
      </select>
    );
  if (field === "is_active")
    return (
      <select name={field} defaultValue={String(record.is_active)}>
        <option value="true">Да</option>
        <option value="false">Нет</option>
      </select>
    );
  if (field === "kind")
    return (
      <select name={field} defaultValue={record.kind}>
        <option>А</option>
        <option>П</option>
        <option>А/П</option>
      </select>
    );
  return (
    <input
      name={field}
      type={field === "password" ? "password" : "text"}
      defaultValue={record[field]}
      required={field !== "inn"}
    />
  );
}

/** Сформировать форму только из записываемых полей справочника. */
function Editor({ page, edit, run, close }) {
  const names = editableFields(page, edit);
  /** Сохранить изменения и закрыть форму только после ответа сервера. */
  function save(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.target));
    run(async () => {
      await api(
        page + "/" + (edit.id ? edit.id + "/" : ""),
        body,
        edit.id ? "PATCH" : "POST",
      );
      close();
    });
  }
  return (
    <form className="fields" onSubmit={save}>
      {names.map((field) => (
        <label key={field}>
          {titles[field]}
          <EditorField field={field} record={edit} />
        </label>
      ))}
      <button>Сохранить</button>
      <button type="button" className="secondary" onClick={close}>
        Отмена
      </button>
    </form>
  );
}
/** Провести поступление готовой продукции из производства. */
function ReceiptForm({ products, warehouses, run, day }) {
  function save(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    values.date = day;
    if (!values.cost) delete values.cost;
    run(async () => {
      await api("production-receipts/", values);
      form.reset();
    });
  }
  return (
    <form className="fields" onSubmit={save}>
      <label>
        Продукция
        <select name="product" required>
          {products.map((p) => (
            <option key={p.id} value={p.id}>
              {p.code} · {p.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Склад
        <select name="warehouse" required>
          {warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Количество
        <input name="quantity" type="number" min="1" required />
      </label>
      <label>
        Себестоимость единицы, ₽
        <input name="cost" type="number" min="1" />
      </label>
      <button>Провести поступление</button>
      <p>
        Поступление из производства: Дт 43 Кт 20. Для существующего остатка
        себестоимость можно не указывать; для новой позиции она обязательна.
      </p>
    </form>
  );
}
/** Показать справочники, банковские документы и остатки в рамках прав кабинета. */
export function Directory({ page, user, run, version, calendar }) {
  const [edit, setEdit] = useState(null);
  const paths = {
    payments: ["payments/", "bank-statements/"],
    stock: [
      "stock-balances/",
      "production-receipts/",
      "products/",
      "warehouses/",
    ],
  };
  const state = useData(paths[page] || [page + "/"], version);
  if (!state.data) return <Loading state={state} />;
  const [rows, statements] = state.data;
  if (page === "stock") {
    const finance = user.rights.includes("reports");
    return (
      <section>
        {user.rights.includes("ship") && (
          <ReceiptForm
            day={calendar.working}
            products={state.data[2]}
            warehouses={state.data[3]}
            run={run}
          />
        )}
        <Table
          cols={[
            "Код",
            "Склад",
            "На складе",
            "Резерв",
            "Доступно",
            ...(finance ? ["Себестоимость ед."] : []),
          ]}
          rows={rows.map((record) => [
            record.code,
            record.name,
            record.quantity,
            record.reserved,
            <b>{record.available}</b>,
            ...(finance ? [money(record.cost)] : []),
          ])}
        />
        <h2>Поступления из производства</h2>
        <Table
          cols={["№", "Дата", "Продукция", "Склад", "Количество"]}
          rows={statements.map((receipt) => [
            receipt.id,
            date(receipt.date),
            receipt.product,
            receipt.warehouse,
            receipt.quantity,
          ])}
        />
      </section>
    );
  }
  if (page === "payments")
    return (
      <>
        <section>
          <h2>Платежи по заказам</h2>
          <Table
            cols={["Заказ", "Выписка", "Дата", "Вид", "Сумма", "Состояние"]}
            rows={rows.map((record) => [
              <a href={"#orders/" + record.order}>№ {record.order}</a>,
              record.statement,
              date(record.date),
              record.kind === "advance" ? "Аванс" : "Доплата",
              money(record.amount),
              record.posted ? "Проведён" : "Черновик",
            ])}
          />
          {user.rights.includes("post") && (
            <a href="#orders">Открыть заказ для регистрации платежа →</a>
          )}
        </section>
        <section>
          <h2>Банковские выписки</h2>
          <Table
            cols={["Номер", "Дата"]}
            rows={statements.map((statement) => [
              statement.number,
              date(statement.date),
            ])}
          />
        </section>
      </>
    );
  const admin = user.rights.includes("edit_catalog");
  const cols = fields[page];

  /** Администратор меняет роль и активность только других пользователей. */
  function tableRow(record) {
    const cells = cols.map((field) => displayValue(record, field));
    if (!admin) return cells;
    if (page === "users" && record.id === user.id) return [...cells, "Вы"];
    return [
      ...cells,
      <button className="secondary" onClick={() => setEdit(record)}>
        Изменить
      </button>,
    ];
  }

  return (
    <section>
      {admin &&
        (edit ? (
          <Editor
            key={edit.id || 0}
            {...{ page, edit, run }}
            close={() => setEdit(null)}
          />
        ) : (
          <button onClick={() => setEdit({})}>Добавить</button>
        ))}
      <Table
        cols={[
          ...cols.map((field) => titles[field]),
          ...(admin ? ["Действия"] : []),
        ]}
        rows={rows.map(tableRow)}
      />
    </section>
  );
}
