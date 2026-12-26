# 전각도 케이스의 방향 좌표(경도 · 위도)를 실제 낙하 방향으로 다시 센다 — impact_cases.identity.angle
"""낙하 덱의 초기 속도 방향과 같은 식으로 바로잡은 값(app/reports/parser.py 의 `_angle_vec` · `_angle_lonlat`)을 이미 저장된 케이스에도 적는다.

예전 식은 생성기의 `swap` 표지를 보고 위도와 경도를 바꿔 읽었다. roll 이 90° 를 넘는 묶음(26 방향 세트 등)의 점이 실제 낙하 방향이 아닌 자리에 찍혔고,
swap 이 아닌 묶음도 좌우가 원본 리포트의 지도와 반대였다. 값은 같은 행의 roll · pitch · yaw 에서 다시 세므로 잃는 것이 없다(되돌리면 예전 식의 값이 된다).

Revision ID: 0036_case_direction
Revises: 0035_session_derived_from
Create Date: 2026-12-26
"""
from alembic import op

revision = "0036_case_direction"
down_revision = "0035_session_derived_from"
branch_labels = None
depends_on = None

_ANGLES = """
    SELECT id, (identity->'angle'->>'roll')::float8 AS r, (identity->'angle'->>'pitch')::float8 AS p, coalesce((identity->'angle'->>'yaw')::float8, 0) AS w,
           coalesce((identity->'angle'->>'swap')::boolean, false) AS swap
    FROM impact_cases WHERE jsonb_typeof(identity->'angle'->'roll') = 'number' AND jsonb_typeof(identity->'angle'->'pitch') = 'number'
"""
_WRITE = """
UPDATE impact_cases c SET identity = jsonb_set(c.identity, '{{angle}}', (c.identity->'angle') || jsonb_build_object('lon', d.lon, 'lat', d.lat)) FROM ({rows}) d WHERE c.id = d.id
"""

UP = _WRITE.format(rows=f"""
    SELECT id, CASE WHEN abs(x) < 1e-9 AND abs(z) < 1e-9 THEN 0 WHEN atan2d(x, -z) >= 180 THEN -180 ELSE round(atan2d(x, -z)::numeric, 6)::float8 END AS lon,
           round(asind(greatest(-1, least(1, y)))::numeric, 6)::float8 AS lat
    FROM (SELECT id, sind(r) * sind(w) - cosd(r) * sind(p) * cosd(w) AS x, sind(r) * cosd(w) + cosd(r) * sind(p) * sind(w) AS y, -cosd(r) * cosd(p) AS z FROM ({_ANGLES}) a) v
""")
DOWN = _WRITE.format(rows=f"""
    SELECT id, lon - 360 * floor((lon + 180) / 360) AS lon, greatest(-90, least(90, lat)) AS lat
    FROM (SELECT id, CASE WHEN swap THEN r ELSE p END AS lon, CASE WHEN swap THEN p ELSE r END AS lat FROM ({_ANGLES}) a) v
""")


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
