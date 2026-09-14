"""
门店经营数仓造数脚本

按 docs/domain-design.md 的定义生成 restaurant_dw 的维度与事实数据。

设计要点：
1. 固定随机种子，保证每次生成的数据一致，便于复现问题与回归测试；
2. 数据带有真实规律：周末/节假日客流更高、门店之间有量级差异、
   外卖约占三成、个别门店存在明显下滑的异常月份；
3. 支持三种运行方式：
   - 默认：连接 MySQL 直接批量写入 restaurant_dw
   - --dry-run：只生成 14 天数据并打印统计，不写库
   - --emit-sql <path>：把完整数据导出为 SQL 文件

使用方式：
    uv run python -m app.scripts.generate_dw_data --dry-run
    uv run python -m app.scripts.generate_dw_data
    uv run python -m app.scripts.generate_dw_data --emit-sql docker/mysql/dw_data.sql
"""

from __future__ import annotations

import argparse
import asyncio
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import Column, Integer, MetaData, Numeric, String, Table, insert
from sqlalchemy.ext.asyncio import create_async_engine

from app.conf.app_config import app_config

# ---------------------------------------------------------------------------
# 领域基础数据（与 docs/domain-design.md 保持一致）
# ---------------------------------------------------------------------------

# (store_id, store_name, city, province, region, store_type, open_date, status)
STORES = [
    ("S001", "上海静安店", "上海", "上海市", "华东", "直营", "2018-05-18", "营业"),
    ("S002", "上海浦东店", "上海", "上海市", "华东", "直营", "2019-09-01", "营业"),
    ("S003", "杭州西湖店", "杭州", "浙江省", "华东", "加盟", "2020-03-12", "营业"),
    ("S004", "南京新街口店", "南京", "江苏省", "华东", "直营", "2021-06-06", "营业"),
    ("S005", "广州天河店", "广州", "广东省", "华南", "直营", "2019-11-23", "营业"),
    ("S006", "深圳南山店", "深圳", "广东省", "华南", "加盟", "2022-01-15", "营业"),
    ("S007", "北京国贸店", "北京", "北京市", "华北", "直营", "2018-10-01", "营业"),
    ("S008", "成都春熙路店", "成都", "四川省", "西南", "加盟", "2022-08-08", "营业"),
    ("S009", "苏州工业园店", "苏州", "江苏省", "华东", "加盟", "2023-04-20", "停业"),
]

# 一级品类 -> 二级品类列表
CATEGORY_TREE = {
    "热菜": ["川菜", "粤菜", "家常菜"],
    "凉菜": ["凉拌菜", "卤味"],
    "汤品": ["例汤", "炖汤"],
    "主食": ["米饭面食", "点心"],
    "饮品": ["茶饮", "果汁"],
    "甜品": ["中式甜品", "西式甜品"],
    "小吃": ["特色小吃", "炸物"],
    "酒水": ["啤酒", "白酒"],
}

