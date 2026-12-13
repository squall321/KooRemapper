# 사용자 로그인 토큰 판(token_version) — 비밀번호를 바꾸면 올려 옛 JWT 를 끊는다(PAT 는 그대로)
"""비밀번호를 바꾸거나 관리자가 재설정해도 옛 JWT 가 만료(기본 12시간)까지 살았다(덱 계약 P1-10 ⑤). JWT 에 이 판을 싣고 다르면
거절한다(사용자 결정 12-03 B7 「JWT 만 끊는다」 — 발급해 둔 PAT 는 게이트웨이 · 포털 연결이라 그대로 둔다). 기본 0 이라 판을
싣지 않은 옛 JWT 는 판이 올라가기 전까지 그대로 통한다.

Revision ID: 0031_user_token_version
Revises: 0030_recipe_replaced_by
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0031_user_token_version"
down_revision = "0030_recipe_replaced_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("users", "token_version")
