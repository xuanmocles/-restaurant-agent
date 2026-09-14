"""
问数智能体评测脚本

逐条运行 evals/golden_set.yaml 中的问题，统计四类指标：

1. SQL 执行成功率：一次通过率（未触发校正）与最终成功率
2. 召回命中率：期望字段 / 期望指标被召回的比例
3. 响应耗时：端到端耗时（均值 / P50 / P95）与各节点平均耗时
4. Token 消耗：输入 / 输出 / 合计（按次均值）

用法：
    uv run python -m app.scripts.evaluate_agent --limit 3    # 先跑几条验证
    uv run python -m app.scripts.evaluate_agent             # 跑全量并输出报告
    uv run python -m app.scripts.evaluate_agent --output evals/report.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from omegaconf import OmegaConf

from app.agent.context import DataAgentContext
from app.agent.graph import graph
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository
from app.repositories.mysql.meta.meta_mysql_repository import MetaMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository

PROJECT_ROOT = Path(__file__).parents[2]
DEFAULT_GOLDEN_SET = PROJECT_ROOT / "evals" / "golden_set.yaml"
DEFAULT_REPORT = PROJECT_ROOT / "evals" / "report.md"
DEFAULT_JSON = PROJECT_ROOT / "evals" / "report.json"

# 单条用例超时时间，避免个别请求卡住整个评测
CASE_TIMEOUT_SECONDS = 240


class TokenUsageHandler(BaseCallbackHandler):
    """挂在 LLM 上，累计一次问数中所有模型调用的 token 消耗"""

    def __init__(self) -> None:
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:  # noqa: ANN401
        self.calls += 1

        # 新版 langchain-core 把用量放在 message.usage_metadata
        usage = None
        try:
            usage = getattr(response.generations[0][0].message, "usage_metadata", None)
        except (AttributeError, IndexError):
            usage = None

        if usage:
            self.input_tokens += int(usage.get("input_tokens") or 0)
            self.output_tokens += int(usage.get("output_tokens") or 0)
            return

        # 兜底：老版本放在 llm_output.token_usage
        token_usage = (getattr(response, "llm_output", None) or {}).get("token_usage") or {}
        self.input_tokens += int(token_usage.get("prompt_tokens") or 0)
        self.output_tokens += int(token_usage.get("completion_tokens") or 0)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class CaseResult:
    """单条评测用例的结果"""

    case_id: str
    question: str
    finished: bool = False
    error: str | None = None
    first_pass: bool = False
    sql_success: bool = False
    row_count: int = 0
    latency: float = 0.0
    node_durations: dict[str, float] = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    llm_calls: int = 0
    column_hit: float | None = None
    metric_hit: float | None = None
    missing_columns: list[str] = field(default_factory=list)
    missing_metrics: list[str] = field(default_factory=list)
    sql: str = ""
    corrected: bool = False
    empty_reviewed: bool = False


def build_context(meta_session: Any, dw_session: Any) -> DataAgentContext:
    """按请求级 Session 组装一次问数所需的外部依赖"""

    return DataAgentContext(
        column_qdrant_repository=ColumnQdrantRepository(qdrant_client_manager.client),
        embedding_client=embedding_client_manager.client,
        metric_qdrant_repository=MetricQdrantRepository(qdrant_client_manager.client),
        value_es_repository=ValueESRepository(es_client_manager.client),
        meta_mysql_repository=MetaMySQLRepository(meta_session),
        dw_mysql_repository=DWMySQLRepository(dw_session),
    )


def hit_rate(expected: list[str], actual: set[str]) -> tuple[float | None, list[str]]:
    """计算召回命中率，返回 (命中率, 缺失项)"""

    if not expected:
        return None, []
    missing = [item for item in expected if item not in actual]
    return (len(expected) - len(missing)) / len(expected), missing


async def run_case(case: dict) -> CaseResult:
    """执行单条用例并采集指标"""

    result = CaseResult(case_id=case["id"], question=case["question"])

    handler = TokenUsageHandler()
    # 把统计器挂到共享 LLM 上，节点里的 LCEL 链会自动带上
    llm.callbacks = [handler]

    events: list[tuple[float, dict]] = []
    final_state: dict | None = None
    started_at = time.perf_counter()

    async def execute() -> None:
        nonlocal final_state
        async with (
            meta_mysql_client_manager.session_factory() as meta_session,
            dw_mysql_client_manager.session_factory() as dw_session,
        ):
            context = build_context(meta_session, dw_session)
            state = DataAgentState(query=case["question"])
            async for mode, chunk in graph.astream(
                input=state, context=context, stream_mode=["custom", "values"]
            ):
                if mode == "custom":
                    events.append((time.perf_counter(), chunk))
                else:
                    final_state = chunk

    try:
        await asyncio.wait_for(execute(), timeout=CASE_TIMEOUT_SECONDS)
        result.finished = True
    except asyncio.TimeoutError:
        result.error = f"超时（>{CASE_TIMEOUT_SECONDS}s）"
    except Exception as exc:  # noqa: BLE001
        result.error = f"{type(exc).__name__}: {exc}"
    finally:
        result.latency = time.perf_counter() - started_at
        llm.callbacks = None

    result.input_tokens = handler.input_tokens
    result.output_tokens = handler.output_tokens
    result.llm_calls = handler.calls

    # 从进度事件推导：是否触发校正、是否执行成功、各节点耗时
    running_at: dict[str, float] = {}
    for timestamp, event in events:
        step = event.get("step")
        status = event.get("status")
        if not step:
            continue
        if status == "running":
            running_at[step] = timestamp
        elif status == "success" and step in running_at:
            result.node_durations[step] = timestamp - running_at.pop(step)
        if step == "校正SQL" and status == "running":
            result.corrected = True
        if step == "复核空结果" and status == "running":
            result.empty_reviewed = True

    result.first_pass = result.finished and not result.corrected
    result.sql_success = any(event.get("type") == "result" for _, event in events)
    for _, event in events:
        if event.get("type") == "result":
            data = event.get("data")
            result.row_count = len(data) if isinstance(data, list) else 0

    # 召回命中率：对比期望字段/指标与召回阶段的结果
    if final_state:
        retrieved_columns = {
            column.id for column in final_state.get("retrieved_column_infos") or []
        }
        retrieved_metrics = {
            metric.name for metric in final_state.get("retrieved_metric_infos") or []
        }
        result.column_hit, result.missing_columns = hit_rate(
            case.get("expect_columns") or [], retrieved_columns
        )
        result.metric_hit, result.missing_metrics = hit_rate(
            case.get("expect_metrics") or [], retrieved_metrics
        )
        result.sql = (final_state.get("sql") or "").strip()

    return result


def average(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(ratio * (len(ordered) - 1))))
    return ordered[index]


def build_summary(results: list[CaseResult]) -> dict:
    """汇总整体指标"""

    finished = [item for item in results if item.finished]
    latencies = [item.latency for item in finished]
    column_hits = [item.column_hit for item in results if item.column_hit is not None]
    metric_hits = [item.metric_hit for item in results if item.metric_hit is not None]

    node_totals: dict[str, list[float]] = {}
    for item in finished:
        for step, duration in item.node_durations.items():
            node_totals.setdefault(step, []).append(duration)

    total_input = sum(item.input_tokens for item in results)
    total_output = sum(item.output_tokens for item in results)
    total_calls = sum(item.llm_calls for item in results)
    total_tokens = total_input + total_output

    return {
        "case_count": len(results),
        "finished_count": len(finished),
        "sql_success_count": sum(1 for item in results if item.sql_success),
        "first_pass_count": sum(1 for item in results if item.first_pass),
        "non_empty_count": sum(1 for item in results if item.row_count > 0),
        "column_hit_avg": average(column_hits),
        "metric_hit_avg": average(metric_hits),
        "latency_avg": average(latencies),
        "latency_p50": percentile(latencies, 0.5),
        "latency_p95": percentile(latencies, 0.95),
        "node_avg": {step: average(values) for step, values in node_totals.items()},
        "tokens_total": total_tokens,
        "tokens_input": total_input,
        "tokens_output": total_output,
        "tokens_avg": (total_tokens / len(results)) if results else None,
        "llm_calls_total": total_calls,
        "llm_calls_avg": (total_calls / len(results)) if results else None,
    }


def format_percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def format_seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}s"


def format_number(value: float | None, digits: int = 0) -> str:
    return "—" if value is None else f"{value:,.{digits}f}"


def render_report(summary: dict, results: list[CaseResult], source: Path) -> str:
    """把评测结果渲染成 Markdown 报告"""

    lines: list[str] = []
    lines.append("# 问数智能体评测报告")
    lines.append("")
    lines.append(f"- 评测时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 评测集：`{source.relative_to(PROJECT_ROOT).as_posix()}`")
    lines.append(f"- 用例数量：{summary['case_count']}")
    lines.append(f"- 模型：`{llm.model_name if hasattr(llm, 'model_name') else 'unknown'}`")
    lines.append("")

    lines.append("## 一、核心指标")
    lines.append("")
    lines.append("| 指标 | 数值 | 说明 |")
    lines.append("| --- | --- | --- |")
    lines.append(
        f"| SQL 一次通过率 | {format_percent(summary['first_pass_count'] / summary['case_count'])} "
        f"| 未触发 SQL 校正，直接执行成功 |"
    )
    lines.append(
        f"| SQL 最终执行成功率 | {format_percent(summary['sql_success_count'] / summary['case_count'])} "
        f"| 含校正后执行成功 |"
    )
    lines.append(
        f"| 召回结果非空率 | {format_percent(summary['non_empty_count'] / summary['case_count'])} "
        f"| 返回了至少一行数据 |"
    )
    lines.append(f"| 期望字段召回命中率 | {format_percent(summary['column_hit_avg'])} | 召回阶段覆盖期望字段的比例 |")
    lines.append(f"| 期望指标召回命中率 | {format_percent(summary['metric_hit_avg'])} | 召回阶段覆盖期望指标的比例 |")
    lines.append(f"| 端到端平均耗时 | {format_seconds(summary['latency_avg'])} | 单条问题全流程 |")
    lines.append(f"| 耗时 P50 / P95 | {format_seconds(summary['latency_p50'])} / {format_seconds(summary['latency_p95'])} | 分位耗时 |")
    lines.append(f"| 单次平均 Token | {format_number(summary['tokens_avg'])} | 输入 {summary['tokens_input']:,} / 输出 {summary['tokens_output']:,} |")
    lines.append(f"| 单次平均 LLM 调用 | {format_number(summary['llm_calls_avg'], 1)} 次 | 合计 {summary['llm_calls_total']} 次 |")
    lines.append("")

    lines.append("## 二、各节点平均耗时")
    lines.append("")
    lines.append("| 节点 | 平均耗时 |")
    lines.append("| --- | --- |")
    for step, duration in sorted(
        summary["node_avg"].items(), key=lambda item: item[1] or 0, reverse=True
    ):
        lines.append(f"| {step} | {format_seconds(duration)} |")
    lines.append("")

    lines.append("## 三、用例明细")
    lines.append("")
    lines.append("| 用例 | 问题 | 一次通过 | 执行成功 | 空结果复核 | 行数 | 耗时 | Token | 字段命中 | 指标命中 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for item in results:
        lines.append(
            f"| {item.case_id} | {item.question} | "
            f"{'✅' if item.first_pass else '❌'} | "
            f"{'✅' if item.sql_success else '❌'} | "
            f"{'🔁' if item.empty_reviewed else '—'} | "
            f"{item.row_count} | {item.latency:.1f}s | "
            f"{item.input_tokens + item.output_tokens} | "
            f"{format_percent(item.column_hit)} | {format_percent(item.metric_hit)} |"
        )
    lines.append("")

    failures = [item for item in results if not item.sql_success or item.error]
    if failures:
        lines.append("## 四、失败与异常明细")
        lines.append("")
        for item in failures:
            reason = item.error or "未返回查询结果"
            lines.append(f"- **{item.case_id}** {item.question} → {reason}")
        lines.append("")

    misses = [item for item in results if item.missing_columns or item.missing_metrics]
    if misses:
        lines.append("## 五、召回缺失明细（可用于优化提示词与别名配置）")
        lines.append("")
        for item in misses:
            if item.missing_columns:
                lines.append(f"- **{item.case_id}** 缺字段：{', '.join(item.missing_columns)}")
            if item.missing_metrics:
                lines.append(f"- **{item.case_id}** 缺指标：{', '.join(item.missing_metrics)}")
        lines.append("")

    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="问数智能体评测")
    parser.add_argument("--golden-set", type=Path, default=DEFAULT_GOLDEN_SET)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--limit", type=int, default=None, help="只跑前 N 条用例")
    parser.add_argument("--only", default=None, help="只跑指定用例，逗号分隔，例如 Q04,Q05")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()

    config = OmegaConf.load(args.golden_set)
    cases = list(config.cases)
    if args.only:
        wanted = {item.strip().upper() for item in args.only.split(",") if item.strip()}
        cases = [case for case in cases if str(case["id"]).upper() in wanted]
    if args.limit:
        cases = cases[: args.limit]

    # 评测会访问 MySQL / Qdrant / Elasticsearch / Embedding
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()
    qdrant_client_manager.init()
    es_client_manager.init()
    embedding_client_manager.init()

    results: list[CaseResult] = []
    try:
        for index, case in enumerate(cases, start=1):
            print(f"[{index}/{len(cases)}] {case['id']} {case['question']}")
            item = await run_case(case)
            print(
                f"    执行成功={item.sql_success} 一次通过={item.first_pass} "
                f"行数={item.row_count} 耗时={item.latency:.1f}s "
                f"token={item.input_tokens + item.output_tokens}"
            )
            results.append(item)
    finally:
        await qdrant_client_manager.close()
        await es_client_manager.close()
        await meta_mysql_client_manager.close()
        await dw_mysql_client_manager.close()

    summary = build_summary(results)

    report = render_report(summary, results, args.golden_set)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")

    payload = {
        "summary": summary,
        "results": [item.__dict__ for item in results],
    }
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )

    print()
    print("=" * 60)
    print(f"SQL 一次通过率      : {format_percent(summary['first_pass_count'] / summary['case_count'])}")
    print(f"SQL 最终执行成功率  : {format_percent(summary['sql_success_count'] / summary['case_count'])}")
    print(f"字段召回命中率      : {format_percent(summary['column_hit_avg'])}")
    print(f"指标召回命中率      : {format_percent(summary['metric_hit_avg'])}")
    print(f"端到端平均耗时      : {format_seconds(summary['latency_avg'])}")
    print(f"单次平均 Token      : {format_number(summary['tokens_avg'])}")
    print(f"报告已写入          : {args.output}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
