import React, { useState } from "react";
import { Plus, ChevronRight } from "lucide-react";
import { api } from "../api/client";
import { useData, money, date, stages } from "../store/data";
import { Table, Loading, Print } from "../components/ui";

/** Отобразить все заказы отдела или одну выбранную карточку. */
export function Orders(props) {
  const { user, page, id, version } = props;
  const state = useData(["sales-orders/"], version);
  if (!state.data) return <Loading state={state} />;
  const [orders] = state.data;
  const sell = user.rights.includes("sell");
  const order = orders.find((o) => String(o.id) === id);
  if (
    sell &&
    (id === "new" ||
      (order?.stage === "draft" && location.hash.endsWith("/edit")))
  )
    return <Draft {...props} order={order} />;
  if (id)
    return order ? <Card {...props} order={order} /> : <p>Заказ недоступен</p>;
  const clerk = user.rights.includes("ship");
  return (
    <>
      {page === "overview" && (
        <div className="metrics">
          {[
            ["Заказов", orders.length],
            [
              "По договорам",
              money(
                orders.reduce((s, o) => s + (o.contract ? o.amount : 0), 0),
              ),
            ],
            ["Поступило", money(orders.reduce((s, o) => s + o.paid, 0))],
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
          {sell && (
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
            clerk ? "Мест, шт." : "Сумма",
            "Карточка",
          ]}
          rows={orders.map((o) => [
            <a href={"#orders/" + o.id}>№ {o.id}</a>,
            date(o.date),
            o.customer,
            <span className="badge">{stages[o.stage]}</span>,
            clerk
              ? o.items.reduce((s, i) => s + i.quantity, 0)
              : money(o.amount),
            <a href={"#orders/" + o.id}>
              Открыть <ChevronRight size={14} />
            </a>,
          ])}
        />
        {!orders.length && (
          <p>
            {clerk
              ? "Здесь появятся заказы после разрешения бухгалтера."
              : sell
                ? "Создайте первый заказ для проверки наличия продукции."
                : "Заказы появятся после регистрации заявки менеджером."}
          </p>
        )}
      </section>
    </>
  );
}

/** Сохранить состав заказа с количеством по каждой выбранной позиции. */
function Draft({ order, run, version }) {
  const state = useData(
    ["customers/", "warehouses/", "stock-balances/"],
    version,
  );
  const [warehouse, setWarehouse] = useState(order?.warehouse_id);
  if (!state.data) return <Loading state={state} />;
  const [customers, warehouses, stock] = state.data;
  const selected = warehouse || warehouses[0]?.id;
  const rows = stock.filter((r) => r.warehouse === selected);
  /** Передать только ненулевые строки, не рассчитывая цену отдельных изделий. */
  function save(e) {
    e.preventDefault();
    const form = new FormData(e.target);
    const items = rows
      .map(({ product }) => ({
        product,
        quantity: Number(form.get("p" + product)),
      }))
      .filter((i) => i.quantity);
    run(async () => {
      if (!items.length) throw Error("Выберите продукцию");
      const result = await api(
        "sales-orders/" + (order ? order.id + "/" : ""),
        {
          customer: form.get("customer"),
          warehouse: selected,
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
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Склад
            <select
              value={selected}
              onChange={(e) => setWarehouse(+e.target.value)}
            >
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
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
          rows={rows.map((r) => [
            r.code,
            r.available,
            <input
              key={r.product}
              aria-label={r.code}
              name={"p" + r.product}
              type="number"
              min="0"
              defaultValue={
                order
                  ? order.items.find((i) => i.product === r.product)
                      ?.quantity || 0
                  : { ГП1: 1, ГП2: 2 }[r.code] || 0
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

/** Отдельная регистрация выписки, сохранение черновика и проведение оплаты. */
function Payment({ order, run, version, day }) {
  const state = useData(["bank-statements/"], version);
  const [number, setNumber] = useState("");
  const [selected, setSelected] = useState("");
  if (!state.data) return <Loading state={state} />;
  const [docs] = state.data;
  const kind = order.stage === "reserved" ? "advance" : "final";
  const draft = order.payments.find((p) => p.kind === kind);
  /** Сразу выбрать новую выписку в списке оснований. */
  async function register() {
    const doc = await api("bank-statements/", { number, date: day });
    setSelected(doc.id);
    setNumber("");
  }
  return (
    <section>
      <h2>
        {kind === "advance" ? "Аванс" : "Окончательный платёж"} ·{" "}
        {money(order.contract.advance)}
      </h2>
      <div className="fields">
        <label>
          Номер выписки
          <input value={number} onChange={(e) => setNumber(e.target.value)} />
        </label>
        <button
          className="secondary"
          disabled={!number}
          onClick={() => run(register)}
        >
          Добавить выписку
        </button>
      </div>
      <div className="fields">
        <label>
          Основание
          <select
            value={selected || draft?.statement_id || ""}
            onChange={(e) => setSelected(e.target.value)}
          >
            <option value="">Выберите выписку</option>
            {docs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.number} · {date(d.date)}
              </option>
            ))}
          </select>
        </label>
        <button
          disabled={!selected && !draft}
          onClick={() =>
            run(() =>
              api("payments/", {
                order: order.id,
                statement: selected || draft.statement_id,
                kind,
                date: day,
                amount: order.contract.advance,
              }),
            )
          }
        >
          {draft ? "Обновить платёж" : "Сохранить платёж"}
        </button>
        {draft && (
          <button
            disabled={
              (!!selected && +selected !== draft.statement_id) ||
              draft.date !== day
            }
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

/** Вывести печатный экземпляр выбранного документа вместе с составом заказа. */
function Paper({ order, doc, close }) {
  return (
    <section className="paper">
      <div className="line">
        <button className="secondary" onClick={close}>
          Назад
        </button>
        <Print />
      </div>
      <h1>
        {doc.kind} № {doc.number}
      </h1>
      <p>
        от {date(doc.date)} · Заказ № {order.id}
      </p>
      <p>
        Получатель — {order.customer}. Самовывоз · {order.warehouse}.
      </p>
      <Table
        cols={["Продукция", "Количество, шт."]}
        rows={order.items.map((i) => [i.code, i.quantity])}
      />
      {doc.amount && <h2>Сумма · {money(doc.amount)}</h2>}
      {doc.kind === "Договор" && (
        <p>Предоплата 50% до отгрузки. Остаток оплачивается после отгрузки.</p>
      )}
      <p>
        {
          {
            Инструкция:
              "Сверить состав и количество при получении. Предъявить пропуск на выезде.",
            "Пропуск на вывоз":
              "Разрешён вывоз указанных позиций со склада по данному заказу.",
            Сертификат:
              "Учебный образец. Показатели качества и реквизиты органа сертификации в задании не указаны.",
          }[doc.kind]
        }
      </p>
      <p>Передал ____________________ &nbsp; Получил ____________________</p>
    </section>
  );
}

/** Карточка сделки с доступными текущему отделу документами и переходами. */
function Card(props) {
  const { order: o, user, run } = props;
  const [day, setDay] = useState(o.last_date),
    [paper, setPaper] = useState(null);
  if (paper)
    return <Paper order={o} doc={paper} close={() => setPaper(null)} />;
  const { stage, contract: c, shipment: s } = o;
  const sell = user.rights.includes("sell"),
    post = user.rights.includes("post"),
    ship = user.rights.includes("ship");
  const path = "sales-orders/" + o.id + "/";
  const actionable =
    (sell &&
      (["draft", "issued"].includes(stage) ||
        (["reserved", "advanced"].includes(stage) && !c.signed))) ||
    (post && !["approved", "packing", "settled"].includes(stage)) ||
    (ship && ["approved", "packing"].includes(stage));
  const docs = c
    ? [
        { kind: "Договор", number: c.number, date: c.date, amount: o.amount },
        { kind: "Счёт", number: c.invoice, date: c.date, amount: c.advance },
      ]
    : [];
  docs.push(...(s?.documents || []));
  /** Выполнить операцию выбранной датой без автоматического перехода к следующей. */
  function action(label, cmd, url = path + cmd + "/") {
    return (
      <button onClick={() => run(() => api(url, { date: day, order: o.id }))}>
        {label}
      </button>
    );
  }
  return (
    <>
      <a href="#orders">← Все заказы</a>
      <section>
        <div className="line">
          <h2>
            Заказ № {o.id} · {o.customer}
          </h2>
          <span className="badge">{stages[stage]}</span>
        </div>
        <p>
          {date(o.date)} · {o.warehouse} · Самовывоз{" "}
          {o.author && " · " + o.author}
        </p>
        <Table
          cols={["Продукция", "Количество, шт.", "Дефицит, шт."]}
          rows={o.items.map((i) => [
            i.code,
            i.quantity,
            o.missing?.[i.code] || "—",
          ])}
        />
        <div className="line">
          {o.amount && <b>Сумма · {money(o.amount)}</b>}
          {o.payments && <b>Получено · {money(o.paid)}</b>}
        </div>
        {c && (
          <p>
            {c.signed
              ? "Подписано · " + date(c.signed) + " · " + c.signed_by
              : "Ожидается подписанный договор"}
          </p>
        )}
        {o.approval && (
          <p>
            Отгрузку разрешил {o.approval.author} · {date(o.approval.date)}
          </p>
        )}
        {s && (
          <p>
            Комплектация · {s.author} · {date(s.date)}{" "}
            {s.posted &&
              " / Отгрузка · " + s.posted_by + " · " + date(s.posted)}
          </p>
        )}
        {docs.length > 0 && (
          <div className="fields">
            {docs.map((d) => (
              <button
                key={d.number}
                className="secondary"
                onClick={() => setPaper(d)}
              >
                {d.kind} {d.number}
              </button>
            ))}
          </div>
        )}
        {s?.movements && (
          <Table
            cols={["Расход", "Количество", "Стоимость"]}
            rows={s.movements.map((i) => [
              i.product,
              i.quantity,
              money(i.quantity * i.cost),
            ])}
          />
        )}
        {!!o.payments?.length && (
          <Table
            cols={["Выписка", "Дата", "Сумма", "Исполнитель"]}
            rows={o.payments.map((p) => [
              p.statement,
              date(p.date),
              money(p.amount),
              p.posted_by || "Черновик",
            ])}
          />
        )}
        {o.payments && <a href={"#ledger/order/" + o.id}>Проводки заказа →</a>}
      </section>
      {actionable && (
        <section>
          <div className="fields">
            <label>
              Дата операции
              <input
                type="date"
                min={o.last_date}
                value={day}
                onChange={(e) => setDay(e.target.value)}
              />
            </label>
            {sell && (
              <>
                {stage === "draft" && (
                  <>
                    <a href={"#orders/" + o.id + "/edit"}>Изменить</a>
                    {action("Выпустить договор и счёт", "issue-documents")}
                  </>
                )}
                {stage === "issued" && action("Зарезервировать", "reserve")}
                {stage === "reserved" &&
                  !c.signed &&
                  action("Снять резерв", "release")}
                {["reserved", "advanced"].includes(stage) &&
                  !c.signed &&
                  action("Отметить подпись", "sign-contract")}
              </>
            )}
            {post && (
              <>
                {stage === "advanced" &&
                  c.signed &&
                  action("Разрешить отгрузку", "approve-shipment")}
                {stage === "shipped" && action("Учесть продажу", "recognize")}
                {stage === "paid" && action("Провести операцию № 6", "settle")}
                {["draft", "issued"].includes(stage) && (
                  <p>Для аванса требуется резерв.</p>
                )}
                {stage === "reserved" && <p>Для отгрузки требуется аванс.</p>}
              </>
            )}
            {ship && (
              <>
                {stage === "approved" &&
                  action("Подготовить отгрузку", null, "shipments/")}
                {stage === "packing" &&
                  (s.documents.length
                    ? action(
                        "Провести отгрузку",
                        null,
                        "shipments/" + s.id + "/post/",
                      )
                    : action(
                        "Оформить комплект",
                        null,
                        "shipments/" + s.id + "/documents/",
                      ))}
              </>
            )}
          </div>
        </section>
      )}
      {post && ["reserved", "recognized"].includes(stage) && (
        <Payment key={stage} {...props} day={day} />
      )}
    </>
  );
}
