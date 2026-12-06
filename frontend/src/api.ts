const TOKEN_KEY = "cs_token";
const USER_KEY = "cs_user";

export type AuthUser = {
  id: number;
  username: string;
  displayName: string;
  role: "cs" | "pm" | string;
};

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function getUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function setUser(user: AuthUser) {
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function isPm(): boolean {
  return getUser()?.role === "pm";
}

export async function login(username: string, password: string) {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  const json = await res.json();
  if (!res.ok || json.code !== 0) {
    throw new Error(json.msg || "登录失败");
  }
  return json.data as { token: string; user: AuthUser };
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(path, { ...init, headers });
  if (res.status === 401) {
    clearToken();
    window.location.assign("/login");
    throw new Error("登录已过期");
  }
  if (res.status === 403) {
    const json = await res.json().catch(() => ({ msg: "无权限" }));
    throw new Error(json.msg || "无权限");
  }
  const json = await res.json();
  if (!res.ok || json.code !== 0) {
    throw new Error(json.msg || "请求失败");
  }
  return json.data as T;
}
