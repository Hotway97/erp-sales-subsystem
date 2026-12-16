import React, { useState } from "react";
import { Table, Loading, Print } from "../components/ui";
import { useData, date, money } from "../store/data";
const forms = {
  osv: "ОСВ",
  balance: "Бухгалтерский баланс",
  "p-and-l": "Финансовые результаты",
};
const labels = {
  1150: "Основные средства",
  1210: "Запасы",
  1230: "Дебиторская задолженность",
  1250: "Денежные средства",
  1600: "Баланс · актив",
  1310: "Уставный капитал",
  1370: "Нераспределённая прибыль",
  1520: "Кредиторская задолженность",
  1700: "Баланс · пассив",
  2110: "Выручка",
  2120: "Себестоимость продаж",
  2100: "Валовая прибыль",
  2200: "Прибыль от продаж",
  2300: "Прибыль до налогообложения",
  2400: "Чистая прибыль",
};
const keys = [
  "opening_dt",
  "opening_kt",
  "dt",
  "kt",
  "closing_dt",
  "closing_kt",
];
/** Отобразить регистр и ссылку на его документ-основание. */
function Journal({ rows }) {
  return (
    <Table
      cols={["№", "Дата", "Заказ", "Основание", "Дт", "Кт", "Сумма", "Автор"]}
      rows={rows.map((r) => [
        r.step,
        date(r.date),
        <a href={"#orders/" + r.order}>№ {r.order}</a>,
        r.source,
        r.debit,
        r.credit,
        money(r.amount),
        r.author,
      ])}
    />
  );
}
/** Раскрывать обороты выбранного счёта за тот же период. */
function Statement({ rows, start, end }) {
  const totals = keys.map((k) =>
    rows.reduce((s, r) => s + r[k], 0).toLocaleString("ru-RU"),
  );
  return (
    <Table
      cols={[
        "Счёт",
        "Наименование",
        "Нач. Дт",
        "Нач. Кт",
        "Оборот Дт",
        "Оборот Кт",
        "Кон. Дт",
        "Кон. Кт",
      ]}
      rows={[
        ...rows.map((r) => [
          <a href={["#ledger", "account", r.code, start, end].join("/")}>
            {r.code}
          </a>,
          r.name,
          ...keys.map((k) => (r[k] ? r[k].toLocaleString("ru-RU") : "—")),
        ]),
        ["Итого", "", ...totals],
      ]}
    />
  );
}
/** Выбрать период и запросить рассчитанные сервером показатели. */
export function Reports({ page, id, version }) {
  const ledger = page === "ledger";
  const [, , raw, from, to] = location.hash.split("/");
  const value = new URLSearchParams("code=" + raw).get("code");
  const [start, setStart] = useState(from || "2027-01-01"),
    [end, setEnd] = useState(to || "2027-01-31");
  const kind = ledger ? "entries" : Object.hasOwn(forms, id) ? id : "osv";
  const filter =
    ledger && ["account", "order"].includes(id)
      ? "&" + id + "=" + encodeURIComponent(value)
      : "";
  const state = useData(
    [
      (ledger ? "accounting/" : "reports/") +
        kind +
        "/?start=" +
        (kind === "balance" ? "2027-01-01" : start) +
        "&end=" +
        end +
        filter,
    ],
    version,
  );
  const rows = state.data?.[0];
  return (
    <>
      {!ledger && (
        <div className="tabs">
          {Object.entries(forms).map(([k, label]) => (
            <a
              key={k}
              className={kind === k ? "chosen" : ""}
              href={"#reports/" + k}
            >
              {label}
            </a>
          ))}
        </div>
      )}
      <section>
        <div className="line">
          <h2>
            {ledger
              ? filter
                ? (id === "order" ? "Заказ № " : "Счёт ") + value
                : "Журнал проводок"
              : kind === "osv"
                ? "Оборотно-сальдовая ведомость"
                : forms[kind]}
          </h2>
          <Print />
        </div>
        <div className="fields">
          {kind !== "balance" && (
            <label>
              С
              <input
                type="date"
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
          )}
          <label>
            {kind === "balance" ? "На дату" : "По"}
            <input
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <p>Суммы в рублях</p>
        </div>
        {!rows ? (
          <Loading state={state} />
        ) : ledger ? (
          <Journal rows={rows} />
        ) : kind === "osv" ? (
          <Statement {...{ rows, start, end }} />
        ) : (
          <Table
            cols={["Код", "Показатель", "Сумма"]}
            rows={(kind === "balance"
              ? [
                  "1150",
                  "1210",
                  "1230",
                  "1250",
                  "1600",
                  "1310",
                  "1370",
                  "1520",
                  "1700",
                ]
              : ["2110", "2120", "2100", "2200", "2300", "2400"]
            ).map((k) => [k, labels[k], money(rows[k])])}
          />
        )}
      </section>
    </>
  );
}
