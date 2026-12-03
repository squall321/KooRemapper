# 자동 실행이 판정에 쓸 캠페인(campaign_id) — 그 캠페인의 기준값 묶음으로 pass · fail 을 낸다
"""자동 파이프라인 판정은 기준이 없어 늘 unknown 이었다(11-27 「기준 없이 수치만」). 요청에 선택 칸 campaign_id 를 받아 그 캠페인의 기준값
묶음(set_campaign_criteria)으로 판정한다(사용자 결정 12-03 D3). 캠페인을 지우면 칸만 비운다(실행 기록은 남는다 — 판정은 unknown 으로).

Revision ID: 0033_auto_run_campaign
Revises: 0032_change_feed_indexes
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0033_auto_run_campaign"
down_revision = "0032_change_feed_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auto_runs", sa.Column("campaign_id", sa.String(length=26),
                                         sa.ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True))


def downgrade() -> None:
    op.drop_column("auto_runs", "campaign_id")
