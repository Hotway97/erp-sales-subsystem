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
/** Сформировать форму только из записываемых полей справочника. */
function Editor({ page, edit, run, close }) {
  const names =
    page === "users"
      ? edit.id
        ? ["role", "is_active"]
        : ["username", "password", "role"]
      : fields[page].filter((k) => !edit.id || k !== "code");
  /** Сохранить изменения и закрыть форму только после ответа сервера. */
  function save(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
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
      {names.map((k) => (
        <label key={k}>
          {titles[k]}
          {k === "role" ? (
            <select name={k} defaultValue={edit.role}>
              {Object.entries(roles).map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          ) : k === "is_active" ? (
            <select name={k} defaultValue={String(edit.is_active)}>
              <option value="true">Да</option>
              <option value="false">Нет</option>
            </select>
          ) : (
            <input
              name={k}
              type={k === "password" ? "password" : "text"}
              defaultValue={edit[k]}
              placeholder={k === "kind" ? "А, П или А/П" : ""}
              required={k !== "inn"}
            />
          )}
        </label>
      ))}
      <button>Сохранить</button>
      <button type="button" className="secondary" onClick={close}>
        Отмена
      </button>
    </form>
  );
}
/** Показать справочники, банковские документы и остатки в рамках прав кабинета. */
export function Directory({ page, user, run, version }) {
  const [edit, setEdit] = useState(null);
  const state = useData(
    page === "payments"
      ? ["payments/", "bank-statements/"]
      : [page === "stock" ? "stock-balances/" : page + "/"],
    version,
  );
  if (!state.data) return <Loading state={state} />;
  const [rows, statements] = state.data;
  if (page === "stock") {
    const finance = user.rights.includes("reports");
    return (
      <section>
        <Table
          cols={[
            "Код",
            "Склад",
            "На складе",
            "Резерв",
            "Доступно",
            ...(finance ? ["Себестоимость ед."] : []),
          ]}
          rows={rows.map((r) => [
            r.code,
            r.name,
            r.quantity,
            r.reserved,
            <b>{r.available}</b>,
            ...(finance ? [money(r.cost)] : []),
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
            rows={rows.map((r) => [
              <a href={"#orders/" + r.order}>№ {r.order}</a>,
              r.statement,
              date(r.date),
              r.kind === "advance" ? "Аванс" : "Доплата",
              money(r.amount),
              r.posted ? "Проведён" : "Черновик",
            ])}
          />
          <a href="#orders">Открыть заказ для регистрации платежа →</a>
        </section>
        <section>
          <h2>Банковские выписки</h2>
          <Table
            cols={["Номер", "Дата"]}
            rows={statements.map((s) => [s.number, date(s.date)])}
          />
        </section>
      </>
    );
  const admin = user.rights.includes("edit_catalog");
  const cols = fields[page];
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
        cols={[...cols.map((k) => titles[k]), ...(admin ? ["Действия"] : [])]}
        rows={rows.map((r) => [
          ...cols.map((k) =>
            k === "role"
              ? roles[r.role]
              : k === "is_active"
                ? r.is_active
                  ? "Да"
                  : "Нет"
                : r[k] || "—",
          ),
          ...(admin
            ? [
                page === "users" && r.id === user.id ? (
                  "Вы"
                ) : (
                  <button className="secondary" onClick={() => setEdit(r)}>
                    Изменить
                  </button>
                ),
              ]
            : []),
        ])}
      />
    </section>
  );
}
