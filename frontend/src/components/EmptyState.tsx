/**
 * 首页空状态组件
 * 展示产品入口信息和可点击的示例问数问题
 */
import { LineChart, Search, ShoppingBag, Sparkles } from "lucide-react";

type EmptyStateProps = {
  examples: string[];
  onUseExample: (example: string) => void;
};

const highlights = [
  { label: "混合检索", hint: "字段 / 指标 / 取值", icon: Search },
  { label: "SQL 闭环", hint: "生成 · 校验 · 修正", icon: LineChart },
  { label: "餐饮数仓", hint: "8 表 10 指标", icon: ShoppingBag },
];

export function EmptyState({ examples, onUseExample }: EmptyStateProps) {
  return (
    <div className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-2 py-16 lg:px-6">
      <div className="mb-10">
        <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-1.5 text-xs font-medium text-muted shadow-soft">
          <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
          Restaurant Agent
        </span>
        <h1 className="mt-5 text-4xl font-semibold tracking-tight text-ink sm:text-5xl">
          门店经营问数
        </h1>
        <p className="mt-4 max-w-xl text-[15px] leading-7 text-muted">
          用自然语言提问门店经营数据，系统自动检索字段、指标与取值，生成并执行 SQL，
          最后给出结果表格与经营洞察。
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        {highlights.map((item) => {
          const Icon = item.icon;
          return (
            <div
              key={item.label}
              className="rounded-2xl border border-line bg-surface p-5 shadow-soft"
            >
              <div className="grid h-9 w-9 place-items-center rounded-xl bg-accent-soft text-accent">
                <Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <div className="mt-4 text-sm font-semibold text-ink">{item.label}</div>
              <div className="mt-1 text-xs text-muted">{item.hint}</div>
            </div>
          );
        })}
      </div>

      <div className="mt-8">
        <div className="mb-3 text-xs font-medium text-faint">试试这些问题</div>
        <div className="grid gap-3 md:grid-cols-2">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => onUseExample(example)}
              className="min-h-[76px] rounded-2xl border border-line bg-surface px-5 py-4 text-left text-sm leading-6 text-ink transition hover:-translate-y-0.5 hover:border-accent/30 hover:shadow-card focus:outline-none focus:ring-4 focus:ring-accent/10"
            >
              {example}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
