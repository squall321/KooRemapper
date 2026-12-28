# 억지끼움 REST — 부품 정보 · 설치 정보 검사(읽기)와 pressmap 설정 만들기(세션에 파일로 남긴다)
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import app.runner.catalog  # noqa: F401 — 공유 코어(kooremapper_core)의 경로를 연다
from fastapi import APIRouter, Depends, HTTPException, status
from kooremapper_core.pressfit import config as pressmap
from kooremapper_core.pressfit import parts as pressfit_parts
from kooremapper_core.pressfit import setinstall as pressfit_install
from kooremapper_core.pressfit.box import Box, Unreadable
from kooremapper_core.setdeck import body_pids
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import SessionFile, User
from app.modules.sessions import deck_overview
from app.modules.sessions import services as svc
from app.modules.sessions.routes import _require_session, _require_viewable
from app.modules.sessions.setdeck import record_of
from app.shared import storage
from app.shared.auth import get_current_user
from app.shared.ratelimit import rate_limit
from app.shared.responses import ok

router = APIRouter(tags=["pressfit"])
_limited = [Depends(rate_limit("upload", settings.ratelimit_upload_per_min))]
ROWS_MAX = 50       # 응답의 목록마다 싣는 줄 수
DECKS = (".k", ".key", ".dyn", ".dynain")


class PressfitCheck(BaseModel):
    """검사할 파일들 — 부품 하나의 것이거나 설치 정보 묶음 하나."""
    model_config = {"extra": "forbid"}
    files: list[int | str] = Field(min_length=1, max_length=50, description="세션 파일의 번호나 이름 — 부품 앱의 묶음(zip) · JSON, 손으로 쓴 flatpart/1 JSON, 또는 StepForge 의 설치 정보 zip")
    extra: dict | None = Field(default=None, description="앱이 비운 칸을 채우는 flatpart/1 의 부분 — 예 {\"thickness_basis\": \"free\"}")


class PressfitPart(BaseModel):
    """설치 정보의 부품 하나와 덱 파트 번호, 그 부품의 정보."""
    model_config = {"extra": "forbid"}
    path: str = Field(min_length=1, max_length=1000, description="설치 정보의 parts[].path(같은 묶음 안이면 key 도 받는다)")
    pids: list[int] = Field(default=[], max_length=200, description="덱 파트 번호. 층마다 파트가 다르면 1번 층부터 차례로. 상세를 켠 덱이면 상세의 몸체는 비워도 덱의 기록에서 찾는다")
    files: list[int | str] = Field(default=[], max_length=50, description="눌리는 부품의 정보 — 세션 파일의 번호나 이름")
    extra: dict | None = Field(default=None, description="앱이 비운 칸을 채우는 flatpart/1 의 부분")
    method: str = Field(default="stress", description="초기응력을 적는 법 — stress | refgeom")
    flipped: bool | None = Field(default=None, description="1번 층이 위로 가게 들어갔으면 true")


class PressmapMake(BaseModel):
    model_config = {"extra": "forbid"}
    setinstall: int | str = Field(description="StepForge 의 설치 정보 zip — 세션 파일의 번호나 이름")
    model: int | str = Field(description="누를 덱 — 세션 파일의 번호나 이름")
    parts: list[PressfitPart] = Field(min_length=1, max_length=500)
    drawn: str | None = Field(default=None, pattern="^(free|installed)$", description="덱에 그려진 무른 부품이 누르기 전(free)인가 조립한 뒤(installed)인가. 비우면 설치 정보의 thickness_basis")
    regions: list[int] | None = Field(default=None, min_length=1, max_length=500, description="누를 자리의 구역 번호(비우면 전부)")
    limits: dict[str, float] | None = Field(default=None, description="max_pressure_MPa · min_thickness_ratio · min_jacobian")
    name: str = Field(default="pressmap.yaml", pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,90}\.ya?ml$", description="남길 설정 파일의 이름")
    output: str = Field(default="pressed.k", pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,90}\.k$", description="pressmap 이 낼 덱의 이름")


