# 세트의 자리마다 부품 앱의 상세를 켜고 끈 덱 — 구성과 묶음을 받아 새 세션에 짓고, 켠 덱 옆에 기록(setdeck/1)을 두고 잇는다
"""규격의 정본은 HWAXPortal `docs/forge-cad/contract.md` 7절, 셈은 `kooremapper_core/setdeck.py` 다. 여기는 DB 와 파일 자리를 맡는다.

- 원본 세션은 손대지 않는다. 원본 덱과 넣을 조각을 새 세션의 `carryover/`(입력 덱으로 세지 않는다)에 두고 `place_fragment` 잡 하나를 건다.
  잡이 끝나면 켠 덱 `<원본>_on.k` 와 기록 `<원본>_on.setdeck.json` 이 그 세션의 입력 파일이 된다.
- 켠 자리가 하나도 없으면(모두 껐거나 덱에 넣을 수 있는 자리가 없으면) 새로 짓지 않고 원본 세션과 그 덱을 돌려준다.
- 인클루드가 있는 원본은 늘 한 파일로 펼친다. 켠 자리에 따라 펼치고 안 펼치고가 갈리면 구성끼리 견주기 어렵다.
- 켠 덱에서 다시 지으려 하면 그 원본에서 짓는다.
- 켠 덱을 더 고친 작업(`carry`)은 켠 부품이 번호와 이름까지 모두 남아 있을 때만 산출 덱에 기록을 잇는다. 원본 덱을 고친 작업은 그 원본에서 켠 덱을
  지은 적이 있을 때만 자리를 비운 기록을 둔다. 켠 덱과 같은 일을 한 짝을 찾기 위해서다.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
from pathlib import Path, PurePosixPath

import ulid
from sqlalchemy import func, or_, select, text

from app.config import settings
from app.models import Job, Session, SessionFile, User
from app.modules.auto import services as auto_svc
from app.modules.sessions import deck_compare
from app.modules.sessions import services as svc
from app.modules.sessions.derive import KIND as HIDDEN
from app.modules.sessions.derive import DeriveError, Part, job_view, now_iso
from app.runner import catalog, confine                       # 공유 코어의 경로는 카탈로그가 연다
from app.shared import storage
from app.shared import visibility as vis
from kooremapper_core import setdeck as core

logger = logging.getLogger(__name__)

OP = "place_fragment"
KIND = "setdeck"
SUFFIX = ".setdeck.json"
BASE_DIR, SET_DIR = f"{HIDDEN}/base", f"{HIDDEN}/set"
NOTES, CONFIG = f"{SET_DIR}/notes.json", f"{SET_DIR}/setconfig.json"
BUNDLES_MAX_BYTES = 1000 * 1024 ** 2                          # nginx 의 기본 상한(1g) 안
BUNDLES_MAX = 200
UNPACKED_MAX = 4 * 1024 ** 3                                  # 한 요청이 푸는 조각을 모두 더한 상한 — 묶음 하나를 여러 자리가 쓰면 자리마다 풀린다
CONFIG_MAX = 4 * 1024 * 1024
RECORD_MAX = 16 * 1024 * 1024                                 # 몸체 20,000개(core.ROWS_MAX)가 들어간다
REPORT_MAX = 256 * 1024 * 1024
NOTES_MAX = 64 * 1024 * 1024                                  # 서버가 적고 지문으로 확인하는 파일이다
PARTS_MAX = 2000                                              # 번호를 물을 때 함께 싣는 원본 덱의 파트
SIBLINGS_MAX = 20                                             # 앞서 고른 번호 · 수준을 찾아보는 세션 수
_UNIT_OF = {"ton/mm³": "t-mm-s", "kg/mm³": "kg-mm-ms", "g/mm³": "g-mm-ms", "kg/m³": "kg-m-s"}
_STATUS = {"pid_shared": 409, "bundle_mismatch": 400, "bad_choice": 422, "too_large": 413}


def _refuse(e: core.SetDeckError) -> DeriveError:
    return DeriveError(_STATUS.get(e.error, 400), e.error, e.detail, **e.extra)


def _commit() -> str | None:
    from app.modules.auto.drop import app_version
    got = app_version()
    return None if got == "unknown" else got


# ── 덱과 그 파일들 ───────────────────────────────────────────────────────

def _closure(files: list[SessionFile], deck: SessionFile) -> list[SessionFile]:
    """주 덱과 그 덱이 부르는 파일 — 주 덱이 처음, 나머지는 상대 경로의 글자 순서."""
    names = svc.pulled_in(files, deck.filename)
    return [deck, *sorted((f for f in files if f.filename in names and f.id != deck.id), key=lambda f: f.filename)]


def _marks(rows: list[SessionFile]) -> list[tuple[str, str]]:
    return [(f.filename, (auto_svc.file_sha256(f) or "").lower()) for f in rows]


def _names(meta) -> dict[int, str] | None:
    """덱의 {PID: 이름} — 재지 못한 덱은 None. 요소가 없는 *PART 도 든다."""
    deck = deck_compare.Deck(meta)
    if not deck.measured:
        return None
    return {**{p: "" for p in deck.cards}, **{i: p["title"] for i, p in deck.parts.items()}}


def _units(meta) -> tuple[str | None, str | None]:
    """덱의 단위(밀도의 크기가 모두 한 단위일 때만)와, 가리지 못했을 때 가장 많은 것."""
    seen = {u: len(p) for u, p in deck_compare.Deck(meta).units().items() if u in _UNIT_OF}
    most = _UNIT_OF[max(seen, key=seen.get)] if seen else None
    return (most if len(seen) == 1 else None), most


def _record_name(deck: str) -> str:
    p = PurePosixPath(deck)
    return str(p.with_name(p.stem + SUFFIX))


def _read(path: Path, most: int) -> bytes | None:
    try:
        return path.read_bytes() if path.is_file() and path.stat().st_size <= most else None
    except OSError:
        return None


async def record_of(db, files: list[SessionFile], deck: SessionFile) -> tuple[dict | None, SessionFile | None]:
    """이 덱의 기록과 그 파일. 덱 옆의 이름을 먼저 보고, 없으면 그 세션의 기록 가운데 지문이 맞는 것. 기록이 있는데 지문이 다르면 (None, 파일)."""
    rows = sorted((f for f in files if f.filename.endswith(SUFFIX)), key=lambda f: (f.filename != _record_name(deck.filename), -f.id))
    marks = _marks(_closure(files, deck)) if rows else []
    for f in rows:
        raw = await asyncio.to_thread(_read, storage.abs_path(f.rel_path), RECORD_MAX)
        got = core.read_record(raw) if raw else None
        if core.tells(got, marks):
            return got, f
    return None, next((f for f in rows if f.filename == _record_name(deck.filename)), None)


async def _base(db, user: User, session_id: str) -> Session:
    s = await svc.get_viewable_session(db, user, session_id)
    if s is None:
        raise DeriveError(404, "not_found", "세션을 찾을 수 없습니다.")
    d = s.derived_from if isinstance(s.derived_from, dict) else {}
    if d.get("kind") != KIND:
        return s
    up = await svc.get_viewable_session(db, user, str(d.get("session_id")))
    if up is None:
        raise DeriveError(409, "base_gone", "이 덱의 원본 세션이 지워졌거나 볼 수 없습니다. 켠 덱은 늘 원본에서 다시 짓습니다")
    return up


def _pick(files: list[SessionFile], want: str | None, deck_file_id: int | None) -> tuple[SessionFile | None, list[SessionFile]]:
    """원본 덱 — 고른 것, 구성이 말한 지문의 것, 하나뿐인 주 덱의 차례. 못 정하면 후보를 돌려준다."""
    inputs = [f for f in files if f.kind == "input"]
    top = auto_svc.top_decks(inputs)
    if deck_file_id is not None:
        got = next((f for f in inputs if f.id == deck_file_id and auto_svc.is_deck(f.filename)), None)
        if got is None:
            raise DeriveError(422, "bad_choice", f"이 세션의 입력 덱에 file_id={deck_file_id} 가 없습니다")
        return got, top
    hit = [f for f in top if want and (auto_svc.file_sha256(f) or "").lower() == want]
    return (hit or top)[0] if hit or len(top) == 1 else None, top


# ── 짓기 ──────────────────────────────────────────────────────────────

async def _notes(s: Session) -> dict | None:
    """지을 때 적어 둔 것(NOTES). 사람이 지우거나 바꾼 파일이면 None."""
    raw = await asyncio.to_thread(_read, storage.abs_path(f"{s.storage_path}/{NOTES}"), NOTES_MAX)
    return json.loads(raw) if raw and hashlib.sha256(raw).hexdigest() == s.derived_from.get("notes_sha256") else None


async def _remembered(db, user: User, base_id: str, base_sha: str) -> dict:
    """같은 원본에서 앞서 지을 때 고른 것 — {자리: {pids, level, alone}}. 가장 늦은 것이 이긴다."""
    rows = (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == base_id, Session.derived_from["kind"].astext == KIND,
                                                   Session.user_id == user.id).order_by(Session.created_at.desc()).limit(SIBLINGS_MAX))).scalars().all()
    out: dict = {}
    for s in rows:
        if (note := await _notes(s)) and note["base"][0][1] == base_sha:
            for x in note["slots"]:
                out.setdefault(core.place_key(x), {k: x[k] for k in ("pids", "level", "alone")})
    return out


def _check_sizes(config: Part, bundles: list[Part]) -> None:
    cap = settings.max_upload_mb * 1024 * 1024
    over = [{"name": p.name, "bytes": p.size, "limit": cap} for p in bundles if p.size is not None and p.size > cap]
    total = sum(p.size or 0 for p in bundles)
    if over or total > BUNDLES_MAX_BYTES or len(bundles) > BUNDLES_MAX or (config.size or 0) > CONFIG_MAX:
        raise DeriveError(413, "too_large", f"구성은 {CONFIG_MAX // 1024 ** 2} MB, 묶음은 하나에 {settings.max_upload_mb} MB · 모두 "
                                            f"{BUNDLES_MAX_BYTES // 1024 ** 2} MB · {BUNDLES_MAX}개까지입니다", files=over, total_bytes=total)


def _unpack(plan: core.Plan, folder: Path) -> None:
    """켠 자리의 조각을 꺼내며 지문을 대조한다. 따로 둔 파일(extra_file)은 규격에 지문이 없어 재기만 한다(`s["extra_sha256"]`)."""
    cap = settings.max_upload_mb * 1024 * 1024
    size = lambda z, name: z.NameToInfo[name].file_size if name in z.NameToInfo else 0
    if (total := sum(size(s["bundle"].archive, n) for s in plan.on for n in (s["deck"]["file"], s["deck"]["extra_file"]))) > UNPACKED_MAX:
        raise DeriveError(413, "too_large", f"켠 자리의 덱 조각을 모두 풀면 {total / 1024 ** 3:.1f} GB 라 한도({UNPACKED_MAX // 1024 ** 3} GB)를 넘습니다")
    folder.mkdir(parents=True, exist_ok=True)
    for s in plan.on:
        z = s["bundle"].archive
        for name, dest, want in ((s["deck"]["file"], s["fragment"], s["deck"]["sha256"]), (s["deck"]["extra_file"], s["fragment_extra"], None)):
            if not name:
                continue
            try:
                info = z.getinfo(name)
                if info.file_size > cap:
                    raise DeriveError(413, "too_large", f"{s['slot']} — 덱 조각 {name} 이 {settings.max_upload_mb} MB 를 넘습니다")
                h = hashlib.sha256()
                with z.open(info) as src, (folder / dest).open("wb") as out:
                    while chunk := src.read(1 << 20):
                        h.update(chunk)
                        out.write(chunk)
            except KeyError:
                raise DeriveError(400, "bundle_mismatch", f"{s['slot']} — 묶음에 덱 조각 {name} 이 없습니다") from None
            except DeriveError:
                raise
            except Exception as exc:  # noqa: BLE001 — 깨진 zip 은 zlib · CRC · 암호 저마다 다른 예외를 낸다
                raise DeriveError(400, "unreadable", f"{s['slot']} — 묶음에서 {name} 을 꺼내지 못했습니다({type(exc).__name__})") from None
            if dest == s["fragment_extra"]:
                s["extra_sha256"] = h.hexdigest()
            elif h.hexdigest() != want:
                raise DeriveError(400, "bundle_mismatch", f"{s['slot']} — 덱 조각 {name} 의 지문이 묶음에 적힌 것과 다릅니다")


async def build(db, user: User, session_id: str, config_part: Part, bundle_parts: list[Part], *, choices: dict | None = None, deck_file_id: int | None = None,
                deck_units: str | None = None, name: str | None = None) -> dict:
    """구성대로 덱을 짓는 잡을 걸거나, 같은 고름으로 지은 세션 · 원본 세션을 돌려준다."""
    base = await _base(db, user, session_id)
    _check_sizes(config_part, bundle_parts)
    try:
        config = core.read_config(await asyncio.to_thread(config_part.fileobj.read, CONFIG_MAX + 1))
        bundles, read = [], 0
        for p in bundle_parts:
            bundles.append(await asyncio.to_thread(core.read_bundle, p.fileobj, p.name))
            if (read := read + bundles[-1].size) > core.DOCS_MAX:
                raise core.SetDeckError("too_large", f"묶음의 setdetail.json 을 모두 더해 {core.DOCS_MAX // 1024 ** 2} MB 까지입니다")
    except core.SetDeckError as e:
        raise _refuse(e) from None
    files = await svc.list_files(db, base.id)
    deck, top = _pick(files, config["deck_sha256"], deck_file_id)
    if deck is None:
        raise DeriveError(422, "choice_needed", "원본 덱을 하나로 정할 수 없습니다" if top else "원본 세션에 입력 덱이 없습니다",
                          needs=[{"slot": None, "what": "deck", "why": "다른 덱이 부르지 않는 덱이 여럿입니다" if top else "입력 덱이 없습니다",
                                  "options": [{"file_id": f.id, "filename": f.filename} for f in top]}])
    made, _ = await record_of(db, files, deck)
    if made and made["slots"]:
        raise DeriveError(409, "already_on", f"{deck.filename} 은 이미 상세를 켠 덱입니다. 원본 덱({made['base']['files'][0]['file']})이 있는 세션에서 지으십시오",
                          base=made["base"])
    closure = _closure(files, deck)
    marks = _marks(closure)
    if lost := await svc.include_status(db, base.id, deck.filename, unread=True):
        gone = sorted({m for v in lost.values() for m in v["missing"]})
        raise DeriveError(409, "include_missing", f"원본 덱이 부르는 파일이 세션에 없습니다 — {', '.join(gone[:5])}", missing=gone)
    names, (unit, likely) = await asyncio.to_thread(lambda: (_names(deck.meta), _units(deck.meta)))
    try:
        plan = await asyncio.to_thread(core.make_plan, config, bundles, base_sha=marks[0][1], base_parts=names, deck_units=deck_units or unit, choices=choices,
                                       remembered=await _remembered(db, user, base.id, marks[0][1]))
    except core.SetDeckError as e:
        raise _refuse(e) from None
    if plan.needs:
        rows = [{**n, "suggest": likely} if n["what"] == "deck_units" else n for n in plan.needs]
        what = {"pids": "원본 덱의 파트 번호", "level": "모델 수준", "deck_units": "단위", "alone": "번호를 다른 자리와 나눠 쓰지 않는다는 확인"}
        raise DeriveError(422, "choice_needed", "골라야 하는 것이 있습니다 — " + ", ".join(f"{n['slot'] or '원본 덱'}의 {what[n['what']]}" for n in rows[:5]), needs=rows,
                          **({"parts": [{"pid": i, "name": names[i]} for i in sorted(names)[:PARTS_MAX]]} if names and any(n["what"] == "pids" for n in rows) else {}))
    found = {"base_session_id": base.id, "on": [{k: s[k] for k in ("slot", "app", "item", "version", "level", "pids")} for s in plan.on],
             "cad_only": plan.cad_only, "refit": plan.refit,
             "unused_bundles": [b.name for b in bundles if not any(s["bundle"] is b for s in plan.on)]}
    if not plan.on:
        return {"session_id": base.id, "file_id": deck.id, "job_id": None, "job_state": None, "state": "off", "created": False, **found}
    return {**await _new_session(db, user, base, closure, marks, config, plan, name), **found}


async def _new_session(db, user: User, base: Session, closure: list[SessionFile], marks: list[tuple[str, str]], config: dict, plan: core.Plan, name: str | None) -> dict:
    main, stem = closure[0], PurePosixPath(closure[0].filename).stem
    out = f"{stem}_on.k"
    args = {"model": f"{BASE_DIR}/{main.filename}", "output": out, "report": f"{stem}_on_place_fragment.json", "deck_units": plan.deck_units,
            "slots": core.slot_args(plan, SET_DIR), **({"flatten_includes": True} if len(closure) > 1 else {})}
    if errs := catalog.validate_args(OP, args):
        raise DeriveError(422, "bad_args", "잡 인자 검증 실패: " + "; ".join(errs))
    note = {**core.notes(plan), "base": marks, "config": {k: config[k] for k in ("id", "project", "revision", "name", "choice_key")}}
    who = config["id"] or [config["project"], config["revision"], config["name"]]
    # 과제 이름이 바뀌어도 같은 고름이다 — 자리는 rel 로 적는다
    rel = {x["slot"]: core.place_key(x) for x in config["slots"]}
    sid, owner, base_id = ulid.new().str, user.id, base.id
    folder = storage.session_abs_dir(owner, sid)
    await db.commit()                                         # 파일을 옮기는 동안 트랜잭션을 열어 두지 않는다(바뀐 것 목록의 울타리)
    try:
        await asyncio.to_thread(_unpack, plan, folder / SET_DIR)
        fp = hashlib.sha256(core.canon({"base": marks, "who": who, "args": args["slots"], "units": plan.deck_units,
                                        "cad_only": [[rel[c["slot"]], c["groups"], c["why"]] for c in plan.cad_only], "refit": [rel[x["slot"]] for x in plan.refit],
                                        "decks": [[s["deck"]["sha256"], s.get("extra_sha256")] for s in plan.on], "bundles": [s["bundle"].sha256 for s in plan.on]})).hexdigest()
        key, told = fp[:12], json.dumps(note, ensure_ascii=False, indent=2).encode("utf-8")
        for f in closure:
            dest = storage.resolve_within(folder, f"{BASE_DIR}/{f.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.copy2, storage.abs_path(f.rel_path), dest)
        await asyncio.to_thread((folder / NOTES).write_bytes, told)
        await asyncio.to_thread((folder / CONFIG).write_bytes, core.canon(config))
        if refused := await asyncio.to_thread(confine.refusal, folder, args):
            raise DeriveError(422, "bad_args", refused)
        lock = int.from_bytes(hashlib.sha256(f"setdeck:{owner}:{base_id}:{fp}".encode()).digest()[:8], "big", signed=True)
        await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock})
        if (same := await _same(db, owner, base_id, key)) is not None:
            s, job = same
            await db.commit()
            shutil.rmtree(folder, ignore_errors=True)
            return {"session_id": s.id, "file_id": None, "job_id": job.id, "job_state": job_view(job)["state"], "state": s.derived_from["state"], "created": False}
        base = await db.get(Session, base_id)
        label = config["name"] or "상세 켬"
        state = "draft" if plan.cad_only or plan.refit else "final"          # 고른 것이 덱에 다 들지 않았으면 사람이 보기 전에 자동 해석으로 가지 않는다
        job = Job(id=ulid.new().str, session_id=sid, user_id=owner, operation=OP, args=args, status="queued")
        cad = base.linked_cad if isinstance(base.linked_cad, dict) else {}
        row = Session(id=sid, user_id=owner, name=(name or f"{base.name} — {label}")[:255], description=f"원본 덱에서 자리 {len(plan.on)}곳의 상세를 켠 덱",
                      storage_path=storage.session_rel_dir(owner, sid), task_key=base.task_key, dev_rev=base.dev_rev,
                      visibility=base.visibility if base.user_id == owner else max(vis.DEPARTMENT, base.visibility or vis.PRIVATE, key=vis.LEVELS.index),
                      linked_cad=dict(cad) if cad.get("project_id") else None,
                      derived_from={"session_id": base_id, "plan_key": key, "step_forge_project": cad.get("project_id") or config["project"], "at": now_iso(),
                                    "by": user.email, "state": state, "kind": KIND, "job_id": job.id, "notes_sha256": hashlib.sha256(told).hexdigest(),
                                    "files": [{"filename": n, "sha256": h} for n, h in marks]})
        db.add(row)
        await db.flush()
        for f in closure:
            db.add(SessionFile(session_id=sid, filename=f"{BASE_DIR}/{f.filename}", rel_path=f"{row.storage_path}/{BASE_DIR}/{f.filename}", kind=HIDDEN,
                               size_bytes=f.size_bytes, sha256=f.sha256, meta=f.meta))
        for p in sorted((folder / SET_DIR).iterdir()):
            db.add(SessionFile(session_id=sid, filename=f"{SET_DIR}/{p.name}", rel_path=f"{row.storage_path}/{SET_DIR}/{p.name}", kind=HIDDEN,
                               size_bytes=p.stat().st_size, sha256=await asyncio.to_thread(storage.sha256_of, p)))
        db.add(job)
        await db.commit()
        return {"session_id": sid, "file_id": None, "job_id": job.id, "job_state": "queued", "state": state, "created": True}
    except BaseException:
        await db.rollback()
        if (await db.get(Session, sid)) is None:
            shutil.rmtree(folder, ignore_errors=True)
        raise


async def _same(db, owner: int, base_id: str, key: str) -> tuple[Session, Job] | None:
    """같은 고름으로 지은 세션 — 짓는 중이거나, 다 지어 켠 덱이 그대로 있는 것. 실패했거나 그 덱을 뒤에 덮어쓴 것은 다시 짓는다."""
    rows = (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == base_id, Session.derived_from["plan_key"].astext == key,
                                                   Session.derived_from["kind"].astext == KIND, Session.user_id == owner).order_by(Session.created_at))).scalars()
    for s in rows:
        job = await db.get(Job, str(s.derived_from.get("job_id")))
        if job is None or job.status not in ("queued", "running", "succeeded"):
            continue
        if job.status != "succeeded":
            return s, job
        deck = await _file(db, s.id, job.args["output"])
        if _fresh(deck, job) or deck is not None and deck.origin_job_id == job.id and (await record_of(db, await svc.list_files(db, s.id), deck))[0]:
            return s, job
    return None


def _fresh(deck: SessionFile | None, job: Job) -> bool:
    """그 잡이 낸 덱 그대로이고 아직 입력으로 올리지 않은 것 — 뒤의 작업이 같은 이름으로 덮어쓴 덱은 아니다."""
    return deck is not None and deck.origin_job_id == job.id and deck.kind != "input"


async def _file(db, session_id: str, name: str) -> SessionFile | None:
    return (await db.execute(select(SessionFile).where(SessionFile.session_id == session_id, SessionFile.filename == name))).scalar_one_or_none()


# ── 잡이 끝난 뒤 — 켠 덱과 기록을 입력으로 ──────────────────────────────────────

async def _put(db, s: Session, name: str, raw: bytes, *, kind: str, job_id: str | None) -> SessionFile:
    path = storage.resolve_within(storage.ensure_session_dir(s.user_id, s.id), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(path.write_bytes, raw)
    row = await _file(db, s.id, name)
    if row is None:
        row = SessionFile(session_id=s.id, filename=name, rel_path=f"{s.storage_path}/{name}", kind=kind)
        db.add(row)
    row.kind, row.size_bytes, row.sha256, row.origin_job_id = kind, len(raw), hashlib.sha256(raw).hexdigest(), job_id
    await db.flush()
    return row


async def finish(db, s: Session) -> bool:
    """켠 덱을 지은 잡이 끝났으면 기록을 짓고 둘을 입력으로 올린다(여러 번 불러도 같다). 실패한 잡의 글에는 자리의 이름을 되돌려 적는다."""
    d = s.derived_from if isinstance(s.derived_from, dict) else {}
    if d.get("kind") != KIND:
        return False
    job = await db.get(Job, str(d.get("job_id")))
    if job is None or job.status not in ("succeeded", "failed"):
        return False
    if job.status == "failed":
        where = {x["key"]: x["slot"] for x in (await _notes(s) or {"slots": []})["slots"]}
        said = re.sub(r"자리 (s\d+)\b", lambda m: f"자리 {where.get(m[1], m[1])}", job.error_summary or "")
        if said != (job.error_summary or ""):
            job.error_summary = said
            await db.commit()
        return False
    if not _fresh(await _file(db, s.id, job.args["output"]), job):
        return False
    # 러너의 훅과 화면의 읽기가 한꺼번에 불러도 기록은 하나다 — 세션 행을 잠그고 다시 본다
    await db.execute(select(Session).where(Session.id == s.id).with_for_update().execution_options(populate_existing=True))
    deck = await _file(db, s.id, job.args["output"])
    if deck is not None:
        await db.refresh(deck)
    if not _fresh(deck, job):
        await db.commit()
        return False
    raw, why = await _first_record(s, job, deck)
    if raw is None:                                           # 기록이 없으면 무엇을 켰는지 말할 수 없다 — 성공으로 두면 같은 요청이 이 세션만 돌려준다
        logger.warning("setdeck %s: %s", s.id, why)
        job.status, job.error_summary = "failed", f"덱은 지었지만 {why} 어느 자리를 켰는지 적은 기록(setdeck)을 남기지 못했습니다. 이 덱은 쓰지 말고 다시 지으십시오"
        await db.commit()
        return False
    await _put(db, s, _record_name(deck.filename), raw, kind="input", job_id=job.id)
    deck.kind = "input"
    s.updated_at = func.clock_timestamp()
    await db.commit()
    await db.refresh(s, ["updated_at"])
    return True


async def _first_record(s: Session, job: Job, deck: SessionFile) -> tuple[bytes | None, str]:
    """켠 덱의 첫 기록 — 짓지 못하면 (None, 까닭)."""
    note, report = await _notes(s), await asyncio.to_thread(_read, storage.abs_path(f"{s.storage_path}/{job.args['report']}"), REPORT_MAX)
    if note is None:
        return None, "지을 때 적어 둔 파일(notes.json)이 없거나 바뀌어"
    if report is None:
        return None, "작업의 보고서가 없거나 너무 커서"
    try:
        raw = core.dump_record(core.build_record(note, json.loads(report), base=[tuple(x) for x in note["base"]], deck=_marks([deck]), config=note["config"], commit=_commit()))
    except (ValueError, KeyError, TypeError):
        logger.exception("setdeck %s: 보고서로 기록을 짓지 못했다", s.id)
        return None, "작업의 보고서를 읽지 못해"
    return (raw, "") if len(raw) <= RECORD_MAX else (None, f"기록이 {RECORD_MAX // 1024 ** 2} MB 를 넘어")


async def after_job(db, job_id: str, before: dict[str, str]) -> None:
    """러너가 잡마다 부른다 — 켠 덱을 지은 잡이면 기록을 짓고, 다른 잡이면 산출 덱에 기록을 잇는다. 깨져도 잡의 결과는 그대로다."""
    try:
        job = await db.get(Job, job_id)
        s = await db.get(Session, job.session_id) if job is not None else None
        if s is None:
            return
        if isinstance(s.derived_from, dict) and s.derived_from.get("job_id") == job_id:
            await finish(db, s)
        elif job.status == "succeeded" and (job.output_file_ids or []):
            if said := await carry(db, job, s, before):
                job.warnings = [*(job.warnings or []), *said]
            await db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("setdeck after_job %s crashed", job_id)
        await db.rollback()


# ── 켠 덱을 더 고친 작업 — 기록 잇기 ────────────────────────────────────────────

def _strings(v) -> set[str]:
    if isinstance(v, dict):
        return set().union(*map(_strings, v.values())) if v else set()
    if isinstance(v, list):
        return set().union(*map(_strings, v)) if v else set()
    return {v} if isinstance(v, str) else set()


async def _source(db, s: Session, files: list[SessionFile], args: dict, before: dict[str, str]) -> tuple[dict | None, str | None]:
    """작업이 읽은 덱의 기록 — 켠 덱이면 그 기록, 켠 덱을 지은 적 있는 원본이면 자리를 비운 기록. 기록이 있는 덱을 둘 읽었으면 가르지 못하고 (None, 까닭)이다.

    before 는 작업 전의 {파일: 지문} 이다(산출이 읽은 덱을 덮어쓸 수 있다)."""
    read = _strings({k: v for k, v in args.items() if not k.startswith("output") and k != "report"})       # 산출의 이름은 읽은 덱이 아니다
    decks = [n for n in before if auto_svc.is_deck(n) and n in read]
    if not decks:
        return None, None
    got: dict[str, dict] = {}                                   # {읽은 덱: 그 기록} — 덱 옆의 것이 먼저다(바이트가 같은 덱이 둘이면 기록도 둘 맞는다)
    for f in sorted((f for f in files if f.filename.endswith(SUFFIX)), key=lambda f: f.id):
        raw = await asyncio.to_thread(_read, storage.abs_path(f.rel_path), RECORD_MAX)
        r = core.read_record(raw) if raw else None
        for n in decks if r is not None else []:
            if before[n] == r["deck"]["files"][0]["sha256"].lower() and (n not in got or f.filename == _record_name(n)):
                got[n] = r
    if len(got) > 1:
        return None, f"상세의 기록이 있는 덱을 둘 이상 읽어({', '.join(sorted(got))}) 어느 것을 이을지 가를 수 없어 기록(setdeck)을 잇지 않았습니다"
    if got:
        return next(iter(got.values())), None
    shas = {before[n]: n for n in decks}
    kids = (await db.execute(select(Session.derived_from["files"]).where(Session.derived_from["session_id"].astext == s.id,
                                                                         Session.derived_from["kind"].astext == KIND).limit(200))).scalars()
    base = next((k for k in kids if k and str(k[0].get("sha256")).lower() in shas), None)
    return core.off_record([(x["filename"], x["sha256"]) for x in base], _commit()) if base else None, None


async def carry(db, job: Job, s: Session, before: dict[str, str]) -> list[str]:
    """작업의 산출 덱에 기록을 잇는다 → 사람에게 말할 줄. 일괄 후보(variant)는 올릴 때 잇는다(`carry_to`)."""
    ids = job.output_file_ids or []
    kids = select(Session.id).where(Session.derived_from["session_id"].astext == s.id, Session.derived_from["kind"].astext == KIND).exists()
    marked = select(SessionFile.id).where(SessionFile.session_id == s.id, SessionFile.filename.like(f"%{SUFFIX}")).exists()
    if not (await db.execute(select(or_(kids, marked)))).scalar():
        return []                                              # 대부분의 세션 — 파일의 메타(수백 KB)를 읽지 않는다
    files = await svc.list_files(db, s.id)
    outs = [f for f in files if f.id in ids and f.kind == "output" and auto_svc.is_deck(f.filename)]
    record, why = await _source(db, s, files, job.args or {}, before) if outs else (None, None)
    said = [why] if why else []
    for f in outs if record else []:
        if why := await _carry_one(db, s, files, f, record, job.operation, kind="output", job_id=job.id):
            said.append(why)
    return said


async def _carry_one(db, s: Session, files: list[SessionFile], deck: SessionFile, record: dict, tool: str, *, kind: str, job_id: str | None) -> str | None:
    parts = _names(deck.meta)
    if parts is None:
        return None
    if lost := core.lost_parts(record, parts):
        rows = ", ".join(f"{p['pid']}({p.get('name') or '이름 없음'})" for p in lost[:5]) + (f" 외 {len(lost) - 5}개" if len(lost) > 5 else "")
        return f"켠 상세의 부품이 {deck.filename} 에 그대로 남아 있지 않아 상세의 기록(setdeck)을 잇지 않았습니다 — {rows}"
    if (await svc.include_status(db, s.id, deck.filename, unread=True)):
        return f"{deck.filename} 이 부르는 파일이 세션에 없어 상세의 기록(setdeck)을 잇지 않았습니다"
    new = core.carry_record(record, _marks(_closure(files, deck)), tool=tool, commit=_commit())
    await _put(db, s, _record_name(deck.filename), core.dump_record(new), kind=kind, job_id=job_id)
    return None


async def carry_to(db, child: Session, deck: SessionFile, origin: Session, job: Job | None) -> None:
    """일괄 후보를 자식 세션의 입력 덱으로 올릴 때 — 후보를 지은 잡이 읽은 덱의 기록을 잇는다."""
    files = await svc.list_files(db, origin.id)
    now = {f.filename: (auto_svc.file_sha256(f) or "").lower() for f in files if auto_svc.is_deck(f.filename)}
    if job is not None and (record := (await _source(db, origin, files, job.args or {}, now))[0]):
        await _carry_one(db, child, [deck], deck, record, job.operation, kind="input", job_id=None)


# ── 보기 ──────────────────────────────────────────────────────────────

async def look(db, user: User, session_id: str, file_id: int | None = None) -> dict:
    """세션의 덱이 켠 덱인지 — state: none(기록 없음) · building · failed · off(자리를 비운 기록) · on · mismatch(기록과 덱이 다름)."""
    s = await svc.get_viewable_session(db, user, session_id)
    if s is None:
        raise DeriveError(404, "not_found", "세션을 찾을 수 없습니다.")
    await finish(db, s)
    d = s.derived_from if isinstance(s.derived_from, dict) and s.derived_from.get("kind") == KIND else {}
    files = await svc.list_files(db, s.id)
    top = auto_svc.top_decks([f for f in files if f.kind == "input"])
    deck = next((f for f in files if f.id == file_id), None) if file_id is not None else top[0] if len(top) == 1 else None
    if deck is None and file_id is not None:
        raise DeriveError(404, "not_found", f"이 세션에 file_id={file_id} 가 없습니다")
    job = await db.get(Job, str(d["job_id"])) if d.get("job_id") else None
    if deck is None and job is not None:                      # 뒤의 작업이 켠 덱을 같은 이름으로 덮어썼으면 입력 덱이 없다 — 그 덱을 본다
        deck = next((f for f in files if f.filename == job.args["output"] and f.kind == "output" and not _fresh(f, job)), None)
    out = {"session_id": s.id, "base_session_id": d.get("session_id"), "job": job_view(job) if job is not None else None,
           "deck": None, "state": "none", "record": None, "record_file_id": None}
    if deck is None:
        state = (out["job"] or {}).get("state")
        return {**out, "state": state if state == "failed" else "building" if state in ("queued", "running") else "none"}
    record, f = await record_of(db, files, deck)
    return {**out, "deck": {"file_id": deck.id, "filename": deck.filename, "sha256": auto_svc.file_sha256(deck)},
            "state": "none" if f is None else "mismatch" if record is None else "on" if record["slots"] else "off",
            "record": record, "record_file_id": f.id if f is not None else None}
