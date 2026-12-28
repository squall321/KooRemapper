# 일괄 덱 플랫폼 몫 — deck_variants 잡 걸기 · 후보를 자식 세션으로 올리기(promote_variant) · 덱에서 변수 후보 읽기(DF-RL4 · 5)
"""사용자 결정 12-12 DF-RL 4 · 12-19 PY E1 (가)+(다) · E2 (가) · E3 (가) — 고른 문장이 규격.

- E2 — REST `POST /sessions/{id}/variants`(JSON 본문 — model(세션 파일 이름) · variables · candidates(목록 그대로) · bases(세션 파일 이름 목록))
  가 변수 · 후보를 세션의 `variants/_in/<본문 sha256 앞 12>/` 에 generated 파일로 쓰고 deck_variants 잡 하나를 건다(output 은 늘 `variants`).
  입력 지문(input 파일)이 그대로라 자동 규칙이 헛돌지 않고, 같은 본문은 같은 자리다. 인클루드 덱이면 `flatten_includes: true`(후보 덱은 닫힘을
  펼친 한 파일 — VA op 꼴). 후보 하나라도 거절이면 op 은 rc 1 이지만 지은 덱은 남고 러너가 variant 로 올린다(VA 결정).
- E1 — 자식 세션은 기준 세션의 주인 · 보이기 · task_key · dev_rev 를 물려받고 후보 덱 하나를 입력으로 두며, derived_from 은 {session_id: 기준 세션,
  plan_key: 값 지문 12, step_forge_project: 기준 세션 linked_cad 의 과제, at, by, state: final, kind: variant}. 인클루드 덱 후보는 묶음 B 의 펼치기로 — 후보 덱과
  기준 세션의 인클루드 파일을 carryover 로 두고 펼침 잡(strip flatten_includes — 잡 id 는 derived_from.flatten_job_id)이 한 파일로 펼치면 그
  덱이 입력이 된다. 같은 덱(같은 값 지문 · 같은 덱 sha256 — 일괄이 달라도)을 다시 올리면 처음 자식 세션을 돌려주고(사용자 결정 12-20 Q-A (나)),
  자식은 기준 세션의 linked_cad 도 물려받는다(검토 D1).
- E3 — 덱의 업로드 메타(modelmeta)에서 변수 후보를 20 줄 쪽으로 — 줄은 계약 §7 변수 꼴의 앞 칸 {name(제안), kind: deck_param, target, param, unit,
  baseline, title}. param 낱말은 VA 결정(io_draft 임시 이름 그대로 확정 — shell_t · mat · move · rotate · gap · friction · add_mass · op).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
from pathlib import PurePosixPath

import ulid
from sqlalchemy import select, text

from app.models import Job, Session, SessionFile, User
from app.runner import catalog, confine
from app.shared import storage
from app.modules.sessions.derive import DeriveError, now_iso

OP = "deck_variants"
ROOT = "variants"
INPUTS = f"{ROOT}/_in"
PAGE = 20
CURSOR_MAX = 1_000_000                            # 쪽 커서 상한(검토 D7)
OUTPUT_MAX_BYTES = 20 * 1024 ** 3                 # 기준 덱 닫힘 크기 × 후보 수 상한 — 넘으면 413(후보 1,000 상한은 그대로 · 검토 결정)
_FP = re.compile(r"[0-9a-f]{12}")
_NAME_BAD = re.compile(r"[^a-z0-9_]")


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


async def _owned(db, user: User, session_id: str) -> Session:
    s = await db.get(Session, session_id)
    if s is None or s.user_id != user.id:
        raise DeriveError(404, "not_found", "세션을 찾을 수 없습니다.")
    return s


async def _file(db, session_id: str, filename: str) -> SessionFile | None:
    return (await db.execute(select(SessionFile).where(SessionFile.session_id == session_id,
                                                       SessionFile.filename == filename))).scalar_one_or_none()


async def _closure_bytes(db, session_id: str, deck: SessionFile) -> int:
    """후보 덱 하나의 크기 — 인클루드 덱이면 후보는 닫힘을 펼친 한 파일이라 닫힘 합(주 덱 + 세션에 있는 인클루드 · 맞춤은 경로 다음 이름 —
    include_status 와 같다 · 사용자 결정 12-20 Q-C — 주 덱 크기만 재어 인클루드 2 GB × 후보 100 이 상한을 지났다)."""
    incs = [str(x) for x in ((deck.meta or {}).get("includes") or [])] if isinstance(deck.meta, dict) else []
    total = deck.size_bytes or 0
    if not incs:
        return total
    rows = (await db.execute(select(SessionFile).where(SessionFile.session_id == session_id))).scalars().all()
    by_name, by_base = {f.filename: f for f in rows}, {}
    for f in rows:
        by_base.setdefault(f.filename.rsplit("/", 1)[-1], f)
    seen = {deck.id}
    for raw in incs:
        n = storage.safe_relpath(raw)
        g = by_name.get(n) or by_base.get(n.rsplit("/", 1)[-1])
        if g is not None and g.id not in seen:
            seen.add(g.id)
            total += g.size_bytes or 0
    return total


# ── E2 — 잡 걸기 ─────────────────────────────────────────────────────────

async def submit(db, user: User, session_id: str, *, model: str, variables: list, candidates: list, bases: list[str]) -> Job:
    s = await _owned(db, user, session_id)
    deck = await _file(db, s.id, model)
    if deck is None:
        raise DeriveError(422, "not_found", f"세션에 없는 덱입니다: {model}")
    missing = [b for b in bases if await _file(db, s.id, b) is None]
    if missing:
        raise DeriveError(422, "not_found", "세션에 없는 기저 머리 파일: " + ", ".join(missing))
    one = await _closure_bytes(db, s.id, deck)
    need = one * len(candidates)
    if need > OUTPUT_MAX_BYTES:
        raise DeriveError(413, "too_large", f"후보 덱이 다 지어지면 {need} 바이트(덱 닫힘 {one} × 후보 {len(candidates)})로 상한 "
                          f"{OUTPUT_MAX_BYTES} 바이트를 넘습니다 — 후보를 나눠 내십시오", total_bytes=need, total_limit=OUTPUT_MAX_BYTES)
    key = hashlib.sha256(_canon({"model": model, "variables": variables, "candidates": candidates, "bases": bases})).hexdigest()[:12]
    folder = f"{INPUTS}/{key}"
    # 같은 본문 둘이 한꺼번에 와도 generated 행이 둘 서지 않게(검토 D5 — 행이 겹쳐 그 본문이 늘 500 이었다)
    lock = int.from_bytes(hashlib.sha256(f"variants:{s.id}:{key}".encode()).digest()[:8], "big", signed=True)
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock})
    args = {"model": model, "variables": f"{folder}/variables.json", "candidates": f"{folder}/candidates.json", "output": ROOT}
    if bases:
        args["bases"] = list(bases)
    if (deck.meta or {}).get("includes"):
        args["flatten_includes"] = True              # 후보 덱은 닫힘을 펼친 한 파일(VA op — 인클루드 덱은 이것이 있어야 받는다)
    errs = catalog.validate_args(OP, args)
    if errs:
        raise DeriveError(422, "bad_args", "deck_variants 잡 인자 검증 실패: " + "; ".join(errs))
    sess_dir = storage.ensure_session_dir(s.user_id, s.id)
    for name, obj in (("variables.json", variables), ("candidates.json", candidates)):
        rel = f"{folder}/{name}"
        raw = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        dest = storage.resolve_within(sess_dir, rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.read_bytes() != raw:
            dest.write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        row = await _file(db, s.id, rel)
        if row is None:
            db.add(SessionFile(session_id=s.id, filename=rel, rel_path=f"{s.storage_path}/{rel}", kind="generated",
                               size_bytes=len(raw), sha256=sha))
        else:
            row.kind, row.size_bytes, row.sha256 = "generated", len(raw), sha
    refused = await asyncio.to_thread(confine.refusal, sess_dir, args)
    if refused:
        raise DeriveError(422, "bad_args", refused)
    job = Job(id=ulid.new().str, session_id=s.id, user_id=user.id, operation=OP, args=args, status="queued")
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


# ── E1 — 후보를 자식 세션으로 ─────────────────────────────────────────────────

def fingerprint_of(f: SessionFile) -> str:
    stem = PurePosixPath(f.filename).stem
    return stem if _FP.fullmatch(stem) else (f.sha256 or "")[:12]


async def promote(db, user: User, session_id: str, file_id: int, *, name: str | None = None) -> dict:
    base = await _owned(db, user, session_id)
    f = await db.get(SessionFile, file_id)
    if f is None or f.session_id != base.id or f.kind != "variant":
        raise DeriveError(404, "not_found", f"이 세션에 일괄 후보 덱(file_id={file_id})이 없습니다")
    incs = [str(x) for x in ((f.meta or {}).get("includes") or [])]
    fp = fingerprint_of(f)
    src = storage.abs_path(f.rel_path)
    if not src.is_file():
        raise DeriveError(410, "gone", f"{f.filename}: 파일 실물이 없습니다")
    base_id, owner_id = base.id, base.user_id
    lock = int.from_bytes(hashlib.sha256(f"promote:{base_id}:{fp}".encode()).digest()[:8], "big", signed=True)
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock})
    leaf = PurePosixPath(f.filename).name
    # 같은 덱(같은 값 지문 · 같은 덱 sha256)이면 처음 자식 세션 — 일괄이 달라도 같은 바이트면 같은 모델이다(사용자 결정 12-20 Q-A (나)).
    # 자식 세션에는 그 후보 덱이 같은 이름 · 같은 sha256 으로 있다(입력 또는 펼치기 전 carryover)
    for c in (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == base_id,
                                                     Session.derived_from["plan_key"].astext == fp)
                               .order_by(Session.created_at, Session.id))).scalars():
        if (await db.execute(select(Job.id).where(Job.session_id == c.id, Job.operation == "apply_carryover_plan"))).first() is not None:
            continue
        same = (await db.execute(select(SessionFile.id).where(SessionFile.session_id == c.id, SessionFile.filename == leaf,
                                                              SessionFile.sha256 == f.sha256))).first()
        if same is not None and f.sha256:
            await db.commit()
            return {"session_id": c.id, "created": False, "fingerprint": fp}
    # 인클루드가 남은 후보 — 기준 세션의 그 이름(자식 세션 뿌리 기준 · 주 덱 폴더 먼저의 규칙)의 파일을 함께 두고 펼친다
    inc_rows, missing = [], []
    for name in dict.fromkeys(storage.safe_relpath(n) for n in incs):
        g = await _file(db, base_id, name)
        (inc_rows.append(g) if g is not None else missing.append({"relpath": name, "why": "missing"}))
    if missing:
        await db.rollback()
        raise DeriveError(409, "include_not_found", "후보 덱이 가리키는 인클루드가 기준 세션에 없습니다", includes=missing)
    cad = base.linked_cad if isinstance(base.linked_cad, dict) else {}
    sid = ulid.new().str
    child = Session(id=sid, user_id=owner_id, name=(name or f"{base.name} ({fp})")[:255],
                    description=f"일괄 후보 올리기 — 기준 세션 {base_id} · 값 지문 {fp}",
                    storage_path=storage.session_rel_dir(owner_id, sid), visibility=base.visibility,
                    task_key=base.task_key, dev_rev=base.dev_rev,
                    linked_cad=dict(cad) if cad.get("project_id") else None,          # 검토 D1 — 서비스 읽기 · links.step_forge 가 선다
                    derived_from={"session_id": base_id, "plan_key": fp, "step_forge_project": cad.get("project_id") or None,
                                  "at": now_iso(), "by": user.email, "state": "final", "kind": "variant"})
    db.add(child)
    await db.flush()
    import asyncio
    import shutil
    dest_dir = storage.ensure_session_dir(owner_id, sid)
    try:
        await asyncio.to_thread(shutil.copy2, src, dest_dir / leaf)
        db.add(SessionFile(session_id=sid, filename=leaf, rel_path=f"{child.storage_path}/{leaf}", kind="carryover" if incs else "input",
                           size_bytes=f.size_bytes, sha256=f.sha256, meta=f.meta))
        for g in inc_rows:
            dest = storage.resolve_within(dest_dir, g.filename)
            dest.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.copy2, storage.abs_path(g.rel_path), dest)
            db.add(SessionFile(session_id=sid, filename=g.filename, rel_path=f"{child.storage_path}/{g.filename}", kind="carryover",
                               size_bytes=g.size_bytes, sha256=g.sha256, meta=g.meta))
        if incs:
            from app.modules.sessions.derive import queue_flatten
            await queue_flatten(db, child, leaf)
        else:
            from app.modules.sessions import setdeck
            await db.flush()
            await setdeck.carry_to(db, child, await _file(db, sid, leaf), base, await db.get(Job, f.origin_job_id) if f.origin_job_id else None)
        await db.commit()
    except BaseException:
        await db.rollback()
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise
    return {"session_id": sid, "created": True, "fingerprint": fp}


# ── E3 — 변수 후보 읽기 ─────────────────────────────────────────────────────

def _vname(*parts) -> str:
    n = _NAME_BAD.sub("_", "_".join(str(p) for p in parts).lower())
    return n[:40]


def candidate_rows(mm: dict) -> list[dict]:
    """업로드 메타(modelmeta)에서 변수 후보 줄 — 셸 두께 · 접촉 마찰 · 재질 · 파트 옮김 · 질량 더하기 차례. 단위는 덱 단위계 그대로라 길이 · 질량은
    null 이고(모델 메타에 단위계가 없다) 마찰은 무차원 「-」."""
    parts = [p for p in (mm.get("parts") or []) if isinstance(p, dict) and isinstance(p.get("pid"), int)]
    edges = [e for e in ((mm.get("connectivity") or {}).get("contact_edges") or []) if isinstance(e, dict)]
    rows = []
    for p in parts:
        if p.get("elem_class") == "shell":
            rows.append({"name": _vname("shell_t_pid", p["pid"]), "kind": "deck_param", "target": f"pid:{p['pid']}", "param": "shell_t",
                         "unit": None, "baseline": p.get("thickness"), "title": p.get("title")})
    seen = set()
    for e in edges:
        # 묶는 접촉(TIED 계열 · SPOTWELD · _WITH_TORSION) — FS 가 마찰이 아니다(사용자 결정 12-20 Q-B · deck_variants 의 friction_tied 와 같은
        # 잣대 · TIEBREAK 는 끊긴 뒤 마찰을 쓰므로 받는다 — 묶는 접촉 하나가 후보로 들면 그 일괄 전체가 거절됐다)
        t = str(e.get("type") or "").upper()
        if "TIED" in t or "SPOTWELD" in t:
            continue
        cid, title = e.get("cid"), e.get("title")
        key = ("id", cid) if cid not in (None, 0, "") else ("title", title)
        if key in seen or key[1] in (None, ""):
            continue
        seen.add(key)
        target = f"contact:id:{cid}" if key[0] == "id" else f"contact:title:{title}"
        rows.append({"name": _vname("friction_c", cid) if key[0] == "id" else _vname("friction", title), "kind": "deck_param",
                     "target": target, "param": "friction", "unit": "-", "baseline": e.get("fs"), "title": title or e.get("type")})
    for p in parts:
        mat = p.get("material") if isinstance(p.get("material"), dict) else {}
        k = mat.get("kfile") if isinstance(mat.get("kfile"), dict) else {}
        rows.append({"name": _vname("mat_pid", p["pid"]), "kind": "deck_param", "target": f"pid:{p['pid']}", "param": "mat", "unit": None,
                     "baseline": k.get("name") or k.get("keyword") or (f"MID {mat['mid']}" if mat.get("mid") is not None else None),
                     "title": p.get("title")})
    for param in ("move", "add_mass"):
        for p in parts:
            rows.append({"name": _vname(param, "pid", p["pid"]), "kind": "deck_param", "target": f"pid:{p['pid']}", "param": param,
                         "unit": None, "baseline": 0, "title": p.get("title")})
    # 이름 겹침 풀기 — 제목이 같은 꼴로 줄어든 접촉 · 같은 이름 줄은 뒤에 _2 · _3(40 자 안 · 검토 D12)
    taken: set[str] = set()
    for r in rows:
        base, n = r["name"], 1
        while r["name"] in taken:
            n += 1
            r["name"] = f"{base[:40 - len(str(n)) - 1]}_{n}"
        taken.add(r["name"])
    return rows


def _cursor(n: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": n}).encode()).decode().rstrip("=")


def _offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        n = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))["o"]
        if not isinstance(n, int) or isinstance(n, bool) or n < 0 or n > CURSOR_MAX:
            raise ValueError
        return n
    except Exception:  # noqa: BLE001 — 남이 준 글이다
        raise DeriveError(400, "bad_cursor", "커서를 읽을 수 없습니다 — 앞 응답의 next_cursor 를 그대로 주십시오") from None


async def candidates(db, user: User, session_id: str, file_id: int, cursor: str | None = None) -> dict:
    from app.modules.sessions import services as sess_svc
    f = await sess_svc.get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise DeriveError(404, "not_found", "파일을 찾을 수 없습니다.")
    mm = (f.meta or {}).get("modelmeta") if isinstance(f.meta, dict) else None
    if not isinstance(mm, dict) or not mm.get("parts"):
        raise DeriveError(400, "no_modelmeta", "이 파일에는 파트 표(modelmeta)가 없습니다 — K파일(덱)이 아니거나 메타를 재지 못했습니다")
    rows = candidate_rows(mm)
    start = _offset(cursor)
    page = rows[start:start + PAGE]
    end = start + len(page)
    return {"file_id": f.id, "filename": f.filename, "items": page, "total": len(rows),
            "next_cursor": _cursor(end) if end < len(rows) else None}
