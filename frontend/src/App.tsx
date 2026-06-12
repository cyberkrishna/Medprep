import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/AuthContext";
import Layout from "./components/Layout";
import AdminQuestions from "./pages/AdminQuestions";
import AdminUsers from "./pages/AdminUsers";
import Analytics from "./pages/Analytics";
import CreateTest from "./pages/CreateTest";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Results from "./pages/Results";
import TestAttempt from "./pages/TestAttempt";

function Protected({ children, adminOnly = false }: { children: JSX.Element; adminOnly?: boolean }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="min-h-screen grid place-items-center text-ink/50">Loading…</div>;
  }
  if (!user) return <Navigate to="/login" replace />;
  if (adminOnly && user.role !== "admin") return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />

      {/* Full-screen test runner — outside the normal layout chrome */}
      <Route
        path="/test/:testId"
        element={
          <Protected>
            <TestAttempt />
          </Protected>
        }
      />

      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route path="/" element={<Dashboard />} />
        <Route path="/create-test" element={<CreateTest />} />
        <Route path="/results/:attemptId" element={<Results />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route
          path="/admin"
          element={
            <Protected adminOnly>
              <AdminQuestions />
            </Protected>
          }
        />
        <Route
          path="/admin/users"
          element={
            <Protected adminOnly>
              <AdminUsers />
            </Protected>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
