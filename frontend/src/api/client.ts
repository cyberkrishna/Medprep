import type {
  Analytics,
  AttemptSummary,
  QuestionMeta,
  TestResult,
  TestSession,
  User,
} from "../types";

const TOKEN_KEY = "medprep_token";

// In dev this is empty and requests go to "/api/..." (proxied by Vite to the
// local backend). In production set VITE_API_BASE to the deployed backend URL
// (e.g. https://medprep-api.onrender.com) so the Vercel frontend can reach it.
const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}
export function setToken(token: string) {
  sessionStorage.setItem(TOKEN_KEY, token);
}
export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(API_BASE + path, { ...options, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

// ---------- Auth ----------
export const api = {
  googleLogin: (credential: string) =>
    request<{ access_token: string; user: User }>("/api/auth/google", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),
  devLogin: (email: string, name: string) =>
    request<{ access_token: string; user: User }>("/api/auth/dev", {
      method: "POST",
      body: JSON.stringify({ email, name }),
    }),
  passwordLogin: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/password", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<User>("/api/auth/me"),

  // ---------- Tests ----------
  questionMeta: () => request<QuestionMeta>("/api/questions/meta"),
  createTest: (body: {
    exam_type: string;
    question_count: number;
    duration_minutes: number;
    difficulty?: string | null;
    subjects?: string[];
    topics?: string[];
    language?: string | null;
  }) => request<TestSession>("/api/tests", { method: "POST", body: JSON.stringify(body) }),
  getTest: (testId: string) => request<TestSession>(`/api/tests/${testId}`),
  submitTest: (
    testId: string,
    answers: { question_id: string; selected: string[]; marked_for_review: boolean }[]
  ) =>
    request<TestResult>(`/api/tests/${testId}/submit`, {
      method: "POST",
      body: JSON.stringify({ answers }),
    }),
  listAttempts: () => request<AttemptSummary[]>("/api/tests"),
  attemptResult: (attemptId: string) =>
    request<TestResult>(`/api/tests/attempts/${attemptId}/result`),

  // ---------- Analytics ----------
  analytics: () => request<Analytics>("/api/analytics/me"),

  // ---------- Admin: users ----------
  listUsers: () =>
    request<
      {
        user_id: string;
        name: string;
        email: string;
        role: string;
        profile_image: string;
        created_at: string | null;
        last_login: string | null;
      }[]
    >("/api/admin/users"),
  updateUserRole: (userId: string, role: string) =>
    request<{ updated: boolean }>(`/api/admin/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  deleteUser: (userId: string) =>
    request<{ deleted: boolean }>(`/api/admin/users/${userId}`, {
      method: "DELETE",
    }),

  // ---------- Admin: questions ----------
  searchQuestions: (params: Record<string, string>) =>
    request<{ total: number; items: any[] }>(
      `/api/questions?${new URLSearchParams(params).toString()}`
    ),
  createQuestion: (body: unknown) =>
    request<{ question_id: string }>("/api/questions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateQuestion: (id: string, body: unknown) =>
    request<{ updated: boolean }>(`/api/questions/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteQuestion: (id: string) =>
    request<{ deleted: boolean }>(`/api/questions/${id}`, { method: "DELETE" }),
  importQuestions: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ inserted: number; failed: number; errors: { row: number; error: string }[] }>(
      "/api/questions/import",
      { method: "POST", body: form }
    );
  },
};