# (菜品名, 二级品类, 标价, 是否招牌菜)
DISHES = [
    ("宫保鸡丁", "川菜", 48.00, 1),
    ("水煮牛肉", "川菜", 68.00, 0),
    ("麻婆豆腐", "川菜", 32.00, 0),
    ("白切鸡", "粤菜", 58.00, 1),
    ("豉汁蒸排骨", "粤菜", 42.00, 0),
    ("清蒸鲈鱼", "粤菜", 78.00, 0),
    ("番茄炒蛋", "家常菜", 26.00, 0),
    ("红烧肉", "家常菜", 52.00, 1),
    ("青椒肉丝", "家常菜", 34.00, 0),
    ("凉拌黄瓜", "凉拌菜", 18.00, 0),
    ("口水鸡", "凉拌菜", 38.00, 0),
    ("蒜泥白肉", "凉拌菜", 36.00, 0),
    ("卤水拼盘", "卤味", 46.00, 0),
    ("卤鸡爪", "卤味", 22.00, 0),
    ("玉米排骨汤", "例汤", 32.00, 0),
    ("紫菜蛋花汤", "例汤", 18.00, 0),
    ("老火靓汤", "炖汤", 42.00, 0),
    ("花胶鸡汤", "炖汤", 88.00, 1),
    ("扬州炒饭", "米饭面食", 28.00, 0),
    ("牛肉炒面", "米饭面食", 32.00, 0),
    ("白米饭", "米饭面食", 3.00, 0),
    ("虾饺皇", "点心", 26.00, 1),
    ("流沙包", "点心", 18.00, 0),
    ("叉烧包", "点心", 16.00, 0),
    ("柠檬茶", "茶饮", 16.00, 0),
    ("珍珠奶茶", "茶饮", 18.00, 0),
    ("茉莉花茶", "茶饮", 12.00, 0),
    ("鲜榨橙汁", "果汁", 22.00, 0),
    ("西瓜汁", "果汁", 20.00, 0),
    ("杨枝甘露", "中式甜品", 24.00, 1),
    ("红豆沙", "中式甜品", 14.00, 0),
    ("提拉米苏", "西式甜品", 28.00, 0),
    ("芝士蛋糕", "西式甜品", 26.00, 0),
    ("炸鸡翅", "炸物", 28.00, 0),
    ("薯条", "炸物", 16.00, 0),
    ("春卷", "特色小吃", 18.00, 0),
    ("煎饺", "特色小吃", 20.00, 0),
    ("烤羊肉串", "特色小吃", 30.00, 0),
    ("青岛啤酒", "啤酒", 12.00, 0),
    ("精酿原浆", "啤酒", 28.00, 0),
    ("茅台迎宾酒", "白酒", 168.00, 0),
    ("五粮春", "白酒", 128.00, 0),
    ("酸菜鱼", "川菜", 78.00, 1),
    ("回锅肉", "川菜", 42.00, 0),
    ("烧鹅", "粤菜", 68.00, 0),
    ("干锅花菜", "家常菜", 38.00, 0),
    ("拍黄瓜", "凉拌菜", 16.00, 0),
    ("瑶柱蒸蛋", "点心", 22.00, 0),
]

# 不同品类的成本率区间，用于制造有差异的毛利率
COST_RATIO = {
    "川菜": (0.32, 0.42),
    "粤菜": (0.40, 0.55),
    "家常菜": (0.28, 0.38),
    "凉拌菜": (0.20, 0.30),
    "卤味": (0.42, 0.52),
    "例汤": (0.25, 0.35),
    "炖汤": (0.45, 0.60),
    "米饭面食": (0.22, 0.32),
    "点心": (0.35, 0.48),
    "茶饮": (0.15, 0.25),
    "果汁": (0.28, 0.38),
    "中式甜品": (0.30, 0.42),
    "西式甜品": (0.38, 0.50),
    "炸物": (0.40, 0.52),
    "特色小吃": (0.35, 0.48),
    "啤酒": (0.60, 0.72),
    "白酒": (0.70, 0.82),
}

CHANNELS = ["堂食", "堂食", "堂食", "堂食", "外卖", "外卖", "自取"]
ORDER_STATUS = ["已完成"] * 92 + ["已取消"] * 5 + ["已退款"] * 3
MEMBER_LEVELS = ["普通"] * 45 + ["白银"] * 30 + ["黄金"] * 18 + ["铂金"] * 7
GENDERS = ["男", "女"]

# 故意制造的经营异常：S005 在 2024-09 明显下滑
ANOMALIES = {("S005", "2024-09"): 0.55}


@dataclass
class GenOptions:
    """造数参数"""

    start_date: date = date(2024, 1, 1)
    end_date: date = date(2025, 6, 30)
    scale: float = 1.0
    seed: int = 20240601
    day_limit: int | None = None


# ---------------------------------------------------------------------------
# 维度数据生成
# ---------------------------------------------------------------------------


def build_dim_store() -> list[dict]:
    return [
        {
            "store_id": row[0],
            "store_name": row[1],
            "city": row[2],
            "province": row[3],
            "region": row[4],
            "store_type": row[5],
            "open_date": row[6],
            "status": row[7],
        }
        for row in STORES
    ]


def build_dim_category() -> list[dict]:
    rows: list[dict] = []
    index = 1
    for parent, children in CATEGORY_TREE.items():
        for child in children:
            rows.append(
                {
                    "category_id": f"C{index:03d}",
                    "category_name": child,
                    "parent_category": parent,
                }
            )
            index += 1
    return rows


def build_dim_dish() -> list[dict]:
    category_by_name = {
        row["category_name"]: row["category_id"] for row in build_dim_category()
    }
    rows: list[dict] = []
    for index, (dish_name, category_name, price, is_signature) in enumerate(
        DISHES, start=1
    ):
        rows.append(
            {
                "dish_id": f"D{index:03d}",
                "dish_name": dish_name,
                "category_id": category_by_name[category_name],
                "price": price,
                "status": "在售" if index % 17 else "停售",
                "is_signature": is_signature,
            }
        )
    return rows


