import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Button } from "../../components/Button";
import { Input } from "../../components/Input";
import { Logo } from "../../components/Logo";
import { t } from "../../i18n/t";
import { ApiError } from "../../lib/api";
import { useAuth } from "../../lib/auth";

export function Login() {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (!loading && user) return <Navigate to="/llamadas" replace />;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
      void navigate("/llamadas", { replace: true });
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 429) setError(t("login.rateLimited"));
      else if (failure instanceof ApiError && failure.status === 401) setError(t("login.invalid"));
      else setError(t("login.network"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-full items-center justify-center bg-bg p-6">
      <div className="w-full max-w-[400px] rounded-lg border border-border bg-surface p-8 shadow-card">
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <Logo size={36} />
          <h1 className="type-h1">{t("login.title")}</h1>
        </div>
        <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
          <Input
            label={t("login.username")}
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
          />
          <Input
            label={t("login.password")}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
          {error ? (
            <p role="alert" className="rounded-sm bg-danger-soft px-3 py-2 type-small text-danger-fg">
              {error}
            </p>
          ) : null}
          <Button type="submit" variant="primary" loading={submitting} className="w-full">
            {submitting ? t("login.submitting") : t("login.submit")}
          </Button>
        </form>
        <p className="mt-6 rounded-sm bg-surface-2 px-3 py-2 type-caption text-muted">{t("login.demoHint")}</p>
        <p className="mt-4 text-center type-caption text-subtle">{t("footer.synthetic")}</p>
      </div>
    </div>
  );
}
