import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  LayoutDashboard,
  ClipboardList,
  Package,
  Users,
  Boxes,
  Warehouse,
  BookOpen,
  ChartColumn,
  LogOut,
  Landmark,
  ShieldCheck,
  RefreshCw,
  ArrowRight,
} from "lucide-react";
import { api } from "./api/client";
import { Loading } from "./components/ui";
import { roles, date, useData } from "./store/data";
import { Orders } from "./pages/Orders";
import { Directory } from "./pages/Directory";
import { Reports } from "./pages/Reports";
import "./style.css";

const menu = {
  overview: ["Обзор", LayoutDashboard],
  orders: ["Заказы", ClipboardList],
  stock: ["Остатки", Boxes],
  payments: ["Банк", Landmark],
  ledger: ["Проводки", BookOpen],
  reports: ["Отчётность", ChartColumn],
  users: ["Пользователи", ShieldCheck],
  customers: ["Клиенты", Users],
  products: ["Продукция", Package],
  warehouses: ["Склады", Warehouse],
  accounts: ["План счетов", BookOpen],
};
const orderTitles = {
  warehouse_clerk: "Очередь отгрузок",
  accountant: "Задачи учёта",
};
const pages = {
  overview: Orders,
  orders: Orders,
  reports: Reports,
  ledger: Reports,
};
const starts = { administrator: "users", director: "overview" };
/** Логотип рабочего пространства. */
function Brand() {
  return (
    <strong className="brand">
      <Layers />
      Контур продаж
    </strong>
  );
}
/** Войти без сохранения пароля в хранилище приложения. */
function Login({ run }) {
  /** Передать данные формы в API авторизации. */
  function login(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.target));
    run(async () => {
      const result = await api("auth/login/", body);
      sessionStorage.token = result.token;
      location.reload();
    });
  }
  return (
    <div className="login">
      <form onSubmit={login}>
        <Brand />
        <h1>Вход в кабинет</h1>
        <label>
          Логин
          <input name="username" required autoComplete="username" />
        </label>
        <label>
          Пароль
          <input
            name="password"
            type="password"
            required
            autoComplete="current-password"
          />
        </label>
        <button>
          Войти <ArrowRight size={17} />
        </button>
      </form>
    </div>
  );
}
/** Проверить прямой маршрут и показать стартовую страницу роли. */
function Cabinet({ user, run, version, refresh }) {
  const [route, setRoute] = useState(
    location.hash.slice(1) || location.pathname.slice(1),
  );
  useEffect(() => {
    /** Синхронизировать навигацию с историей вкладки. */
    function change() {
      setRoute(location.hash.slice(1));
    }
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  const calendarState = useData(["calendar/"], version);
  if (!calendarState.data) return <Loading state={calendarState} />;
  const [calendar] = calendarState.data;
  const [page, id] = route.split("/");
  const key = page || starts[user.role] || "orders";
  const allowed = menu[key] && user.rights.includes(key);
  const ordersTitle = orderTitles[user.role] || "Заказы";
  const pageTitle = key === "orders" ? ordersTitle : menu[key]?.[0];
  const Page = pages[key] || Directory;
  /** Завершить сессию на сервере и очистить ключ вкладки. */
  async function logout() {
    await api("auth/logout/", {});
    sessionStorage.removeItem("token");
    location.replace("/");
  }
  return (
    <div className="layout">
      <aside>
        <Brand />
        <nav>
          {Object.entries(menu)
            .filter(([pageKey]) => user.rights.includes(pageKey))
            .map(([pageKey, [name, Icon]]) => (
              <a
                key={pageKey}
                className={pageKey === key ? "active" : ""}
                href={"#" + pageKey}
              >
                <Icon size={18} />
                {pageKey === "orders" ? ordersTitle : name}
              </a>
            ))}
        </nav>
        <footer>
          <b>{roles[user.role]}</b>
          <small>{user.username}</small>
          <button onClick={() => run(logout)}>
            <LogOut size={16} />
            Выйти
          </button>
        </footer>
      </aside>
      <main>
        <header>
          <div>
            <small>ПРОДАЖИ &nbsp; / &nbsp; САМОВЫВОЗ</small>
            <h1>{allowed ? pageTitle : "Доступ запрещён"}</h1>
            {user.rights.includes("orders") && (
              <span>
                {calendar.working > calendar.today
                  ? "Учебная дата операций"
                  : "Рабочая дата"}{" "}
                · {date(calendar.working)}
              </span>
            )}
          </div>
          <button className="secondary" onClick={refresh}>
            <RefreshCw size={16} />
            Обновить
          </button>
        </header>
        {allowed ? (
          <Page
            key={route}
            calendar={calendar}
            page={key}
            id={id}
            user={user}
            run={run}
            version={version}
          />
        ) : (
          <p>Для вашей роли этот раздел закрыт.</p>
        )}
      </main>
    </div>
  );
}
/** Управлять сессией, общими ошибками и обновлением после команд. */
function App() {
  const [user, setUser] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [version, setVersion] = useState(0);
  /** Обновить данные открытого раздела. */
  function refresh() {
    setVersion((currentVersion) => currentVersion + 1);
    setError("");
  }
  /** Не отправлять повторную команду до завершения текущей. */
  async function run(action) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
      refresh();
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (sessionStorage.token) run(async () => setUser(await api("auth/me/")));
  }, []);
  return (
    <>
      {error && (
        <button role="alert" onClick={() => setError("")}>
          {error} ×
        </button>
      )}
      <div inert={busy}>
        {user ? (
          <Cabinet {...{ user, version, run, refresh }} />
        ) : sessionStorage.token ? (
          <p>Открытие кабинета…</p>
        ) : (
          <Login run={run} />
        )}
      </div>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
