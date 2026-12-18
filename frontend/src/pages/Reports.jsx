import React, { useState } from "react";
import { Table, Loading, Print } from "../components/ui";
import { useData, date, money, employee } from "../store/data";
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
      rows={rows.map((row) => [
        row.step ?? "—",
        date(row.date),
        row.order ? <a href={"#orders/" + row.order}>№ {row.order}</a> : "—",
        row.source,
        row.debit,
        row.credit,
        money(row.amount),
        employee(row.author_role, row.author),
      ])}
    />
  );
}
/** Раскрывать обороты выбранного счёта за тот же период. */
function Statement({ rows, start, end }) {
  const totals = keys.map((column) =>
    rows.reduce((total, row) => total + row[column], 0).toLocaleString("ru-RU"),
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
        ...rows.map((row) => [
          <a href={["#ledger", "account", row.code, start, end].join("/")}>
            {row.code}
          </a>,
          row.name,
          ...keys.map((column) =>
            row[column] ? row[column].toLocaleString("ru-RU") : "—",
          ),
        ]),
        ["Итого", "", ...totals],
      ]}
    />
  );
}
const balanceCodes = [
  "1150",
  "1210",
  "1230",
  "1250",
  "1600",
  "1310",
  "1370",
  "1520",
  "1700",
];
const incomeCodes = ["2110", "2120", "2100", "2200", "2300", "2400"];

/** Выбрать форму и сохранить порядок строк из контрольного расчёта. */
function ReportTable({ kind, rows, start, end }) {
  if (kind === "entries") return <Journal rows={rows} />;
  if (kind === "osv") return <Statement rows={rows} start={start} end={end} />;
  const codes = kind === "balance" ? balanceCodes : incomeCodes;
  return (
    <Table
      cols={["Код", "Показатель", "Сумма"]}
      rows={codes.map((code) => [code, labels[code], money(rows[code])])}
    />
  );
}

/** Указать источник расшифровки журнала в заголовке. */
function reportTitle(kind, filter, value) {
  if (kind === "osv") return "Оборотно-сальдовая ведомость";
  if (kind !== "entries") return forms[kind];
  if (filter === "account") return "Счёт " + value;
  if (filter === "order") return "Заказ № " + value;
  return "Журнал проводок";
}

/** Выбрать период и запросить рассчитанные сервером показатели. */
export function Reports({ page, id, version, calendar }) {
  const ledger = page === "ledger";
  const [, , raw, from, to] = location.hash.split("/");
  const value = new URLSearchParams("code=" + raw).get("code");
  const [start, setStart] = useState(from || calendar.opening),
    [end, setEnd] = useState(to || calendar.working);
  const reportKind = Object.hasOwn(forms, id) ? id : "osv";
  const kind = ledger ? "entries" : reportKind;
  const parameters = new URLSearchParams({ end });
  if (kind !== "balance") parameters.set("start", start);
  if (ledger && ["account", "order"].includes(id)) parameters.set(id, value);
  const path = ledger ? "accounting/entries/" : `reports/${kind}/`;
  const state = useData([path + "?" + parameters.toString()], version);
  const rows = state.data?.[0];
  return (
    <>
      {!ledger && (
        <div className="tabs">
          {Object.entries(forms).map(([column, label]) => (
            <a
              key={column}
              className={kind === column ? "chosen" : ""}
              href={"#reports/" + column}
            >
              {label}
            </a>
          ))}
        </div>
      )}
      <section>
        <div className="line">
          <h2>{reportTitle(kind, id, value)}</h2>
          <Print />
        </div>
        <div className="fields">
          {kind !== "balance" && (
            <label>
              С
              <input
                type="date"
                min={calendar.opening}
                max={end}
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            </label>
          )}
          <label>
            {kind === "balance" ? "На дату" : "По"}
            <input
              type="date"
              min={kind === "balance" ? calendar.opening : start}
              value={end}
              onChange={(event) => setEnd(event.target.value)}
            />
          </label>
          {calendar.working.slice(0, 7) > calendar.opening.slice(0, 7) &&
            !id?.match(/^(order|account)$/) && (
              <button
                className="secondary"
                onClick={() => {
                  setStart(calendar.working.slice(0, 7) + "-01");
                  setEnd(calendar.working);
                }}
              >
                Текущий месяц
              </button>
            )}
          <p>Суммы в рублях</p>
        </div>
        {rows ? (
          <ReportTable kind={kind} rows={rows} start={start} end={end} />
        ) : (
          <Loading state={state} />
        )}
      </section>
    </>
  );
}
