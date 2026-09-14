/**
 * 登录认证客户端
 *
 * 负责调用后端 /api/auth 接口，并把令牌与用户信息保存在 localStorage，
 * 让刷新页面后仍能恢复登录状态。
 */

export type AuthUser = {
  username: string;
  display_name?: string | null;
  role: string;
};

type LoginResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";
const TOKEN_KEY = "restaurant_agent_token";
const USER_KEY = "restaurant_agent_user";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function saveSession(token: string, user: AuthUser) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

/** 读取后端返回的错误信息，兼容 FastAPI 的 {detail: "..."} 结构 */
async function readErrorMessage(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
  } catch {
    // 响应不是 JSON 时忽略，使用下面的兜底文案
  }
  return `请求失败：HTTP ${response.status}`;
}

export async function login(username: string, password: string): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });

  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  const data = (await response.json()) as LoginResponse;
  saveSession(data.access_token, data.user);
  return data.user;
}

/** 用本地令牌换取当前用户，用于刷新页面后恢复登录态 */
export async function fetchCurrentUser(token: string): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  const user = (await response.json()) as AuthUser;
  saveSession(token, user);
  return user;
}
