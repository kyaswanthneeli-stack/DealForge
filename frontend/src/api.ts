let token = sessionStorage.getItem("df_token") || "";
export function setToken(value: string) {
  token = value;
  if (value) sessionStorage.setItem("df_token", value);
  else sessionStorage.removeItem("df_token");
}
export function hasToken() {
  return !!token;
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  const requestToken = token;
  if (requestToken) headers.set("Authorization", "Bearer " + requestToken);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch("/api" + path, { ...options, headers });
  } catch {
    throw new Error(
      "Cannot connect to DealForge. Check your connection and try again.",
    );
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (
      response.status === 401 &&
      !path.startsWith("/auth/") &&
      requestToken === token
    ) {
      setToken("");
      window.dispatchEvent(new Event("session-expired"));
    }
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail.map((x: { msg: string }) => x.msg).join("; ")
          : "Request could not be completed.",
    );
  }
  return response.json() as Promise<T>;
}
export function post<T>(path: string, data?: unknown) {
  return api<T>(path, {
    method: "POST",
    body: data === undefined ? undefined : JSON.stringify(data),
  });
}
export function put<T>(path: string, data: unknown) {
  return api<T>(path, { method: "PUT", body: JSON.stringify(data) });
}
export async function download(id: number, name: string) {
  const res = await fetch("/api/documents/" + id, {
    headers: { Authorization: "Bearer " + token },
  });
  if (!res.ok) throw new Error("Unable to download document.");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}
