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
import { roles } from "./store/data";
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
  function login(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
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
  const [page, id] = route.split("/");
  const key = page || starts[user.role] || "orders";
  const allowed = menu[key] && user.rights.includes(key);
  const title =
    user.role === "warehouse_clerk"
      ? "Очередь отгрузок"
      : user.role === "accountant"
        ? "Задачи учёта"
        : "Заказы";
  const Page = ["overview", "orders"].includes(key)
    ? Orders
    : ["reports", "ledger"].includes(key)
      ? Reports
      : Directory;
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
            .filter(([k]) => user.rights.includes(k))
            .map(([k, [name, Icon]]) => (
              <a key={k} className={k === key ? "active" : ""} href={"#" + k}>
                <Icon size={18} />
                {k === "orders" ? title : name}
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
            <h1>
              {allowed
                ? key === "orders"
                  ? title
                  : menu[key][0]
                : "Доступ запрещён"}
            </h1>
          </div>
          <button className="secondary" onClick={refresh}>
            <RefreshCw size={16} />
            Обновить
          </button>
        </header>
        {allowed ? (
          <Page
            key={route}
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
    setVersion((v) => v + 1);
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
    } catch (e) {
      setError(e.message);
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
