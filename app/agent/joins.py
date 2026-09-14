"""
表关联推导工具

只根据“本次过滤后真正传给模型的候选表”推导关联条件，
避免在提示词里硬编码全库表结构——硬编码会让模型使用到
检索与过滤阶段没有选中的表，绕过“只能用给定 schema”的约束。

推导规则：候选表里存在同名的主键字段与外键字段时，视为可关联。
"""


def build_join_hints(table_infos: list[dict]) -> str:
    """根据候选表的主外键字段推导关联条件，返回可直接放进提示词的文本"""

    primary_keys: dict[str, list[str]] = {}
    foreign_keys: list[tuple[str, str]] = []

    for table in table_infos or []:
        table_name = table.get("name")
        for column in table.get("columns") or []:
            column_name = column.get("name")
            role = column.get("role")
            if not table_name or not column_name:
                continue
            if role == "primary_key":
                primary_keys.setdefault(column_name, []).append(table_name)
            elif role == "foreign_key":
                foreign_keys.append((table_name, column_name))

    hints: set[str] = set()
    for table_name, column_name in foreign_keys:
        for target_table in primary_keys.get(column_name, []):
            if target_table != table_name:
                hints.add(f"- {table_name}.{column_name} = {target_table}.{column_name}")

    if not hints:
        return "（候选表之间没有可推导的主外键关联，若需多表查询请依据字段含义谨慎关联）"
    return "\n".join(sorted(hints))
