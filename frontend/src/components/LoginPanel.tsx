/**
 * 登录面板
 * 未登录时展示的入口页面，提交成功后把用户信息交回 App
 */
import { BarChart3, LoaderCircle, LogIn } from "lucide-react";
import { FormEvent, useState } from "react";
import { login, type AuthUser } from "../lib/authApi";

export function LoginPanel({ onSuccess }: { onSuccess: (user: AuthUser) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;
    if (!username.trim() || !password) {
      setError("请输入用户名和密码");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const user = await login(username.trim(), password);
      onSuccess(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid h-dvh place-items-center overflow-hidden bg-canvas px-4 py-10">
      <div className="w-full max-w-[420px] rounded-3xl border border-line bg-surface px-8 py-9 shadow-card">
        <div className="flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-2xl bg-accent text-white">
            <BarChart3 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="text-lg font-semibold tracking-tight text-ink">门店经营问数</div>
            <div className="text-xs text-muted">restaurant-agent</div>
          </div>
        </div>

        <h1 className="mt-8 text-xl font-semibold tracking-tight text-ink">登录</h1>
        <p className="mt-1.5 text-sm text-muted">登录后即可开始用自然语言查询门店经营数据。</p>

        <form onSubmit={submit} className="mt-7 space-y-4">
          <label className="block">
            <span className="mb-1.5 block text-xs font-medium text-muted">用户名</span>
            <input
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              placeholder="请输入用户名"
              className="h-12 w-full rounded-xl border border-line bg-canvas/60 px-4 text-[15px] text-ink outline-none transition placeholder:text-faint focus:border-accent/40 focus:bg-surface focus:ring-4 focus:ring-accent/10"
            />
          </label>

          <label className="block">
            <span className="mb-1.5 block text-xs font-medium text-muted">密码</span>
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              placeholder="请输入密码"
              className="h-12 w-full rounded-xl border border-line bg-canvas/60 px-4 text-[15px] text-ink outline-none transition placeholder:text-faint focus:border-accent/40 focus:bg-surface focus:ring-4 focus:ring-accent/10"
            />
          </label>

          {error && (
            <div className="rounded-xl border border-danger/25 bg-danger/10 px-3.5 py-2.5 text-sm text-danger">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-ink text-sm font-medium text-white transition hover:bg-ink/90 disabled:cursor-not-allowed disabled:bg-ink/25"
          >
            {submitting ? (
              <>
                <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
                正在登录...
              </>
            ) : (
              <>
                <LogIn className="h-4 w-4" aria-hidden="true" />
                登录
              </>
            )}
          </button>
        </form>

        <div className="mt-7 rounded-2xl border border-line bg-canvas/60 px-4 py-3.5 text-xs leading-6 text-muted">
          本地默认账号：
          <span className="font-mono text-ink">admin / admin123</span>
          <br />
          接口通过 <span className="font-mono">Authorization: Bearer</span> 令牌校验登录态。
        </div>
      </div>
    </div>
  );
}
