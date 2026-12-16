/** Свести вложенные ошибки полей DRF в сообщение формы. */
function describe(error) {
  if (typeof error !== "object" || !error) return String(error);
  return Object.entries(error)
    .map(
      ([field, message]) =>
        (field === "detail" || Array.isArray(error) ? "" : field + " · ") +
        describe(message),
    )
    .join(" · ");
}
/** Выполнить запрос от имени текущей вкладки и отозвать локальную сессию при 401. */
export async function api(path, body, method = body ? "POST" : "GET") {
  const headers = { "Content-Type": "application/json" };
  if (sessionStorage.token)
    headers.Authorization = "Token " + sessionStorage.token;
  const result = await fetch("/api/" + path, {
    method,
    headers,
    body: JSON.stringify(body),
  });
  if (result.status === 204) return;
  if (result.status === 401 && sessionStorage.token) {
    sessionStorage.removeItem("token");
    location.replace("/");
  }
  const data = await result
    .json()
    .catch(() => ({ detail: "Сервер недоступен" }));
  if (!result.ok) throw Error(describe(data));
  return data;
}