def _pick(files: list[SessionFile], ref: int | str) -> SessionFile:
    """번호나 이름으로 세션 파일 하나."""
    hit = next((f for f in files if f.id == ref or f.filename == ref), None) or next((f for f in files if str(f.id) == ref), None)
    if hit is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"이 세션에 파일 「{ref}」 이 없습니다. 파일 목록의 번호나 이름을 적으십시오.")
    return hit


def _path(f: SessionFile) -> Path:
    return storage.abs_path(f.rel_path)


def _box(picked: list[SessionFile], files: list[SessionFile]) -> Box:
    """고른 파일들. 손으로 쓴 부품이 이름으로 부르는 곡선 CSV 는 세션에서 찾게 둔다."""
    box = Box.gather([(f.filename, _path(f)) for f in picked])
    for f in files:
        if f.filename.lower().endswith(".csv"):
            box.add(f.filename, _path(f))
    return box


def _part(picked: list[SessionFile], files: list[SessionFile], extra: dict | None):
    return pressfit_parts.read(_box(picked, files), extra, together=len(picked) == 1 and picked[0].filename.lower().endswith(".zip"))


def _short(out: dict) -> dict:
    """긴 목록을 줄이고 몇 줄을 뺐는지 more 에 적는다."""
    more = {k: len(v) - ROWS_MAX for k, v in out.items() if isinstance(v, list) and len(v) > ROWS_MAX and k not in ("needs", "problems")}
    return {**out, **{k: out[k][:ROWS_MAX] for k in more}, **({"more": more} if more else {})}


