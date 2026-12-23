"""Operation catalog API — what KooRemapper can do + each op's arg schema.

Read-only and not user-specific, but still requires auth (consistent surface).
Feeds the frontend catalog browser / auto-form and the MCP describe_operation tool.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.models import User
from app.runner import catalog, confine
from app.shared.auth import get_current_user
from app.shared.responses import ok

router = APIRouter(tags=["operations"])


@router.get("/operations")
async def list_operations(_user: User = Depends(get_current_user)):
    return ok(catalog.list_operations())


@router.get("/operations/{op}")
async def describe_operation(op: str, _user: User = Depends(get_current_user)):
    entry = catalog.get_operation(op)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"알 수 없는 오퍼레이션: {op}")
    return ok({**entry, "args_schema": catalog.args_json_schema(op)})


class ValidateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    args: dict[str, Any] = Field(default_factory=dict, description="잡 생성(POST /sessions/{id}/jobs)에 보낼 인자 그대로")


@router.post("/operations/{op}/validate")
async def validate_operation(op: str, body: ValidateBody, _user: User = Depends(get_current_user)):
    """인자를 내기 전에 서버 검사만 돌린다 — 잡 생성이 422 로 거절하는 인자 검사(`kooremapper_core.catalog.validate_args` — 꼴 ·
    필수 · enum · pattern · 모르는 인자)와 세션 폴더 밖 경로 검사(`confine.outside_args`)다. 콘솔의 키를 아는 편집기가 제출 전에 부른다(편집기의 모르는 키 · 꼴 의심은 경고일
    뿐이고, 막는 것은 여기서 나온 오류뿐이다). 세션 · 파일 · gmsh · 인클루드 검사는 잡 생성 때 그대로 한다. 읽기만 한다 — MCP 도구는 없다
    (run_operation 이 같은 검사를 거친다)."""
    entry = catalog.get_operation(op)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"알 수 없는 오퍼레이션: {op}")
    errs = catalog.validate_args(op, body.args)
    if entry.get("invocation") != "external":
        errs = [*errs, *(f"세션 폴더 밖을 가리킵니다: {b} — {confine.RULE}" for b in confine.outside_args(body.args))]
    return ok({"operation": op, "valid": not errs, "errors": errs},
              message="인자 검사 통과" if not errs else f"인자 검증 실패 {len(errs)}건")


# ★2026-10-14 — **물어볼 곳이 없어졌다.** 제출이 SmartTwinMCP(:5013)로 옮겨졌고, 그쪽
# `fullangle_drop_simulation` 은 각도를 **피보나치 N개**로만 받는다(`num_angles`). 프리셋을
# 내주던 :5012 의 `smarttwin_scenario_options` 는 쓰지 않는다.
#
# 그래서 빈 목록을 돌려주는데, **빈 목록만 돌려주지는 않는다** — 빈 목록은 "프리셋이 없다"
# 처럼 보이는데 실제로는 "이번 판에서 프리셋이라는 개념이 없다" 다. 사유를 같이 보낸다.
@router.get("/stcx/options")
async def stcx_options(_user: User = Depends(get_current_user)):
    """각도 프리셋 목록 — 이번 판에서는 **비어 있고, 왜 비었는지**를 함께 돌려준다."""
    return ok({
        "available": False,
        "reason": "presets_not_supported",
        "detail": "stcx 제출이 SmartTwinMCP 로 옮겨졌습니다 — 각도는 방향 수(num_directions)로만"
                  " 정합니다. 프리셋·육면체·스윕·각도 파일은 다음 판입니다.",
        "presets": [],
        "catalog": "",
    })
