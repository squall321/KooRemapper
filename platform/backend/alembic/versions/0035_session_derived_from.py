# 세션 계보 칸 — 이월 계획으로 지은 파생 세션이 어느 세션에서 왔나(DF-RL1 · sessions.derived_from)
"""CAD 개정 따라가기 DF-RL1(포털 이월 계약 v1.7 §1 · 계획 docs/01-plan/features/cad-revision-loop-1212.plan.md §2.1).

사용자 결정(12-12 DF-RL 묻는 것 여덟의 1 · 6 · 12-14 이름 넷) — 파생 연산이 지은 세션에 계보를 남긴다. 칸 이름은 `sessions.derived_from`
(JSONB — session_id · plan_key · step_forge_project · at · by · state)이다. 파생이 아닌 세션은 null 이다. 계보 읽기(앞 세션의 파생 목록)가
`derived_from->>'session_id'` 로 찾으므로 그 식에 색인을 둔다. null 허용 칸이라 옛 코드가 그대로 돈다(새 파일 종류 carryover 는
kind 칸에 CHECK 가 없어 이관이 필요 없다).

Revision ID: 0035_session_derived_from
Revises: 0034_onto_keyed_at
Create Date: 2026-12-19
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0035_session_derived_from"
down_revision = "0034_onto_keyed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("derived_from", JSONB(), nullable=True))
    op.create_index("ix_sessions_derived_from_session", "sessions", [sa.text("(derived_from->>'session_id')")])


def downgrade() -> None:
    op.drop_index("ix_sessions_derived_from_session", table_name="sessions")
    op.drop_column("sessions", "derived_from")