def build_dim_member(rnd: random.Random, options: GenOptions) -> list[dict]:
    rows: list[dict] = []
    start = date(2022, 1, 1)
    span = (options.end_date - start).days
    for index in range(1, 501):
        rows.append(
            {
                "member_id": f"M{index:04d}",
                "member_level": rnd.choice(MEMBER_LEVELS),
                "gender": rnd.choice(GENDERS),
                "register_date": (start + timedelta(days=rnd.randint(0, span))).isoformat(),
            }
        )
    return rows


def build_dim_date(options: GenOptions) -> list[dict]:
    """生成日期维度，包含周信息与简化的节假日标记"""

    holidays = set()
    for year in {options.start_date.year, options.end_date.year}:
        # 简化规则：元旦、劳动节、国庆节，以及春节前后若干天
        holidays.update(
            (
                date(year, 1, 1),
                date(year, 1, 2),
                date(year, 1, 3),
                date(year, 5, 1),
                date(year, 5, 2),
                date(year, 5, 3),
            )
        )
    holidays.update(
        date(2024, 2, 10) + timedelta(days=offset) for offset in range(8)
    )
    holidays.update(
        date(2024, 10, 1) + timedelta(days=offset) for offset in range(7)
    )
    holidays.update(
        date(2025, 1, 28) + timedelta(days=offset) for offset in range(8)
    )
    holidays.update(
        date(2025, 5, 1) + timedelta(days=offset) for offset in range(5)
    )

    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    rows: list[dict] = []
    current = options.start_date
    while current <= options.end_date:
        rows.append(
            {
                "date_id": int(current.strftime("%Y%m%d")),
                "year": current.year,
                "quarter": f"Q{(current.month - 1) // 3 + 1}",
                "month": current.month,
                "week": int(current.strftime("%W")) + 1,
                "day": current.day,
                "weekday": weekdays[current.weekday()],
                "is_weekend": 1 if current.weekday() >= 5 else 0,
                "is_holiday": 1 if current in holidays else 0,
            }
        )
        current += timedelta(days=1)
    return rows


# ---------------------------------------------------------------------------
# 事实数据生成
# ---------------------------------------------------------------------------


def build_facts(
    rnd: random.Random, options: GenOptions
) -> dict[str, list[dict]]:
    """生成订单、订单明细与门店客流三类事实数据"""

    active_stores = [row for row in build_dim_store() if row["status"] == "营业"]
    dishes = build_dim_dish()
    members = build_dim_member(rnd, options)
    dates = build_dim_date(options)
    if options.day_limit:
        dates = dates[: options.day_limit]

    # 预先把品类编号映射到二级品类名，避免在订单循环里反复构建映射表
    category_name_by_id = {
        row["category_id"]: row["category_name"] for row in build_dim_category()
    }

    # 每家门店的客流基数不同，制造门店之间的量级差异
    store_base = {row["store_id"]: rnd.randint(70, 220) for row in active_stores}

    orders: list[dict] = []
    items: list[dict] = []
    traffic_rows: list[dict] = []

    for date_row in dates:
        date_id = date_row["date_id"]
        month_key = f"{date_row['year']:04d}-{date_row['month']:02d}"
        # 周末与节假日的客流放大系数
        day_factor = 1.0
        if date_row["is_weekend"]:
            day_factor += 0.35
        if date_row["is_holiday"]:
            day_factor += 0.45
        # 逐月缓慢增长的小趋势
        month_index = date_row["month"] + (date_row["year"] - 2024) * 12
        trend = 1.0 + (month_index - 1) * 0.006

        for store in active_stores:
            store_id = store["store_id"]
            anomaly = ANOMALIES.get((store_id, month_key), 1.0)
            base = store_base[store_id]

            traffic = int(base * day_factor * trend * anomaly * rnd.uniform(0.85, 1.15))
            table_count = max(1, int(traffic / rnd.uniform(3.0, 3.8)))
            traffic_rows.append(
                {
                    "store_id": store_id,
                    "date_id": date_id,
                    "traffic": traffic,
                    "table_count": table_count,
                }
            )

            order_count = int(
                base / 14 * day_factor * trend * anomaly * options.scale * rnd.uniform(0.8, 1.2)
            )
            for seq in range(1, max(order_count, 1) + 1):
                channel = rnd.choice(CHANNELS)
                status = rnd.choice(ORDER_STATUS)
                is_dine_in = channel == "堂食"
                guest_count = rnd.choices([2, 3, 4, 5, 6], weights=[30, 28, 22, 12, 8])[0] if is_dine_in else 0
                member_id = rnd.choice(members)["member_id"] if rnd.random() < 0.55 else None
                table_id = f"A{rnd.randint(1, 30):02d}" if is_dine_in else None
                order_id = f"ORD{date_id}{store_id[1:]}{seq:04d}"

                chosen_dishes = rnd.sample(dishes, rnd.choices([1, 2, 3, 4], weights=[15, 40, 32, 13])[0])
                order_amount = 0.0
                for dish in chosen_dishes:
                    quantity = rnd.choices([1, 2, 3], weights=[70, 22, 8])[0]
                    amount = round(float(dish["price"]) * quantity, 2)
                    ratio = rnd.uniform(
                        *COST_RATIO[category_name_by_id[dish["category_id"]]]
                    )
                    items.append(
                        {
                            "order_id": order_id,
                            "dish_id": dish["dish_id"],
                            "quantity": quantity,
                            "amount": amount,
                            "cost_amount": round(amount * ratio, 2),
                        }
                    )
                    order_amount += amount

                discount = round(order_amount * rnd.choice([0, 0, 0, 0.05, 0.1]), 2)
                orders.append(
                    {
                        "order_id": order_id,
                        "store_id": store_id,
                        "date_id": date_id,
                        "member_id": member_id,
                        "channel": channel,
                        "order_status": status,
                        "total_amount": round(order_amount - discount, 2),
                        "discount_amount": discount,
                        "guest_count": guest_count,
                        "table_id": table_id,
                    }
                )

    return {
        "dim_store": build_dim_store(),
        "dim_category": build_dim_category(),
        "dim_dish": dishes,
        "dim_member": members,
        "dim_date": build_dim_date(options),
        "fact_order": orders,
        "fact_order_item": items,
        "fact_store_traffic": traffic_rows,
    }


