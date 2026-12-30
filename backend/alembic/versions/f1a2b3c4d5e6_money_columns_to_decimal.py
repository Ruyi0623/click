"""金额列 Float -> Numeric(12, 2)

Revision ID: f1a2b3c4d5e6
Revises: d43329a7aba3
Create Date: 2026-12-30

注意：MySQL 上 Float 转 DECIMAL(12,2) 会按四舍五入保留两位小数，
执行前请备份数据库。

monthly_budgets / diary_photos / diary_likes / diary_comments 四张表
在模型中存在，但迁移链从未创建（生产库应为 create_all 建表）。
本迁移先用 inspector 判断：表不存在则按模型定义建表（金额列直接用
Numeric(12, 2)），存在则只做列类型变更，保证空库 alembic upgrade head
与已有生产库都能升级。

downgrade 只把金额列类型回退为 Float，不删除上述四张表：无法区分它们
是本迁移建的还是生产库预先存在的，删表会丢数据；保留空表/原表无副作用。
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, None] = "d43329a7aba3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ("couples", "monthly_budget", True),
    ("monthly_budgets", "amount", False),
    ("funds", "target_amount", False),
    ("funds", "current_amount", True),
    ("fund_contributions", "amount", False),
    ("penalties", "amount", True),
    ("transactions", "amount", False),
    ("transactions", "custom_amount", True),
]


def _create_missing_tables(existing: set) -> None:
    """按 models/couple.py、models/diary.py 的定义补建迁移链遗漏的表。"""
    if "monthly_budgets" not in existing:
        op.create_table(
            "monthly_budgets",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "couple_id",
                sa.String(36),
                sa.ForeignKey("couples.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("month", sa.String(7), nullable=False),
            sa.Column("amount", sa.Numeric(12, 2), nullable=False),
            sa.UniqueConstraint("couple_id", "month", name="uq_couple_month"),
        )
    if "diary_photos" not in existing:
        op.create_table(
            "diary_photos",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "diary_id",
                sa.String(36),
                sa.ForeignKey("diaries.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("file_key", sa.String(500), nullable=False),
            sa.Column("thumbnail_key", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
        )
    if "diary_likes" not in existing:
        op.create_table(
            "diary_likes",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "diary_id",
                sa.String(36),
                sa.ForeignKey("diaries.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user_id",
                sa.String(36),
                sa.ForeignKey("users.id"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("diary_id", "user_id"),
        )
    if "diary_comments" not in existing:
        op.create_table(
            "diary_comments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "diary_id",
                sa.String(36),
                sa.ForeignKey("diaries.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user_id",
                sa.String(36),
                sa.ForeignKey("users.id"),
                nullable=False,
            ),
            sa.Column("content", sa.String(500), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
        )


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    _create_missing_tables(existing)
    for table, column, nullable in _COLUMNS:
        if table == "monthly_budgets" and table not in existing:
            continue  # 本迁移刚建表，amount 已是 Numeric(12, 2)
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sa.Float(),
                type_=sa.Numeric(12, 2),
                existing_nullable=nullable,
            )


def downgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table, column, nullable in _COLUMNS:
        if table not in existing:
            continue
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sa.Numeric(12, 2),
                type_=sa.Float(),
                existing_nullable=nullable,
            )
