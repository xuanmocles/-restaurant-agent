/**
 * 智能体执行流程图组件
 * 按 LangGraph 节点拓扑展示各步骤状态
 */
import { Check, Circle, LoaderCircle, X } from "lucide-react";
import { cn } from "../lib/format";
import type { ProgressStatus, StepState } from "../types/agent";

type FlowStatus = ProgressStatus | "pending";

type FlowNode = {
  step: string;
  x: number;
  y: number;
  w?: number;
};

const nodes: FlowNode[] = [
  { step: "抽取关键词", x: 410, y: 20 },
  { step: "召回字段信息", x: 150, y: 112 },
  { step: "召回指标信息", x: 410, y: 112 },
  { step: "召回字段取值", x: 670, y: 112 },
  { step: "合并召回信息", x: 410, y: 214 },
  { step: "过滤指标信息", x: 290, y: 318 },
  { step: "过滤表信息", x: 530, y: 318 },
  { step: "增加额外上下文", x: 410, y: 422, w: 176 },
  { step: "生成SQL", x: 410, y: 526 },
  { step: "校验SQL", x: 410, y: 630 },
  { step: "校正SQL", x: 670, y: 630 },
  { step: "执行SQL", x: 410, y: 724 },
];

const connectors = [
  "M410 60 L410 84 L150 84 L150 106",
  "M410 60 L410 106",
  "M410 60 L410 84 L670 84 L670 106",
  "M150 152 L150 178 L410 178 L410 208",
  "M410 152 L410 208",
  "M670 152 L670 178 L410 178 L410 208",
  "M410 254 L410 282 L290 282 L290 312",
  "M410 254 L410 282 L530 282 L530 312",
  "M290 358 L290 386 L410 386 L410 416",
  "M530 358 L530 386 L410 386 L410 416",
  "M410 462 L410 520",
  "M410 566 L410 624",
  "M410 670 L410 718",
  "M488 650 L586 650",
  "M670 670 L670 696 L410 696 L410 718",
];

const branchLabels = [
  { text: "有误", x: 530, y: 642 },
  { text: "无误", x: 366, y: 704 },
];

function getStatusMap(steps: StepState[]) {
  return steps.reduce<Record<string, StepState>>((map, item) => {
    map[item.step] = item;
    return map;
  }, {});
}

function statusFor(step: string, map: Record<string, StepState>): FlowStatus {
  return map[step]?.status ?? "pending";
}

function NodeIcon({ status }: { status: FlowStatus }) {
  if (status === "running") {
    return <LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />;
  }

  if (status === "success") {
    return <Check className="h-3.5 w-3.5" aria-hidden="true" />;
  }

  if (status === "error") {
    return <X className="h-3.5 w-3.5" aria-hidden="true" />;
  }

  return <Circle className="h-3 w-3" aria-hidden="true" />;
}

function FlowNodeCard({ node, status }: { node: FlowNode; status: FlowStatus }) {
  const width = node.w ?? 156;

  return (
    <div className="absolute -translate-x-1/2" style={{ left: node.x, top: node.y, width }}>
      <div
        className={cn(
          "flex h-10 items-center gap-2 rounded-xl border px-3 text-[13px] font-medium shadow-soft transition",
          status === "pending" && "border-line bg-surface text-muted",
          status === "running" && "border-accent/30 bg-accent-soft text-ink",
          status === "success" && "border-success/25 bg-success/10 text-ink",
          status === "error" && "border-danger/30 bg-danger/10 text-danger",
        )}
      >
        <span
          className={cn(
            "grid h-5 w-5 shrink-0 place-items-center rounded-full",
            status === "pending" && "bg-canvas text-faint",
            status === "running" && "bg-accent/15 text-accent",
            status === "success" && "bg-success/15 text-success",
            status === "error" && "bg-danger/15 text-danger",
          )}
        >
          <NodeIcon status={status} />
        </span>
        <span className="min-w-0 flex-1 truncate">{node.step}</span>
      </div>
    </div>
  );
}

export function StepRail({ steps = [] }: { steps?: StepState[] }) {
  if (steps.length === 0) return null;

  const statusMap = getStatusMap(steps);

  return (
    <section className="mt-4 rounded-2xl border border-line bg-canvas/50 p-4">
      <div className="mb-3 flex items-center justify-between px-1">
        <div className="text-sm font-medium text-ink">执行流程</div>
        <div className="text-xs text-faint">LangGraph</div>
      </div>

      <div className="overflow-x-auto">
        <div className="relative mx-auto h-[780px] w-[820px]">
          <svg
            className="pointer-events-none absolute inset-0 h-full w-full"
            viewBox="0 0 820 780"
            fill="none"
            aria-hidden="true"
          >
            <defs>
              <marker
                id="flow-arrow"
                markerHeight="7"
                markerWidth="7"
                orient="auto"
                refX="6"
                refY="3.5"
              >
                <path d="M0 0 L7 3.5 L0 7 Z" fill="rgba(20,24,33,0.28)" />
              </marker>
            </defs>
            {connectors.map((path) => (
              <path
                key={path}
                d={path}
                stroke="rgba(20,24,33,0.18)"
                strokeWidth="1.5"
                markerEnd="url(#flow-arrow)"
              />
            ))}
            {branchLabels.map((label) => (
              <text
                key={label.text}
                x={label.x}
                y={label.y}
                fill="rgba(20,24,33,0.45)"
                fontSize="12"
                fontWeight="500"
              >
                {label.text}
              </text>
            ))}
          </svg>

          {nodes.map((node) => (
            <FlowNodeCard
              key={node.step}
              node={node}
              status={statusFor(node.step, statusMap)}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
