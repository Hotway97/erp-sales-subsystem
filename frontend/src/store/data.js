import { useEffect, useState } from "react";
import { api } from "../api/client";
export const roles = {
  sales_manager: "Менеджер",
  warehouse_clerk: "Кладовщик",
  accountant: "Бухгалтер",
  director: "Директор",
  administrator: "Администратор",
};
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
  const key = paths.join("|");
  const [state, set] = useState({});
  useEffect(() => {
    let current = true;
    Promise.all(key.split("|").map((path) => api(path)))
      .then((data) => {
        if (current) set({ key, data });
      })
      .catch((e) => {
        if (current) set({ key, error: e.message });
      });
    return () => {
      current = false;
    };
  }, [key, version]);
  return state.key === key ? state : {};
}
