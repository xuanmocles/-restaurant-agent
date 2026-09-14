"""
空结果复核节点

SQL 校验（EXPLAIN）只能保证语法与表字段存在，无法发现“执行成功但结果为空”
这类静默错误，例如把存文本 'Q1' 的列与数字 1 比较。

本节点在结果为空时触发一次复核：把候选表的真实取值示例、原 SQL 与用户问题
一起交给模型，要求它重点检查过滤条件的取值格式并做最小修正。
只复核一次，避免流程死循环。
"""

import yaml
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.joins import build_join_hints
from app.agent.llm import llm
from app.agent.state import DataAgentState
from app.core.log import logger
from app.prompt.prompt_loader import load_prompt


async def review_empty_result(
    state: DataAgentState, runtime: Runtime[DataAgentContext]
):
    """结果为空时复核过滤条件的取值格式，并输出修正后的 SQL"""

    writer = runtime.stream_writer
    step = "复核空结果"
    writer({"type": "progress", "step": step, "status": "running"})

    try:
        query = state["query"]
        sql = state["sql"]
        table_infos = state["table_infos"]
        metric_infos = state["metric_infos"]

        prompt = PromptTemplate(
            template=load_prompt("review_empty_result"),
            input_variables=["query", "sql", "table_infos", "metric_infos", "join_hints"],
        )
        # 复核输出仍然是一条纯 SQL
        output_parser = StrOutputParser()
        chain = prompt | llm | output_parser

        result = await chain.ainvoke(
            {
                "query": query,
                "sql": sql,
                "table_infos": yaml.dump(
                    table_infos, allow_unicode=True, sort_keys=False
                ),
                "metric_infos": yaml.dump(
                    metric_infos, allow_unicode=True, sort_keys=False
                ),
                "join_hints": build_join_hints(table_infos),
            }
        )

        logger.info(f"空结果复核后的SQL：{result}")
        writer({"type": "progress", "step": step, "status": "success"})
        return {"sql": result, "empty_retried": True}
    except Exception as e:
        logger.error(f"{step} failed: {e}")
        writer({"type": "progress", "step": step, "status": "error"})
        # 复核失败不应让整次问数失败：保留原 SQL，交由后续流程结束
        return {"empty_retried": True}