# ---------------------------------------------------------------------------
# 输出：直接入库 / 导出 SQL
# ---------------------------------------------------------------------------

metadata = MetaData()

TABLE_DEFINITIONS = {
    "dim_store": Table(
        "dim_store",
        metadata,
        Column("store_id", String(20), primary_key=True),
        Column("store_name", String(100)),
        Column("city", String(50)),
        Column("province", String(50)),
        Column("region", String(20)),
        Column("store_type", String(20)),
        Column("open_date", String(10)),
        Column("status", String(20)),
    ),
    "dim_category": Table(
        "dim_category",
        metadata,
        Column("category_id", String(20), primary_key=True),
        Column("category_name", String(50)),
        Column("parent_category", String(50)),
    ),
    "dim_dish": Table(
        "dim_dish",
        metadata,
        Column("dish_id", String(20), primary_key=True),
        Column("dish_name", String(100)),
        Column("category_id", String(20)),
        Column("price", Numeric(10, 2)),
        Column("status", String(20)),
        Column("is_signature", Integer),
    ),
    "dim_member": Table(
        "dim_member",
        metadata,
        Column("member_id", String(20), primary_key=True),
        Column("member_level", String(20)),
        Column("gender", String(10)),
        Column("register_date", String(10)),
    ),
    "dim_date": Table(
        "dim_date",
        metadata,
        Column("date_id", Integer, primary_key=True),
        Column("year", Integer),
        Column("quarter", String(2)),
        Column("month", Integer),
        Column("week", Integer),
        Column("day", Integer),
        Column("weekday", String(10)),
        Column("is_weekend", Integer),
        Column("is_holiday", Integer),
    ),
    "fact_order": Table(
        "fact_order",
        metadata,
        Column("order_id", String(30), primary_key=True),
        Column("store_id", String(20)),
        Column("date_id", Integer),
        Column("member_id", String(20)),
        Column("channel", String(20)),
        Column("order_status", String(20)),
        Column("total_amount", Numeric(12, 2)),
        Column("discount_amount", Numeric(12, 2)),
        Column("guest_count", Integer),
        Column("table_id", String(20)),
    ),
    "fact_order_item": Table(
        "fact_order_item",
        metadata,
        Column("order_id", String(30), primary_key=True),
        Column("dish_id", String(20), primary_key=True),
        Column("quantity", Integer),
        Column("amount", Numeric(12, 2)),
        Column("cost_amount", Numeric(12, 2)),
    ),
    "fact_store_traffic": Table(
        "fact_store_traffic",
        metadata,
        Column("store_id", String(20), primary_key=True),
        Column("date_id", Integer, primary_key=True),
        Column("traffic", Integer),
        Column("table_count", Integer),
    ),
}

