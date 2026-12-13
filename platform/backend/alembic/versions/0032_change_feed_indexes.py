# 바뀐 것 목록(GET /changes)의 시각 칸 색인 — 커서 뒤의 사건을 표마다 시각 범위로 읽는다(리포트 created_at 은 처음부터 있다)
"""바뀐 것 목록은 사건 일곱을 일곱 표의 시각 칸에서 짓는다. 색인이 없어 부를 때마다 일곱 표를 통째로 훑었다(검토 실측 — 파일 20만 ·
잡 5만 · 세션 2만에서 커서가 지금이어도 수십 ms, 처음부터는 수백 ms). 커서 조건을 갈래마다 시각 범위로 풀었고(changes/services.py
`_after`) 여기서 그 범위가 걸릴 색인을 둔다. impact_reports.created_at 은 0001 부터 색인이 있다.

Revision ID: 0032_change_feed_indexes
Revises: 0031_user_token_version
Create Date: 2026-12-03
"""
from alembic import op

revision = "0032_change_feed_indexes"
down_revision = "0031_user_token_version"
branch_labels = None
depends_on = None

_INDEXES = (
    ("ix_sessions_created_at", "sessions", "created_at"),
    ("ix_session_files_created_at", "session_files", "created_at"),
    ("ix_jobs_finished_at", "jobs", "finished_at"),
    ("ix_campaign_runs_ingested_at", "campaign_runs", "ingested_at"),
    ("ix_auto_runs_finished_at", "auto_runs", "finished_at"),
    ("ix_recipe_runs_finished_at", "recipe_runs", "finished_at"),
)


def upgrade() -> None:
    for name, table, col in _INDEXES:
        op.create_index(name, table, [col])


def downgrade() -> None:
    for name, table, _col in reversed(_INDEXES):
        op.drop_index(name, table_name=table)
