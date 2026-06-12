import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
    isActive ? "bg-clinic text-white" : "text-ink/70 hover:bg-ink/5"
  }`;

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="min-h-screen">
      <header className="bg-white border-b border-ink/10">
        <div className="max-w-6xl mx-auto px-4 h-14 flex items-center gap-6">
          <span className="font-display text-lg font-semibold text-clinic">
            MedPrep<span className="text-ink/40 font-body text-sm ml-1.5">Analytics</span>
          </span>
          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={navClass}>
              Dashboard
            </NavLink>
            <NavLink to="/create-test" className={navClass}>
              New test
            </NavLink>
            <NavLink to="/analytics" className={navClass}>
              Analytics
            </NavLink>
            {user?.role === "admin" && (
              <>
                <NavLink to="/admin" className={navClass}>
                  Questions
                </NavLink>
                <NavLink to="/admin/users" className={navClass}>
                  Users
                </NavLink>
              </>
            )}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {user?.profile_image && (
              <img
                src={user.profile_image}
                alt=""
                className="w-7 h-7 rounded-full border border-ink/10"
                referrerPolicy="no-referrer"
              />
            )}
            <span className="text-sm text-ink/70 hidden sm:block">{user?.name}</span>
            <button
              className="btn-ghost text-xs px-3 py-1.5"
              onClick={() => {
                logout();
                navigate("/login");
              }}
            >
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="max-w-6xl mx-auto px-4 py-8">
        <Outlet />
      </main>
    </div>
  );
}
