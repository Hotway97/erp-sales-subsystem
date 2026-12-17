import { useEffect, useState } from "react";
import { api } from "../api/client";
export const roles = {
  sales_manager: "Менеджер",
  warehouse_clerk: "Кладовщик",
  accountant: "Бухгалтер",
  director: "Директор",
  administrator: "Администратор",
};
/** Показать должность, сохраняя логин для пользователя без назначенной роли. */
export function employee(role, username) {
  return roles[role] || username;
}
export const stages = {
  draft: "Черновик",
  issued: "Документы выпущены",
  reserved: "В резерве",
  advanced: "Аванс получен",
  approved: "Отгрузка разрешена",
  packing: "Комплектация",
  shipped: "Отгружен",
  recognized: "Учтён",
  paid: "Оплачен",
  settled: "Завершён",
};
/** Отображать целые рубли с разделением разрядов. */
export function money(value) {
  return Number(value).toLocaleString("ru-RU") + " ₽";
}
/** Вывести календарную дату без преобразования часового пояса. */
export function date(value) {
  return value.split("-").reverse().join(".");
}
/** Связать загрузку с маршрутом и исключить ответы устаревших запросов. */
export function useData(paths, version = 0) {
  // Массив пересоздаётся при отрисовке. Сравниваем сами адреса запросов.
  const key = JSON.stringify(paths);
  const [state, setState] = useState({});
  useEffect(() => {
    let isCurrent = true;
    Promise.all(JSON.parse(key).map((path) => api(path)))
      .then((data) => {
        if (isCurrent) setState({ key, data });
      })
      .catch((error) => {
        if (isCurrent) setState({ key, error: error.message });
      });
    return () => {
      isCurrent = false;
    };
  }, [key, version]);
  return state.key === key ? state : {};
}
