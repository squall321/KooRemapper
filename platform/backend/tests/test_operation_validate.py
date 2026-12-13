# 인자 미리 검사(POST /operations/{op}/validate) 시험 — 잡 생성이 422 로 거절하는 것과 같은 한 자리(catalog.validate_args)인지, 예제 65 는 통과하는지
"""콘솔 UX 계획 U4 「키를 아는 편집기」 — 편집기의 경고는 브라우저(카탈로그 키 표)에서, 막는 오류는 이 서버 검사에서만 나온다."""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.config import settings
from app.runner import catalog
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


@pytest.fixture(autouse=True)
def _no_ratelimit():
    prev = settings.ratelimit_enabled
    settings.ratelimit_enabled = False
    yield
    settings.ratelimit_enabled = prev


async def test_validate_is_the_job_create_check(db):
    u = await make_user(db)
    try:
        async with client() as c:
            h = auth(u)
            # 예제는 모두 통과(편집기가 「예제 채우기」 로 넣는 인자)
            for name in catalog.operation_names():
                r = await c.post(f"/api/v1/operations/{name}/validate", headers=h,
                                 json={"args": catalog.get_operation(name)["example"]["args"]})
                assert r.status_code == 200 and r.json()["data"] == {"operation": name, "valid": True, "errors": []}, (name, r.text)
            # 거절하는 꼴 — 잡 생성(catalog.validate_args)과 같은 글
            bad = {
                "info": {},                                                    # 필수 빠짐
                "map": {"bent_mesh": "a.k", "flat_mesh": "b.k", "output": "o.k", "bbox_align": "both"},   # enum 밖
                "matdb": {"model": "m.k", "output": "o.k", "frction": 1},      # 구조 op 의 모르는 인자
                "contact": {"config": "model: a.k"},                           # 설정은 묶음
                "postprocess": {"job_key": "stcx-1", "sim_type": "drop"},      # pattern
            }
            for name, args in bad.items():
                r = await c.post(f"/api/v1/operations/{name}/validate", headers=h, json={"args": args})
                d = r.json()["data"]
                assert r.status_code == 200 and d["valid"] is False and d["errors"] == catalog.validate_args(name, args), (name, r.text)
            # 자유 형식 설정의 안쪽은 서버가 재지 않는다(모르는 키는 편집기의 경고 · 바이너리의 D12 경고) — 통과
            r = await c.post("/api/v1/operations/contact/validate", headers=h,
                             json={"args": {"config": {"model": "a.k", "frction": 0.2}}})
            assert r.json()["data"]["valid"] is True, r.text
            # 없는 op · 모르는 칸 · 토큰 없음
            assert (await c.post("/api/v1/operations/nope/validate", headers=h, json={"args": {}})).status_code == 404
            assert (await c.post("/api/v1/operations/info/validate", headers=h, json={"args": {}, "x": 1})).status_code == 422
            assert (await c.post("/api/v1/operations/info/validate", json={"args": {}})).status_code == 401
    finally:
        await drop(u)
