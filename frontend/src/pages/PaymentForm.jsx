import React, { useState } from "react";
import { api } from "../api/client";
import { useData, money, date } from "../store/data";
import { Loading } from "../components/ui";

/** Отдельная регистрация выписки, сохранение черновика и проведение оплаты. */
export function PaymentForm({ order, run, version, calendar }) {
  const state = useData(["bank-statements/"], version);
  const [statementDate, setStatementDate] = useState(calendar.working);
  const [statementNumber, setStatementNumber] = useState("");
  const [selectedStatementId, setSelectedStatementId] = useState("");
  if (!state.data) return <Loading state={state} />;
  const [statements] = state.data;
  const kind = order.stage === "reserved" ? "advance" : "final";
  const draft = order.payments.find((payment) => payment.kind === kind);
  const earliest =
    order.last_date > calendar.opening ? order.last_date : calendar.opening;
  const eligible = statements.filter(
    (s) => s.date >= earliest && s.date <= calendar.working,
  );
  const statementId = selectedStatementId || draft?.statement_id;
  const day = eligible.find((s) => s.id === Number(statementId))?.date;
  const draftChanged =
    draft && (Number(statementId) !== draft.statement_id || draft.date !== day);

  /** Сохранить сумму по условиям договора без проведения платежа. */
  function savePayment() {
    return api("payments/", {
      order: order.id,
      statement: statementId,
      kind,
      date: day,
      amount:
        kind === "advance"
          ? order.contract.advance
          : order.amount - order.contract.advance,
    });
  }

  /** Сразу выбрать новую выписку в списке оснований. */
  async function register() {
    const newStatement = await api("bank-statements/", {
      number: statementNumber,
      date: statementDate,
    });
    setSelectedStatementId(newStatement.id);
    setStatementNumber("");
  }
  return (
    <section>
      <h2>
        {kind === "advance" ? "Аванс" : "Окончательный платёж"} ·{" "}
        {money(
          kind === "advance"
            ? order.contract.advance
            : order.amount - order.contract.advance,
        )}
      </h2>
      <div className="fields">
        <label>
          Дата выписки
          <input
            type="date"
            min={earliest}
            max={calendar.working}
            value={statementDate}
            onChange={(event) => setStatementDate(event.target.value)}
          />
        </label>
        <label>
          Номер выписки
          <input
            value={statementNumber}
            onChange={(event) => setStatementNumber(event.target.value)}
          />
        </label>
        <button
          className="secondary"
          disabled={
            !statementNumber.trim() ||
            !statementDate ||
            statementDate < earliest ||
            statementDate > calendar.working
          }
          onClick={() => run(register)}
        >
          Добавить выписку
        </button>
      </div>
      <div className="fields">
        <label>
          Основание
          <select
            value={statementId || ""}
            onChange={(event) => setSelectedStatementId(event.target.value)}
          >
            <option value="">Выберите выписку</option>
            {eligible.map((statement) => (
              <option key={statement.id} value={statement.id}>
                {statement.number} · {date(statement.date)}
              </option>
            ))}
          </select>
        </label>
        <button disabled={!day} onClick={() => run(savePayment)}>
          {draft ? "Обновить платёж" : "Сохранить платёж"}
        </button>
        {draft && (
          <button
            disabled={draftChanged || !day}
            onClick={() =>
              run(() => api("payments/" + draft.id + "/post/", {}))
            }
          >
            Провести платёж
          </button>
        )}
      </div>
    </section>
  );
}
