import React from "react";
import { Printer } from "lucide-react";
/** Единая таблица для документов и регистров. */
export function Table({ cols, rows }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {cols.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td colSpan={cols.length}>Записей пока нет</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
/** Показать ошибку или индикатор до получения данных. */
export function Loading({ state }) {
  return <p role="status">{state.error || "Загрузка…"}</p>;
}
/** Напечатать текущий отчёт или один документ. */
export function Print() {
  return (
    <button className="secondary" onClick={() => window.print()}>
      <Printer size={16} />
      Печать
    </button>
  );
}