# 写入顺序：先维度后事实，避免外键约束（当前未建外键，但保持良好习惯）
INSERT_ORDER = [
    "dim_store",
    "dim_category",
    "dim_dish",
    "dim_member",
    "dim_date",
    "fact_order",
    "fact_order_item",
    "fact_store_traffic",
]


async def insert_to_mysql(data: dict[str, list[dict]], url: str, batch_size: int = 2000):
    """批量写入 MySQL，按表分批提交，降低单条事务压力"""

    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            for table_name in INSERT_ORDER:
                rows = data[table_name]
                table = TABLE_DEFINITIONS[table_name]
                for start in range(0, len(rows), batch_size):
                    await conn.execute(insert(table), rows[start : start + batch_size])
                print(f"  已写入 {table_name}: {len(rows)} 行")
    finally:
        await engine.dispose()


def emit_sql(data: dict[str, list[dict]], path: Path, batch_size: int = 500):
    """把生成结果导出为 SQL 文件，便于 docker init 或手工导入"""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        file.write("SET NAMES utf8mb4;\nUSE restaurant_dw;\n\n")
        for table_name in INSERT_ORDER:
            rows = data[table_name]
            if not rows:
                continue
            columns = list(rows[0].keys())
            column_text = ", ".join(columns)
            for start in range(0, len(rows), batch_size):
                batch = rows[start : start + batch_size]
                values = ",\n".join(
                    "(" + ", ".join(sql_literal(row[column]) for column in columns) + ")"
                    for row in batch
                )
                file.write(
                    f"INSERT INTO {table_name} ({column_text}) VALUES\n{values};\n"
                )
            file.write("\n")
    print(f"已导出 SQL：{path}")


def sql_literal(value) -> str:
    """把 Python 值转成 SQL 字面量，字符串做单引号转义"""

    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def summarize(data: dict[str, list[dict]]):
    """打印各表数据规模与样例行，便于 dry-run 检查"""

    print("数据统计：")
    for table_name in INSERT_ORDER:
        print(f"  {table_name:<20} {len(data[table_name]):>8} 行")
    print("\n样例（fact_order）：")
    for row in data["fact_order"][:3]:
        print("  ", row)
    print("\n样例（fact_order_item）：")
    for row in data["fact_order_item"][:3]:
        print("  ", row)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="restaurant_dw 造数脚本")
    # 默认值直接取自 conf/app_config.yaml 的 db_dw 配置，避免脚本与项目配置不一致
    parser.add_argument("--host", default=app_config.db_dw.host, help="MySQL 主机")
    parser.add_argument("--port", type=int, default=app_config.db_dw.port, help="MySQL 端口")
    parser.add_argument("--user", default=app_config.db_dw.user, help="MySQL 用户")
    parser.add_argument("--password", default=app_config.db_dw.password, help="MySQL 密码")
    parser.add_argument(
        "--database", default=app_config.db_dw.database, help="目标数据库"
    )
    parser.add_argument("--scale", type=float, default=1.0, help="订单量缩放系数")
    parser.add_argument("--seed", type=int, default=20240601, help="随机种子")
    parser.add_argument("--dry-run", action="store_true", help="只生成少量数据并打印统计")
    parser.add_argument("--emit-sql", type=Path, default=None, help="导出 SQL 文件路径")
    return parser.parse_args()


def main():
    args = parse_args()
    options = GenOptions(
        scale=args.scale,
        seed=args.seed,
        day_limit=14 if args.dry_run else None,
    )
    rnd = random.Random(options.seed)
    data = build_facts(rnd, options)

    if args.dry_run or args.emit_sql:
        summarize(data)

    if args.emit_sql:
        emit_sql(data, args.emit_sql)
        return

    if args.dry_run:
        print("\n当前为 dry-run 模式，未写入数据库。")
        return

    url = (
        f"mysql+asyncmy://{args.user}:{args.password}"
        f"@{args.host}:{args.port}/{args.database}?charset=utf8mb4"
    )
    print(f"开始写入 {args.database} ...")
    asyncio.run(insert_to_mysql(data, url))
    print("造数完成。")


if __name__ == "__main__":
    main()
