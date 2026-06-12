import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";

interface UserRow {
  user_id: string;
  name: string;
  email: string;
  role: string;
  profile_image: string;
  created_at: string | null;
  last_login: string | null;
}

function fmt(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export default function AdminUsers() {
  const { user: self } = useAuth();
  const [users, setUsers] = useState<UserRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null); // user_id being updated

  const load = useCallback(async () => {
    try {
      setUsers(await api.listUsers());
    } catch (e: any) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function toggleRole(u: UserRow) {
    const next = u.role === "admin" ? "student" : "admin";
    if (
      !window.confirm(
        `Change ${u.email} from ${u.role} → ${next}?`
      )
    )
      return;
    setBusy(u.user_id);
    try {
      await api.updateUserRole(u.user_id, next);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  async function remove(u: UserRow) {
    if (
      !window.confirm(
        `Permanently delete ${u.email}? Their test history will also be removed.`
      )
    )
      return;
    setBusy(u.user_id);
    try {
      await api.deleteUser(u.user_id);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl font-semibold">Users</h1>
        <p className="text-ink/60 text-sm mt-1">{users.length} account{users.length !== 1 ? "s" : ""} registered.</p>
      </div>

      {error && (
        <p className="text-sm text-alert bg-alert/5 border border-alert/20 rounded-lg px-4 py-2">
          {error}
        </p>
      )}

      <div className="card divide-y divide-ink/5">
        {users.map((u) => {
          const isSelf = u.user_id === self?.user_id;
          const loading = busy === u.user_id;
          return (
            <div key={u.user_id} className="px-4 py-3 flex items-center gap-4">
              {u.profile_image ? (
                <img
                  src={u.profile_image}
                  alt=""
                  className="w-8 h-8 rounded-full border border-ink/10 shrink-0"
                  referrerPolicy="no-referrer"
                />
              ) : (
                <div className="w-8 h-8 rounded-full bg-ink/10 grid place-items-center shrink-0 text-xs font-semibold text-ink/50">
                  {(u.name || u.email)[0].toUpperCase()}
                </div>
              )}

              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium truncate">
                  {u.name || <span className="text-ink/40 italic">no name</span>}
                  {isSelf && (
                    <span className="ml-1.5 text-xs text-ink/40">(you)</span>
                  )}
                </p>
                <p className="text-xs text-ink/50 truncate">{u.email}</p>
              </div>

              <div className="hidden sm:flex flex-col items-end text-xs text-ink/40 shrink-0">
                <span>Joined {fmt(u.created_at)}</span>
                <span>Last login {fmt(u.last_login)}</span>
              </div>

              <span
                className={`text-xs font-medium px-2 py-0.5 rounded-full shrink-0 ${
                  u.role === "admin"
                    ? "bg-clinic/10 text-clinic"
                    : "bg-ink/8 text-ink/60"
                }`}
              >
                {u.role}
              </span>

              <button
                disabled={loading || isSelf}
                className="btn-ghost text-xs px-2.5 py-1 shrink-0 disabled:opacity-40"
                onClick={() => toggleRole(u)}
              >
                {loading ? "…" : u.role === "admin" ? "Make student" : "Make admin"}
              </button>

              <button
                disabled={loading || isSelf}
                className="btn-ghost text-xs px-2.5 py-1 text-alert border-alert/30 shrink-0 disabled:opacity-40"
                onClick={() => remove(u)}
              >
                Delete
              </button>
            </div>
          );
        })}

        {users.length === 0 && !error && (
          <div className="p-8 text-center text-ink/50 text-sm">
            No users yet.
          </div>
        )}
      </div>
    </div>
  );
}
