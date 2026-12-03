# 내린 레시피의 대신 쓸 레시피(replaced_by) — 이름으로 부른 get · run 이 경고와 함께 싣는다
"""내린 레시피는 찾기에서만 빠지고 이름으로는 재현성을 위해 그대로 돈다(사용자 결정 12-03 D2 「돌되 경고를 싣는다」). 내릴 때 대신 쓸
레시피를 적을 수 있게 칸 하나를 더한다. null 허용 칸 하나라 옛 코드가 그대로 돈다.

Revision ID: 0030_recipe_replaced_by
Revises: 0029_onto_moved_to
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0030_recipe_replaced_by"
down_revision = "0029_onto_moved_to"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recipes", sa.Column("replaced_by", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("recipes", "replaced_by")
