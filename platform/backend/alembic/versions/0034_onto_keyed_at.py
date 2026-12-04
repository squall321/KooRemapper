# 우리 개정 · 별칭 · 코어 다리 사람 선이 지금 key 를 얻은 때(keyed_at) — 허브의 이름 바뀜을 처음 받기 전에 생긴 것만 그 이름 바뀜을 따라간다
"""사용자 결정 12-04 「판이 만들어진 때로 가른다」 · 「코어 다리 사람 선도 같은 규칙으로」(맥락 노트
docs/01-plan/features/finish-all-1203.context-notes.md 11 · 13절).

허브가 과제 A 를 B 로 바꾼 뒤 A 를 다시 쓰면(재사용), 이름 바뀜을 처음 받은 때보다 먼저 생긴 A 의 판 · 별칭만 B 로 따라가고 그 뒤에 생긴
것은 재사용 A 의 것으로 남는다. 리포트의 코어 다리 사람 선(끝이 코어 객체 key)도 같다. 견줄 두 때 — 판 · 별칭 · 사람 선이 지금 key 를
얻은 때(이 칸 셋)와 이름 바뀜을 처음 받은 때(`onto_previous_keys.seen_at` — 이제 다시 받아도 고쳐 쓰지 않는다, `sp_core._rekey`).

이미 있는 값 — 판(우리 dev_revision 행) · 별칭 · 사람 선(`properties.basis` 가 human 인 우리 선)은 **이 마이그레이션 때**로
채운다(보수적으로). 예전 것이 언제 지금 key 를 얻었는지는 믿을 칸이 없다 — 판의 `synced_at` 은 만든 때뿐이고(걷힌 판을 되살리거나 다른
과제에서 옮겨 와도 그대로다) 사람 선의 `synced_at` 도 넣을 때뿐이다(규칙 선을 사람 선으로 올리면 그 규칙 선을 그은 때 · 끝을 새 key 로
옮겨도 그대로). 사람 선의 확정 때(`properties.decided_at` — 앱 시계 글자)도 끝을 옮겨도 그대로다. 짝의 `seen_at` 은 지금 값 그대로 둔다 —
받을 때마다 고쳐 쓰여 처음 받은 때가 아니지만 모두 이 마이그레이션보다 앞이라, 이미 있는 판 · 별칭 · 사람 선을 더 옮기지 않는다(예전
규칙이 남긴 그대로 — 판 · 별칭은 합친 과제 알림에 남고 사람이 옮긴다). 이 뒤에 처음 받는 이름 바뀜에는 이미 있는 것도 따라간다. null
허용 칸 · 기본값 있는 칸이라 옛 코드가 그대로 돈다(이 마이그레이션 뒤 재기동 전에 옛 코드가 만든 판 · 그은 사람 선은 칸이 빈다 — 비면
넣은 때 `synced_at` 으로 본다).

Revision ID: 0034_onto_keyed_at
Revises: 0033_auto_run_campaign
Create Date: 2026-12-04
"""
import sqlalchemy as sa
from alembic import op

revision = "0034_onto_keyed_at"
down_revision = "0033_auto_run_campaign"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("onto_objects", sa.Column("keyed_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE onto_objects SET keyed_at = now() WHERE type_slug = 'dev_revision' AND source = 'dynaforge'")
    # 기본값이 이미 있는 별칭 행을 이 마이그레이션 때로 채운다
    op.add_column("onto_aliases", sa.Column("keyed_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                                            nullable=False))
    # 코어 다리 사람 선 — 허브 선 · 규칙 선은 비운 채 둔다(따라가지 않는다)
    op.add_column("onto_relations", sa.Column("keyed_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE onto_relations SET keyed_at = now() WHERE source = 'dynaforge' AND properties->>'basis' = 'human'")


def downgrade() -> None:
    op.drop_column("onto_relations", "keyed_at")
    op.drop_column("onto_aliases", "keyed_at")
    op.drop_column("onto_objects", "keyed_at")
