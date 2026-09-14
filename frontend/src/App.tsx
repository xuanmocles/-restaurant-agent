/**
 * 前端应用主组件
 * 负责聊天会话状态、SSE 事件消费、登录态管理和整体页面布局
 */
import {
  Activity,
  BarChart3,
  Eraser,
  History,
  LogOut,
  MessageSquarePlus,
  PanelLeftClose,
  PanelLeftOpen,
  Server,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Composer } from "./components/Composer";
import { EmptyState } from "./components/EmptyState";
import { LoginPanel } from "./components/LoginPanel";
import { MessageBubble } from "./components/MessageBubble";
import { streamQuery, UnauthorizedError } from "./lib/agentApi";
import {
  clearSession,
  fetchCurrentUser,
  getStoredToken,
  getStoredUser,
  type AuthUser,
} from "./lib/authApi";
import { cn, summarizeResult } from "./lib/format";
import type { AgentEvent, ChatMessage, StepState } from "./types/agent";

const examples = [
  "上个月各门店的营业额排名",
  "统计 2025 年第一季度各大区的营业额，并按营业额从高到低排序",
  "最近三个月堂食和外卖的客单价分别是多少",
  "哪些菜品毛利率低于 30% 但销量排名前 20",
];

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "Vite /api proxy";
const SIDEBAR_KEY = "restaurant_agent_sidebar_open";

