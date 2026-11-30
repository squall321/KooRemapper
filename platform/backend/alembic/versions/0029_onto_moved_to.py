# 허브 거울 행의 간 곳(moved_to) — SP 키트 2026-11-28: 허브가 타입을 합치면(다른 타입으로 옮기기) 옛 타입 행을 비활성으로 두고 간 곳을 남긴다
"""SP 코어 키트 2026-11-28 · 규칙 17(계획 docs/01-plan/features/sp-kit-1128.plan.md).

허브가 같은 개념의 두 타입을 합치면 옛 타입의 객체가 식별자(key) 그대로 간 곳(moved_to) 타입으로 간다. 받는 쪽은 간 곳을 먼저 받고,
간 곳에 같은 key 가 온 옛 타입 행을 비활성으로 두며(지우지 않는다) 이 칸에 간 곳을 적는다 — 층 2 가 이 칸을 읽고 우리 것(개정 · 별칭)이
매달린 과제를 관리자에게 알린다(사용자 결정 11-30 「합침과 같게 — 알리고 사람이 옮긴다」). null 허용 칸 하나라 옛 코드가 그대로 돈다.

Revision ID: 0029_onto_moved_to
Revises: 0028_auto_runs
Create Date: 2026-11-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0029_onto_moved_to"
down_revision = "0028_auto_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("onto_objects", sa.Column("moved_to", sa.String(length=80), nullable=True))


def downgrade() -> None:
    op.drop_column("onto_objects", "moved_to")