def _refuse(exc: Unreadable) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@router.post("/sessions/{session_id}/pressfit/check", dependencies=_limited)
async def check_pressfit_files(
    session_id: str,
    body: PressfitCheck,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """부품 하나의 정보(부품 앱의 JSON · 묶음, 손으로 쓴 flatpart/1)나 StepForge 의 설치 정보(setinstall/1)를 검사해 읽은 대로 보여 준다. 바꾸는 것은 없다.

    부품이면 `kind: flatpart` — `view`(층은 아래에서 위로 · mm · MPa, 칸마다 확인된 값인지는 `field_status`), `problems`(쓰지 못하는 까닭 — 칸 이름과 한 줄),
    `needs_for_press`(누르려면 더 필요한 것과 누가 적는지), `missing`, `assumptions`. 설치 정보면 `kind: setinstall` — `parts`(path 가 열쇠) · `seats`(자리마다의
    높이와 층) · `unresolved`(정해지지 않은 자리) · `uncovered`(한 번도 재지 않은 부품)."""
    files = await svc.list_files(db, (await _require_viewable(db, user, session_id)).id)
    picked = [_pick(files, ref) for ref in body.files]
    await db.commit()                   # 읽기는 끝났다 — 큰 묶음을 푸는 동안 트랜잭션을 열어 두지 않는다

    def read() -> dict:
        box = _box(picked, files)
        if box.find(pressfit_install.NAME) is None:
            return _part(picked, files, body.extra).report()
        if body.extra:
            raise Unreadable("설치 정보에는 extra 를 쓰지 않습니다. 고칠 것은 StepForge 에서 고쳐 다시 내십시오.")
        return pressfit_install.read(box).report()
    try:
        out = await asyncio.to_thread(read)
    except Unreadable as exc:
        raise _refuse(exc)
    what = "설치 정보" if out["kind"] == "setinstall" else f"부품 정보({out['app'] or '손으로 적음'})"
    return ok(_short(out), message=f"{what} — 쓸 수 있습니다." if out["ok"] else f"{what} — 고칠 것 {len(out['problems'])}가지. {out['problems'][0]['field']}: {out['problems'][0]['text']}")


@router.post("/sessions/{session_id}/pressfit/config", dependencies=_limited)
async def create_pressmap_config(
    session_id: str,
    body: PressmapMake,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """설치 정보와 부품마다의 정보, 부품 ↔ 덱 파트 번호로 `pressmap` 설정(YAML)을 만들어 세션에 남긴다. 덱은 바꾸지 않는다.

    꼭 필요한 것이 빠졌거나 서로 다르면 파일을 남기지 않고 `ready: false` 와 `needs`(무엇을 누가 적어야 하는지)를 준다. 되면 `files`(설정과 곡선 CSV),
    `yaml` · `config`, `assumptions`(확인되지 않은 채 쓴 값), `preview`(자리마다의 손계산 — 압력 · 눌림), `left_out`(누르지 않는 자리), `from_deck`(상세를 켠
    덱의 기록에서 번호를 찾은 몸체). 같은 내용이면 파일을 다시 만들지 않는다. 세션 주인만."""
    s = await _require_session(db, user, session_id)
    files = await svc.list_files(db, s.id)
    bundle, deck = _pick(files, body.setinstall), _pick(files, body.model)
    if not deck.filename.lower().endswith(DECKS):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"model: 덱(.k)이 아닙니다({deck.filename}).")
    if not bundle.filename.lower().endswith(".zip"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"setinstall: StepForge 가 낸 zip 을 그대로 주십시오({bundle.filename}).")
    rows = [(p, [_pick(files, ref) for ref in p.files]) for p in body.parts]
    table = {int(p["pid"]) for f in deck_overview.deck_files(svc, files, deck) for p in ((f.meta or {}).get("modelmeta") or {}).get("parts") or [] if isinstance(p, dict) and "pid" in p}
    record, noted = await record_of(db, files, deck)
    await db.commit()

    def make() -> dict:
        install = pressfit_install.read(Box.gather([(bundle.filename, _path(bundle))]))
        slots = [pressmap.Slot(p.path, p.pids, _part(picked, files, p.extra) if picked else None, p.method, p.flipped) for p, picked in rows]
        uids = {p["path"]: p["body_uid"] for p in install.doc["parts"] if p.get("body_uid")} if install.ok else {}
        bodies, told = body_pids(record, uids, noted.filename if noted else None)
        out = pressmap.build(install, slots, model=deck.filename, setinstall=bundle.filename, drawn=body.drawn, regions=body.regions, limits=body.limits, output=body.output, deck_parts=table, bodies=bodies)
        return {**out, "warnings": [*out["warnings"], *told]}
    try:
        out = await asyncio.to_thread(make)
    except Unreadable as exc:
        raise _refuse(exc)
    curves = out.pop("curves")
    if not out["ready"]:
        first = out["needs"][0]
        return ok(_short({**out, "files": []}), message=f"설정을 만들지 않았습니다 — 정할 것 {len(out['needs'])}가지. {first['field']}: {first['text']}")

    async def keep(name: str, text: str) -> SessionFile:
        raw = text.encode("utf-8")
        same = next((f for f in files if f.kind == "generated" and f.sha256 == hashlib.sha256(raw).hexdigest() and Path(f.filename).suffix == Path(name).suffix), None)
        return same or await svc.add_uploaded_file(db, s, filename=name, raw=raw, kind="generated")
    kept = {name: await keep(name, text) for name, text in curves.items()}
    out["config"] = pressmap.rename_curves(out["config"], {name: f.filename for name, f in kept.items()})
    out["yaml"] = pressmap.yaml_text(out["config"])
    made = [await keep(body.name, out["yaml"]), *kept.values()]
    return ok(_short({**out, "files": [{"id": f.id, "filename": f.filename, "sha256": f.sha256} for f in made]}),
              message=f"{made[0].filename} — 자리 {len(out['config']['seats'])}곳 · 층 {len(out['config']['layers'])}개 · 가정 {len(out['assumptions'])}가지.")
