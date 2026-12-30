"""金额列 Float -> Numeric(12, 2)

Revision ID: f1a2b3c4d5e6
Revises: d43329a7aba3
Create Date: 2026-12-30

注意：MySQL 上 Float 转 DECIMAL(12,2) 会按四舍五入保留两位小数，
执行前请备份数据库。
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


def upgrade() -> None:
    for table, column, nullable in _COLUMNS:
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sa.Float(),
                type_=sa.Numeric(12, 2),
                existing_nullable=nullable,
            )


def downgrade() -> None:
    for table, column, nullable in _COLUMNS:
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sa.Numeric(12, 2),
                type_=sa.Float(),
                existing_nullable=nullable,
            )