function makeId() {
  return crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function upsertStep(steps: StepState[] = [], event: Extract<AgentEvent, { type: "progress" }>) {
  const next = steps.filter((item) => item.step !== event.step);
  next.push({
    step: event.step,
    status: event.status,
    updatedAt: Date.now(),
  });
  return next;
}

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [activeController, setActiveController] = useState<AbortController | null>(null);
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [checkingSession, setCheckingSession] = useState(() => Boolean(getStoredToken()));
  // 侧边栏默认展开，用户手动折叠后记住选择
  const [sidebarOpen, setSidebarOpen] = useState(
    () => localStorage.getItem(SIDEBAR_KEY) !== "0",
  );
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const isStreaming = Boolean(activeController);
  const canSubmit = draft.trim().length > 0 && !isStreaming;

  // 刷新页面后用本地令牌向后端确认一次，失效则清除并回到登录页
  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setCheckingSession(false);
      return;
    }

    let cancelled = false;
    fetchCurrentUser(token)
      .then((currentUser) => {
        if (!cancelled) setUser(currentUser);
      })
      .catch(() => {
        if (!cancelled) {
          clearSession();
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) setCheckingSession(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const completedCount = useMemo(
    () => messages.filter((message) => message.role === "assistant" && message.status === "done").length,
    [messages],
  );

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages]);

  const startQuery = async (rawQuery = draft) => {
    const query = rawQuery.trim();
    if (!query || isStreaming) return;

    const userMessage: ChatMessage = {
      id: makeId(),
      role: "user",
      content: query,
      createdAt: Date.now(),
    };

    const assistantId = makeId();
    const assistantMessage: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "正在连接问数智能体...",
      createdAt: Date.now(),
      status: "streaming",
      steps: [],
    };

    const controller = new AbortController();
    setActiveController(controller);
    setDraft("");
    setMessages((current) => [...current, userMessage, assistantMessage]);

    const onEvent = (event: AgentEvent) => {
      setMessages((current) =>
        current.map((message) => {
          if (message.id !== assistantId) return message;

          if (event.type === "progress") {
            return {
              ...message,
              content: event.status === "running" ? `正在执行：${event.step}` : message.content,
              steps: upsertStep(message.steps, event),
            };
          }

          if (event.type === "result") {
            return {
              ...message,
              status: "done",
              content: summarizeResult(event.data),
              result: event.data,
            };
          }

          return {
            ...message,
            status: "error",
            content: "这次查询没有成功。",
            error: event.message,
          };
        }),
      );
    };

    try {
      await streamQuery(query, { signal: controller.signal, onEvent });
      setMessages((current) =>
        current.map((message) =>
          message.id === assistantId && message.status === "streaming"
            ? { ...message, status: "done", content: "流程已结束，后端未返回查询结果。" }
            : message,
        ),
      );
    } catch (error) {
      // 令牌失效：清除本地登录态，App 会自动回到登录页
      if (error instanceof UnauthorizedError) {
        clearSession();
        setUser(null);
        return;
      }

      const isAbort = error instanceof DOMException && error.name === "AbortError";
      setMessages((current) =>
        current.map((message) =>
          message.id === assistantId
            ? {
                ...message,
                status: isAbort ? "done" : "error",
                content: isAbort ? "已停止本次查询。" : "无法连接问数接口。",
                error: isAbort ? undefined : error instanceof Error ? error.message : String(error),
              }
            : message,
        ),
      );
    } finally {
      setActiveController(null);
    }
  };

  const stopQuery = () => {
    activeController?.abort();
  };

  const clearConversation = () => {
    if (isStreaming) return;
    setMessages([]);
    setDraft("");
  };

  const logout = () => {
    clearSession();
    setUser(null);
    setMessages([]);
    setDraft("");
  };

  const toggleSidebar = () => {
    setSidebarOpen((open) => {
      const next = !open;
      localStorage.setItem(SIDEBAR_KEY, next ? "1" : "0");
      return next;
    });
  };

  if (checkingSession) {
    return (
      <div className="grid h-dvh place-items-center bg-canvas text-sm text-muted">
        正在恢复登录状态...
      </div>
    );
  }

  if (!user) {
    return <LoginPanel onSuccess={(nextUser) => setUser(nextUser)} />;
  }

  return (
    <div className="h-dvh overflow-hidden bg-canvas p-4 text-ink lg:p-5">
      <div className="flex h-full min-h-0">
        <aside
          className={cn(
            "hidden min-h-0 shrink-0 flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-card transition-[width,opacity,margin] duration-300 ease-out lg:flex",
            sidebarOpen
              ? "mr-5 w-[280px] opacity-100"
              : "mr-0 w-0 border-transparent opacity-0",
          )}
        >
          <div className="flex items-center gap-3 px-5 py-5">
            <div className="grid h-10 w-10 place-items-center rounded-2xl bg-accent text-white">
              <BarChart3 className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <div className="truncate text-[15px] font-semibold tracking-tight text-ink">
                门店经营问数
              </div>
              <div className="truncate text-xs text-muted">restaurant-agent</div>
            </div>
          </div>

          <div className="px-4">
            <button
              type="button"
              onClick={clearConversation}
              disabled={isStreaming}
              className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-ink text-sm font-medium text-white transition hover:bg-ink/90 disabled:cursor-not-allowed disabled:bg-ink/25"
            >
              <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
              新会话
            </button>
          </div>

          <div className="mt-7 min-h-0 flex-1 overflow-y-auto px-3 pb-4">
            <div className="mb-2 flex items-center gap-2 px-2 text-xs font-medium text-faint">
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              样例问题
            </div>
            <div className="space-y-2">
              {examples.map((example) => (
                <button
                  key={example}
                  type="button"
                  disabled={isStreaming}
                  onClick={() => startQuery(example)}
                  className="w-full rounded-xl border border-line bg-canvas/50 px-3.5 py-3 text-left text-[13px] leading-5 text-muted transition hover:border-accent/30 hover:bg-accent-soft hover:text-ink disabled:cursor-not-allowed disabled:opacity-55"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-auto space-y-2 border-t border-line px-5 py-4 text-xs text-muted">
            <div className="flex items-center justify-between gap-3">
              <span className="inline-flex items-center gap-2">
                <Server className="h-3.5 w-3.5 text-faint" aria-hidden="true" />
                API
              </span>
              <span className="truncate font-mono text-[11px] text-faint">{API_BASE_URL}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-2">
                <Activity className="h-3.5 w-3.5 text-faint" aria-hidden="true" />
                已完成
              </span>
              <span className="text-faint">{completedCount}</span>
            </div>
          </div>
        </aside>

        <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
          <header className="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-line px-5 lg:px-6">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={toggleSidebar}
                className="hidden h-9 w-9 shrink-0 place-items-center rounded-xl text-muted transition hover:bg-canvas hover:text-ink focus:outline-none focus:ring-4 focus:ring-accent/10 lg:grid"
                title={sidebarOpen ? "收起侧边栏" : "展开侧边栏"}
                aria-label={sidebarOpen ? "收起侧边栏" : "展开侧边栏"}
                aria-expanded={sidebarOpen}
              >
                {sidebarOpen ? (
                  <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
              <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-accent text-white lg:hidden">
                <BarChart3 className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold text-ink">智能数据分析 Agent</div>
                <div className="truncate text-xs text-muted">FastAPI SSE · LangGraph</div>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden items-center gap-1.5 rounded-full border border-line bg-canvas/60 px-3 py-1.5 text-xs text-muted sm:inline-flex">
                {user.display_name || user.username}
                <span className="text-faint">·</span>
                <span className="font-mono text-[11px] text-faint">{user.role}</span>
              </span>
              <button
                type="button"
                onClick={clearConversation}
                disabled={messages.length === 0 || isStreaming}
                className="grid h-9 w-9 place-items-center rounded-xl text-muted transition hover:bg-canvas hover:text-ink disabled:cursor-not-allowed disabled:opacity-35"
                title="清空"
                aria-label="清空"
              >
                <Eraser className="h-4 w-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={logout}
                className="grid h-9 w-9 place-items-center rounded-xl text-muted transition hover:bg-danger/10 hover:text-danger"
                title="退出登录"
                aria-label="退出登录"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </header>

          <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
            {messages.length === 0 ? (
              <EmptyState examples={examples} onUseExample={(example) => setDraft(example)} />
            ) : (
              <div className="mx-auto flex max-w-4xl flex-col gap-7 px-5 py-8 lg:px-8">
                {messages.map((message) => (
                  <MessageBubble key={message.id} message={message} />
                ))}
              </div>
            )}
          </div>

          <div className="border-t border-line px-6 py-2.5 text-center text-xs text-faint">
            <span className="inline-flex items-center gap-2">
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  isStreaming ? "bg-accent" : "bg-success",
                )}
              />
              {isStreaming ? "运行中" : "就绪"}
            </span>
          </div>

          <Composer
            value={draft}
            disabled={!canSubmit}
            isStreaming={isStreaming}
            onChange={setDraft}
            onSubmit={() => startQuery()}
            onStop={stopQuery}
          />
        </main>
      </div>
    </div>
  );
}
