# 이월 계획 묶음으로 앞 세션에서 새 세션을 짓는 파생 연산과 계보 읽기 · 요약 · 거절 쪽 보기(DF-RL1 · DF-RL7)
"""CAD 개정 따라가기 — 포털 이월 계약 v1.7 §1 · §2 · §5 단계 4 · 5 · §11, 계획 docs/01-plan/features/cad-revision-loop-1212.plan.md §2.1 · §2.4.

사용자 결정(12-12 DF-RL 묻는 것 여덟 — 고른 문장이 규격)
- 1 — 허브는 파생 연산 한 번(REST multipart — plan.json 과 동반 파일을 한 요청에)으로 묶음을 넘기고, 우리는 그 자리에서 새 세션을 지어 묶음을
  새 세션의 `carryover/<계획 sha256 앞 12>/`(새 파일 종류 carryover — 입력 덱으로 세지 않음)에 스트림으로 두고 계획의 files(sha256 · bytes)로
  대조한 뒤 적용 잡을 건다 — 파일마다 512 MB · 묶음 합 2 GB 상한이고 넘으면 413 과 넘은 파일 목록을 돌려준다.
- 6 — 파생 세션의 주인 · 보이기는 앞 세션 그대로이고(서비스 계정이 지어도 주인은 앞 세션 주인 · 지은 신원은 derived_from.by 감사 칸),
  task_key 는 앞 세션 것을, dev_rev 는 부른 쪽이 준 값이 있으면 그것을 없으면 앞 세션 것을 물려받으며, 인클루드 덱은 적용 뒤 펼친 한 파일을
  입력 덱으로 두고 원래 닫힘은 carryover 종류로 남긴다. review 가 남은 파생은 derived_from.state = draft 로 표시하고 auto_changes 줄에 그 표시를
  싣는다 · 같은 개정에 파생 세션이 여럿이면 계보의 머리(가장 늦은 final)를 다음 판의 원천으로 알려 준다. 새 파트가 덱에 안 들어간 파생도
  draft 다 — 닮은 옛 파트를 앞 덱이 일부러 지웠거나 사람이 넣지 않는다고 정한 것만 final 이다(사용자 결정 12-23 — plan_state).
- 8 — 요약은 1,500 자를 지키고 거절은 낱말별로 접는다({낱말: {수, 앞 PID 다섯}}) — 줄 목록은 view="refusals" 쪽 보기(20 줄 + next_cursor ·
  한 줄 120 자)로 따로 준다.

차례 — ① 묶음 크기(413) ② plan.json 읽기 · 계획 열쇠(plan_key = plan.json 바이트 sha256 앞 12 — 계약 §1) ③ 앞 세션 입력 파일에서 계획의 deck.sha256
인 덱(판 2 는 deck.includes 의 닫힘까지)을 찾는다 ④ 동반 파일을 새 세션 자리 `carryover/<plan_key>/` 에 흘려 쓰며 지문 · 크기 대조 ⑤ 같은 열쇠(앞
세션 · 계획 sha256 · 옵션 넷)의 파생이 있으면 그 세션을 돌려준다(묶음은 지운다) ⑥ 새 세션 · 덱 닫힘 서버 복사(종류 carryover) · 적용 잡 하나.
잡이 끝나면(`after_job` — 러너가 부른다 · 계보 · 파생을 읽을 때도 한 번 민다) 적용 산출 덱을 입력(input)으로 올린다 — 인클루드 덱은 적용 뒤
펼침 잡(strip `flatten_includes: true` · keywords 빈 목록 — 묶음 B (나))을 걸고 펼친 한 파일을 입력으로 — 건 잡 id 는
derived_from.flatten_job_id 이고 그 잡만 걸음이다(사용자 strip 은 닿지 않는다). 앞 세션은 손대지 않는다.

임시 이름(forks.md 묶음 C — 사용자 확인 전) — 응답 칸 · 거절 낱말 · 요약 칸. 상태 낱말은 계약 그대로(final · draft · 잡은 queued · running ·
done · failed).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import ulid
from sqlalchemy import func, or_, select, text

from app.config import settings
from app.models import Job, Session, SessionFile, User
from app.modules.auto import services as auto_svc
from app.modules.sessions.schemas import kind_of, public_origin
from app.runner import catalog
from app.shared import storage
from app.shared import visibility as vis

logger = logging.getLogger(__name__)

APPLY_OP = "apply_carryover_plan"
FLATTEN_OP = "strip"                      # 펼치기만(flatten_includes: true · keywords 없음 — RD 갈래 바이너리 · 묶음 B (나))
KIND = "carryover"                        # 새 파일 종류 — 입력 덱으로 세지 않는다(auto_changes · 자동 낙하는 input 만 본다)
PLAN_NAME = "plan.json"
BUNDLE_MAX_BYTES = 2 * 1024 ** 3          # 묶음 합 상한(결정 1)
OPTION_DEFAULTS = {"rebind": "refuse", "rebind_tol": None, "shared_nodes": "refuse",
                   "new_part_contacts": "report", "new_part_velocity": "report"}   # 적용 옵션 — 그대로 넘긴다(바이너리 기본값)
SUMMARY_MAX = 1500                        # 계약 §11 — 요약 보기 글자(MCP text 블록 — 들여쓰기 2 JSON 으로 잰다)
PAGE = 20                                 # 계약 §11 — 목록 한 쪽
LINE_MAX = 120                            # 결정 8 — 거절 한 줄
ANCESTORS_MAX = 5                         # 계보 응답의 앞 세션 줄(가까운 것부터) — 더 먼 것은 다섯째의 계보로 이어 읽는다
REPORT_READ_MAX = 64 * 1024 * 1024        # 적용 보고 JSON 을 읽는 상한(넘으면 요약 없이 그렇다고 말한다)
_COPY_CHUNK = 1 << 20
CURSOR_MAX = 1_000_000                    # 쪽 커서 상한 — 넘으면 400(SQL OFFSET 에 큰 수가 닿아 500 이던 것 · 검토 D7)
COPY_ROOM = 8                             # 요약 다시 접기의 여유 글자
JOB_STATE = {"queued": "queued", "running": "running", "succeeded": "done", "failed": "failed", "canceled": "failed"}


class DeriveError(Exception):
    """파생 거절 — HTTP 상태 · 낱말 · 사람 글 · 덧붙일 칸."""

    def __init__(self, status: int, error: str, detail: str, **extra):
        super().__init__(detail)
        self.status, self.error, self.detail, self.extra = status, error, detail, extra


def plan_key_of(plan_sha256: str) -> str:
    return plan_sha256[:12]


def options_of(raw: dict | None) -> dict:
    """옵션들의 비교 꼴 — 안 준 칸(그 칸이 없던 때 지은 세션도)은 바이너리 기본값으로 본다(같은 열쇠 판정 · 계보)."""
    raw = raw or {}
    out = {}
    for k, d in OPTION_DEFAULTS.items():
        v = raw.get(k)
        out[k] = d if v is None else (float(v) if k == "rebind_tol" else str(v))
    return out


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── 계획 읽기 ────────────────────────────────────────────────────────────

def read_plan(raw: bytes) -> dict:
    """plan.json — 객체 · files 표(객체) · deck 객체(sha256 글)만 본다. 나머지 꼴은 바이너리가 판정한다(판 1 · 2 정본은 C++ 리더)."""
    try:
        plan = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise DeriveError(400, "plan_unreadable", f"plan.json 을 JSON 으로 읽지 못했습니다({type(exc).__name__})") from None
    if not isinstance(plan, dict):
        raise DeriveError(400, "plan_unreadable", "plan.json 이 JSON 객체가 아닙니다")
    if not isinstance(plan.get("files"), dict):
        raise DeriveError(400, "plan_unreadable", "plan.json 에 files 표(객체)가 없습니다 — 동반 파일을 대조할 수 없습니다")
    deck = plan.get("deck")
    if not isinstance(deck, dict) or not isinstance(deck.get("sha256"), str) or not deck["sha256"]:
        raise DeriveError(400, "plan_unreadable", "plan.json 에 deck.sha256 이 없습니다 — 어느 덱의 계획인지 알 수 없습니다")
    # 판 · cad 꼴 — 여기서 읽는 칸이라 틀린 꼴은 400 으로 말한다(검토 D6 — 판 "v2" · [2] · cad "x" 가 500 이었다). 나머지 꼴은 바이너리가 판정한다
    v = plan.get("version")
    if v is not None and (not isinstance(v, int) or isinstance(v, bool)):
        raise DeriveError(400, "plan_unreadable", "plan.json 의 version 이 정수가 아닙니다")
    cad = plan.get("cad")
    if cad is not None and (not isinstance(cad, dict) or not isinstance(cad.get("new", {}) or {}, dict)):
        raise DeriveError(400, "plan_unreadable", "plan.json 의 cad · cad.new 가 객체가 아닙니다")
    np = new_project_of(plan)
    if np is not None:
        # 새 판 과제 id 는 linked_cad · derived_from 에 그대로 실린다 — 세션 칸과 같은 꼴로 본다(검토 D4 — 3000 자가 128 상한 밖으로 들어갔다)
        from pydantic import ValidationError

        from app.modules.sessions.schemas import LinkedCad
        try:
            LinkedCad(project_id=np)
        except ValidationError:
            raise DeriveError(400, "plan_unreadable", "plan.json 의 cad.new.project_id 가 과제 id 꼴(1 ~ 128 자)이 아닙니다") from None
    return plan


def left_out(plan: dict) -> list[dict]:
    """덱에 넣지 않은 새 파트 줄(added[]) — 지은 조각(fragment.ok)이 없는 것 전부. 까닭은 가리지 않는다."""
    rows = plan.get("added") if isinstance(plan.get("added"), list) else []
    return [a for a in rows if isinstance(a, dict) and not (isinstance(a.get("fragment"), dict) and a["fragment"].get("ok") is True)]


def plan_state(plan: dict) -> str:
    """review 줄이 하나라도 있거나 새 파트가 덱에 안 들어갔으면 draft · 없으면 final(결정 6 · 계약 v1.7 §1 — forks A1 (가) · 새 파트는 사용자
    결정 12-23 「사람이 보기 전에는 자동 해석에 들어가지 않게」)."""
    rows = plan.get("parts") if isinstance(plan.get("parts"), list) else []
    if any(isinstance(r, dict) and r.get("action") == "review" for r in rows):
        return "draft"
    return "final" if all(_may_stay_out(a) for a in left_out(plan)) else "draft"


def _may_stay_out(row: dict) -> bool:
    """덱에 없어도 되는 새 파트인가 — 닮은 옛 파트를 앞 덱이 일부러 지웠거나(removed_in_deck — 같은 간소화), 사람이 넣지 않는다고 정했다
    (decided {action: leave_out, by: human}). llm · rule 이 정한 것은 사람이 볼 때까지 초안이다."""
    sug = row.get("suggestion") if isinstance(row.get("suggestion"), dict) else {}
    said = sug.get("decided") if isinstance(sug.get("decided"), dict) else {}
    return sug.get("removed_in_deck") is True or (said.get("action") == "leave_out" and said.get("by") == "human")


def plan_includes(plan: dict) -> list[dict]:
    inc = (plan.get("deck") or {}).get("includes")
    return [i for i in inc if isinstance(i, dict)] if isinstance(inc, list) else []


def new_project_of(plan: dict) -> str | None:
    v = ((plan.get("cad") or {}).get("new") or {}).get("project_id")
    return str(v) if isinstance(v, (str, int)) and str(v) else None


def _bad_name(name: str) -> bool:
    return (not name or name in (".", "..", PLAN_NAME) or "/" in name or "\\" in name or "\x00" in name
            or storage.safe_relpath(name) != name)


# ── 묶음 받기 ────────────────────────────────────────────────────────────

class Part:
    """받은 파일 하나 — 이름 · 크기 · 읽기(파일 꼴 객체). REST 는 UploadFile 을 감싼다."""

    def __init__(self, name: str, size: int | None, fileobj):
        self.name, self.size, self.fileobj = name, size, fileobj


def check_sizes(plan_part: Part, parts: list[Part]) -> None:
    cap = settings.max_upload_mb * 1024 * 1024
    over = [{"name": p.name, "bytes": p.size, "limit": cap} for p in [plan_part, *parts] if p.size is not None and p.size > cap]
    total = sum(p.size or 0 for p in [plan_part, *parts])
    if over or total > BUNDLE_MAX_BYTES:
        why = (f"파일마다 {settings.max_upload_mb} MB 를 넘는 파일이 있습니다" if over
               else f"묶음 합 {total} 바이트가 상한 {BUNDLE_MAX_BYTES} 바이트를 넘습니다")
        raise DeriveError(413, "too_large", why, files=over, total_bytes=total, total_limit=BUNDLE_MAX_BYTES)


def _stream(fileobj, dest: Path, cap: int) -> tuple[str, int]:
    """파일 꼴 객체를 dest 에 조각으로 흘려 쓰며 sha256 · 크기를 잰다(통째로 메모리에 읽지 않는다). cap 을 넘으면 멈춘다."""
    h, n = hashlib.sha256(), 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as out:
        while True:
            chunk = fileobj.read(_COPY_CHUNK)
            if not chunk:
                break
            n += len(chunk)
            if n > cap:
                raise DeriveError(413, "too_large", f"{dest.name}: 받는 중에 상한 {cap} 바이트를 넘었습니다",
                                  files=[{"name": dest.name, "bytes": n, "limit": cap}])
            h.update(chunk)
            out.write(chunk)
    return h.hexdigest(), n


def stage_bundle(plan: dict, parts: list[Part], dest_dir: Path) -> list[dict]:
    """동반 파일을 dest_dir 에 흘려 쓰고 계획의 files 표와 대조 → [{name, sha256, bytes}]. 하나라도 어긋나면 모두 모아 400(bundle_mismatch)."""
    cap = settings.max_upload_mb * 1024 * 1024
    table = plan["files"]
    problems: list[dict] = []
    for name in table:
        if not isinstance(name, str) or _bad_name(name):
            problems.append({"name": str(name), "why": "bad_name"})
    seen: dict[str, Part] = {}
    for p in parts:
        if _bad_name(p.name):
            problems.append({"name": p.name, "why": "bad_name"})
        elif p.name in seen:
            problems.append({"name": p.name, "why": "duplicate"})
        elif p.name not in table:
            problems.append({"name": p.name, "why": "extra"})
        else:
            seen[p.name] = p
    for name in table:
        if isinstance(name, str) and not _bad_name(name) and name not in seen:
            problems.append({"name": name, "why": "missing"})
    if problems:
        raise DeriveError(400, "bundle_mismatch", "동반 파일이 계획의 files 표와 맞지 않습니다", files=problems)
    out = []
    for name, p in seen.items():
        want = table[name] if isinstance(table[name], dict) else {}
        sha, n = _stream(p.fileobj, dest_dir / name, cap)
        if isinstance(want.get("bytes"), int) and want["bytes"] != n:
            problems.append({"name": name, "why": "bytes", "expected": want["bytes"], "got": n})
        elif str(want.get("sha256") or "").lower() != sha:
            problems.append({"name": name, "why": "sha256"})
        out.append({"name": name, "sha256": sha, "bytes": n})
    if problems:
        raise DeriveError(400, "bundle_mismatch", "동반 파일의 지문 · 크기가 계획의 files 표와 다릅니다", files=problems)
    return out


# ── 앞 세션의 덱 닫힘 ─────────────────────────────────────────────────────

async def find_deck(db, prior: Session, plan: dict) -> tuple[SessionFile, list[SessionFile]]:
    """앞 세션 입력 파일에서 계획의 deck.sha256 인 덱과 (판 2) deck.includes 의 파일들을 찾는다. 이름이 계획 deck.relpath 와 같은 것을 먼저."""
    inputs = await auto_svc.session_inputs(db, prior)
    want = plan["deck"]["sha256"].lower()
    rel = str(plan["deck"].get("relpath") or "")
    hits = [f for f in inputs if (auto_svc.file_sha256(f) or "").lower() == want]
    if not hits:
        raise DeriveError(409, "deck_not_found",
                          f"앞 세션 {prior.id} 의 입력 파일에 계획의 덱(sha256 {want[:12]}…)이 없습니다 — 계획을 지은 덱을 앞 세션에 두십시오")
    hits.sort(key=lambda f: (f.filename.rsplit("/", 1)[-1] != rel.rsplit("/", 1)[-1], f.id))
    deck = hits[0]
    folder = PurePosixPath(deck.filename).parent
    by_name = {f.filename: f for f in await _all_files(db, prior)}
    incs, bad = [], []
    for inc in plan_includes(plan):
        relpath = str(inc.get("relpath") or "")
        name = str(folder / relpath) if str(folder) != "." else relpath
        f = by_name.get(name)
        if f is None:
            bad.append({"relpath": relpath, "why": "missing"})
        elif (auto_svc.file_sha256(f) or "").lower() != str(inc.get("sha256") or "").lower():
            bad.append({"relpath": relpath, "why": "sha256"})
        else:
            incs.append(f)
    if bad:
        raise DeriveError(409, "include_not_found", "계획의 deck.includes 와 앞 세션의 인클루드 파일이 맞지 않습니다", includes=bad)
    return deck, incs


async def _all_files(db, s: Session) -> list[SessionFile]:
    return list((await db.execute(select(SessionFile).where(SessionFile.session_id == s.id).order_by(SessionFile.id))).scalars())


def output_names(deck_name: str, plan_key: str) -> tuple[str, str]:
    """적용 산출 덱 · 보고 이름 — 덱 폴더 안(인클루드 덱은 산출이 덱 폴더여야 한다 — 카탈로그 output)."""
    p = PurePosixPath(deck_name)
    stem = f"{p.stem}_{plan_key}"
    folder = "" if str(p.parent) == "." else f"{p.parent}/"
    return f"{folder}{stem}{p.suffix or '.k'}", f"{folder}{stem}_carryover.json"


# ── 같은 열쇠 ────────────────────────────────────────────────────────────

async def find_same(db, prior_id: str, plan_sha: str, opts: dict) -> Session | None:
    """같은 열쇠(앞 세션 · 계획 sha256 · 옵션 넷)의 파생 — 계획 파일 지문과 적용 잡 인자로 가린다(새 칸 없이)."""
    pk = plan_key_of(plan_sha)
    rows = (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == prior_id,
                                                   Session.derived_from["plan_key"].astext == pk)
                             .order_by(Session.created_at, Session.id))).scalars().all()
    for s in rows:
        f = (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id,
                                                        SessionFile.filename == f"{KIND}/{pk}/{PLAN_NAME}"))).scalar_one_or_none()
        if f is None or (f.sha256 or "").lower() != plan_sha:
            continue
        job = await apply_job(db, s)
        if job is not None and options_of(job.args) == opts:
            return s
    return None


async def apply_job(db, s: Session) -> Job | None:
    if (s.derived_from or {}).get("kind") in ("app", "setdeck"):
        return None                                  # 부품 앱이 돌려준 세션 · 상세를 켠 세션 — 사용자가 그 안에서 돌린 적용 잡은 계보의 걸음이 아니다
    return (await db.execute(select(Job).where(Job.session_id == s.id, Job.operation == APPLY_OP)
                             .order_by(Job.created_at, Job.id).limit(1))).scalar_one_or_none()


def job_view(job: Job | None) -> dict | None:
    if job is None:
        return None
    state = JOB_STATE.get(job.status, job.status)
    detail = None
    if job.status == "canceled":
        detail = "적용 잡이 취소되었습니다"
    elif job.status == "failed":
        detail = ((job.error_summary or "").strip().splitlines() or ["적용 잡이 실패했습니다"])[0][:200]
    return {"id": job.id, "state": state, "detail": detail}


# ── 파생 ────────────────────────────────────────────────────────────────

def _linked(s: Session | None) -> bool:
    cad = s.linked_cad if s is not None and isinstance(s.linked_cad, dict) else {}
    return bool(cad.get("project_id"))


async def may_derive(db, user: User, prior: Session | None) -> bool:
    """앞 세션 주인, 또는 서비스 계정(KOORM_AUTO_SERVICE_EMAILS)이고 앞 세션이 StepForge 에 묶였을 때만 — 주인은 늘 앞 세션 주인이다(결정 6).
    사용자 결정 12-19 검토 D2 「서비스 계정의 파생은 앞 세션이 StepForge 에 묶인 세션(linked_cad.project_id 가 있는 세션)일 때만 받고 아니면 404」
    — 묶이지 않은 남의 비공개 세션 덱을 파생 사본으로 받아 가던 길을 막는다(자동 사슬의 앞 세션은 묶여 있다)."""
    return prior is not None and (prior.user_id == user.id or (auto_svc.is_service(user) and _linked(prior)))


async def derive(db, user: User, prior_id: str, plan_part: Part, parts: list[Part], *, linked_cad: dict | None = None,
                 dev_rev: str | None = None, name: str | None = None, options: dict | None = None, moves: list[dict] | None = None) -> dict:
    """moves 는 부착 검토에서 지은 옮긴 안의 이동이다(sessions/attachment.follow) — 새로 지은 세션의 계보에 적는다."""
    prior = await db.get(Session, prior_id)
    if not await may_derive(db, user, prior):
        raise DeriveError(404, "not_found", "세션을 찾을 수 없습니다.")
    check_sizes(plan_part, parts)
    raw_opts = {k: v for k, v in (options or {}).items() if k in OPTION_DEFAULTS and v is not None}
    opts = options_of(raw_opts)
    for k in ("new_part_contacts", "new_part_velocity"):   # 기본값은 넘기지 않는다 — 이 칸을 모르는 옛 바이너리는 모르는 키로 거절한다
        if raw_opts.get(k) == OPTION_DEFAULTS[k]:
            del raw_opts[k]

    sid = ulid.new().str
    owner_id, prior_sid = prior.user_id, prior.id
    sess_dir = storage.session_abs_dir(owner_id, sid)
    # 묶음을 흘려 쓰고 지문을 재는 동안(파일마다 512 MB · 합 2 GB) 트랜잭션을 열어 두지 않고(바뀐 것 목록의 울타리) 이벤트 루프도 막지 않는다
    # (쓰레드에서 — 올리기와 같은 규칙). 읽은 객체는 만료되지 않는다(expire_on_commit=False).
    await db.commit()
    try:
        # ② 계획 — 새 세션 자리에 흘려 쓰며 지문을 잰다(계획 열쇠가 그 지문이다)
        tmp_plan = sess_dir / KIND / f".{PLAN_NAME}.incoming"
        plan_sha, plan_bytes = await asyncio.to_thread(_stream, plan_part.fileobj, tmp_plan, settings.max_upload_mb * 1024 * 1024)
        plan = read_plan(await asyncio.to_thread(tmp_plan.read_bytes))
        pk = plan_key_of(plan_sha)
        bundle_dir = sess_dir / KIND / pk
        bundle_dir.mkdir(parents=True, exist_ok=True)
        os.replace(tmp_plan, bundle_dir / PLAN_NAME)
        # ③ 앞 세션의 덱 닫힘
        # 인클루드 덱 — 닫힘을 그대로 복사해 적용하고(산출은 덱 폴더 · *INCLUDE 줄 그대로) 적용 뒤 펼침 잡이 한 파일로 펼친다(결정 6 ·
        # 묶음 B (나) — after_job_session)
        deck, incs = await find_deck(db, prior, plan)
        if int(plan.get("version") or 0) == 1 and (deck.meta or {}).get("includes"):
            # 판 1 계획은 인클루드 덱을 받지 않는다(바이너리 deck_include) — 세션을 짓기 전에 같은 낱말로 말한다(검토 D13)
            raise DeriveError(422, "deck_include", "판 1 계획은 *INCLUDE 가 있는 덱에 적용할 수 없습니다 — 판 2 계획(deck.includes)으로 다시 지으십시오")
        out_name, report_name = output_names(deck.filename, pk)
        args = {"model": deck.filename, "plan": f"{KIND}/{pk}/{PLAN_NAME}", "output": out_name, "report": report_name, **raw_opts}
        errs = catalog.validate_args(APPLY_OP, args)
        if errs:
            raise DeriveError(422, "bad_args", "적용 잡 인자 검증 실패: " + "; ".join(errs))
        # ④ 동반 파일 · 앞 세션 덱 닫힘 복사 — 잠금 트랜잭션 앞에서(긴 IO 동안 트랜잭션 · 잠금을 쥐지 않는다 · 검토 D8)
        await db.commit()
        staged = await asyncio.to_thread(stage_bundle, plan, parts, bundle_dir)
        for f in [deck, *incs]:
            dest = storage.resolve_within(sess_dir, f.filename)
            dest.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.copy2, storage.abs_path(f.rel_path), dest)
        # ⑤ 같은 열쇠 — 짧은 트랜잭션 안에서 잠그고 본다(두 요청이 같은 열쇠로 둘을 짓지 않게)
        await db.commit()
        lock = int.from_bytes(hashlib.sha256(f"derive:{prior_sid}:{plan_sha}:{json.dumps(opts, sort_keys=True)}".encode())
                              .digest()[:8], "big", signed=True)
        await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock})
        same = await find_same(db, prior_sid, plan_sha, opts)
        if same is not None:
            await db.commit()
            shutil.rmtree(sess_dir, ignore_errors=True)
            await after_job_session(db, same)
            job = await apply_job(db, same)
            # job_id · job_state 는 같은 적용 잡을 말한다(검토 D9 — 상태만 펼침 잡을 말해 엇갈렸다 · 지금 걸음은 계보의 job)
            return {"session_id": same.id, "job_id": job.id if job else None, "state": same.derived_from.get("state"),
                    "plan_key": pk, "created": False, "job_state": (job_view(job) or {}).get("state")}
        # ⑥ 새 세션 · 덱 닫힘 복사 · 적용 잡
        prior = await db.get(Session, prior_sid)
        cad = dict(linked_cad) if linked_cad else ({"project_id": new_project_of(plan), "revision": None}
                                                   if new_project_of(plan) else None)
        row = Session(id=sid, user_id=owner_id, name=(name or f"{prior.name} ({pk})")[:255],
                      description=f"이월 파생 — 앞 세션 {prior_sid} · 계획 {pk}",
                      storage_path=storage.session_rel_dir(owner_id, sid), visibility=prior.visibility,
                      task_key=prior.task_key, dev_rev=dev_rev or prior.dev_rev, linked_cad=cad,
                      derived_from={"session_id": prior_sid, "plan_key": pk, "step_forge_project": new_project_of(plan),
                                    "at": now_iso(), "by": user.email, "state": plan_state(plan), "kind": KIND,
                                    **({"moves": moves} if moves else {})})
        db.add(row)
        await db.flush()
        for f in [deck, *incs]:
            db.add(SessionFile(session_id=sid, filename=f.filename, rel_path=f"{row.storage_path}/{f.filename}", kind=KIND,
                               size_bytes=f.size_bytes, sha256=f.sha256, meta=f.meta))
        db.add(SessionFile(session_id=sid, filename=f"{KIND}/{pk}/{PLAN_NAME}", rel_path=f"{row.storage_path}/{KIND}/{pk}/{PLAN_NAME}",
                           kind=KIND, size_bytes=plan_bytes, sha256=plan_sha))
        for s in staged:
            db.add(SessionFile(session_id=sid, filename=f"{KIND}/{pk}/{s['name']}", rel_path=f"{row.storage_path}/{KIND}/{pk}/{s['name']}",
                               kind=KIND, size_bytes=s["bytes"], sha256=s["sha256"]))
        job = Job(id=ulid.new().str, session_id=sid, user_id=owner_id, operation=APPLY_OP, args=args, status="queued")
        db.add(job)
        await db.commit()
        return {"session_id": sid, "job_id": job.id, "state": row.derived_from["state"], "plan_key": pk, "created": True,
                "job_state": "queued"}
    except BaseException:
        await db.rollback()
        if (await db.get(Session, sid)) is None:
            shutil.rmtree(sess_dir, ignore_errors=True)
        raise


async def derive_from_refs(db, user: User, prior_id: str, body) -> dict:
    """JSON 꼴 파생(사용자 결정 12-19 A3 (나)) — 묶음이 이미 올라간 세션 파일을 서버 안에서 읽어 multipart 꼴과 같은 길(derive)로 짓는다.

    묶음 파일은 부른 사람이 읽을 수 있어야 한다(보이는 세션 · 서비스 계정의 묶인 세션 — sessions/services.get_readable_file). plan.json 은
    파일 이름의 마지막 조각이 plan.json 인 것 하나, 나머지는 마지막 조각을 이름으로 계획 files 표와 대조한다(게이트웨이가 옮긴
    carryover/<plan_key>/ 아래 파일 그대로)."""
    from app.modules.sessions import services as sess_svc
    prior = await db.get(Session, prior_id)
    if not await may_derive(db, user, prior):            # 묶음을 열기 전에 — 남의 세션 묶음 파일을 열어 보는 길이 되지 않게
        raise DeriveError(404, "not_found", "세션을 찾을 수 없습니다.")
    rows = []
    for fid in dict.fromkeys(body.bundle_file_ids):
        f = await sess_svc.get_readable_file(db, user, body.bundle_session_id, fid)
        if f is None:
            raise DeriveError(404, "not_found", f"묶음 세션 {body.bundle_session_id} 에 읽을 수 있는 file_id={fid} 가 없습니다")
        rows.append(f)
    plans = [f for f in rows if f.filename.rsplit("/", 1)[-1] == PLAN_NAME]
    if len(plans) != 1:
        raise DeriveError(400, "plan_unreadable" if not plans else "bundle_mismatch",
                          "묶음에 plan.json 이 없습니다" if not plans else "묶음에 plan.json 이 둘 이상입니다",
                          **({} if not plans else {"files": [{"name": PLAN_NAME, "why": "duplicate"}]}))
    opened = []
    try:
        def _open(f):
            p = storage.abs_path(f.rel_path)
            if not p.is_file():
                raise DeriveError(404, "not_found", f"{f.filename}: 파일 실물이 없습니다")
            h = p.open("rb")
            opened.append(h)
            return Part(f.filename.rsplit("/", 1)[-1], p.stat().st_size, h)
        plan_part = _open(plans[0])
        parts = [_open(f) for f in rows if f is not plans[0]]
        return await derive(db, user, prior_id, plan_part, parts,
                            linked_cad=body.linked_cad.model_dump() if body.linked_cad is not None else None,
                            dev_rev=body.dev_rev.strip() if body.dev_rev else None, name=body.name,
                            options={"rebind": body.rebind, "rebind_tol": body.rebind_tol, "shared_nodes": body.shared_nodes,
                                     "new_part_contacts": body.new_part_contacts, "new_part_velocity": body.new_part_velocity})
    finally:
        for h in opened:
            h.close()


# ── 잡이 끝난 뒤 — 적용 산출 덱을 입력으로(인클루드 덱은 펼친 한 파일을) ──────────────────────────

def flat_name(deck_name: str) -> str:
    """펼친 덱 이름 — 같은 폴더 · 줄기 뒤 `_flat`."""
    p = PurePosixPath(deck_name)
    folder = "" if str(p.parent) == "." else f"{p.parent}/"
    return f"{folder}{p.stem}_flat{p.suffix or '.k'}"


async def flatten_job(db, s: Session) -> Job | None:
    """시스템이 건 펼침 잡 — derived_from.flatten_job_id 에 적은 그 잡만 걸음으로 본다. 사용자가 그 세션에서 돌린 strip 은 어떤 꼴이든(펼치기
    포함) 파생의 입력 덱 · 계보 job · 머리 · auto_changes 에 닿지 않는다(사용자 결정 12-20 PY 둘째 검토 D1 「잡 id 를 적어 그것만」 — 세션의 첫
    strip + flatten_includes 를 걸음으로 읽어 사용자 strip 산출이 입력 덱이 되던 길)."""
    jid = s.derived_from.get("flatten_job_id") if isinstance(s.derived_from, dict) else None
    return await db.get(Job, str(jid)) if jid else None          # derived_from 은 서버만 쓴다(queue_flatten)


async def derive_job(db, s: Session) -> Job | None:
    """파생 세션의 지금 걸음 — 펼침 잡이 있으면 그것(적용은 이미 끝났다), 없으면 적용 잡. 상세를 켠 세션은 그 덱을 지은 잡."""
    if (s.derived_from or {}).get("kind") == "setdeck":
        return await db.get(Job, str(s.derived_from.get("job_id")))
    return await flatten_job(db, s) or await apply_job(db, s)


async def queue_flatten(db, s: Session, model: str) -> Job:
    """펼치기만 strip 잡 하나(이미 있으면 그것) — model 은 *INCLUDE 가 남은 덱(세션 파일 이름). keywords 는 빈 목록으로 싣는다 — 옛 카탈로그(keywords
    필수)와 새 카탈로그(없어도 됨)가 함께 받고, 바이너리는 `keywords: []` 를 「펼치기만」 으로 읽는다(RD 갈래). 건 잡 id 는 derived_from 의
    `flatten_job_id` 에 적는다(검토 D1 — 그 잡만 걸음이다). 세션 행을 잠그고 다시 읽어 러너 훅 · 계보 읽기가 한꺼번에 밀어도 잡은 하나다."""
    await db.execute(select(Session).where(Session.id == s.id).with_for_update().execution_options(populate_existing=True))
    j = await flatten_job(db, s)
    if j is not None:
        return j
    args = {"model": model, "output": flat_name(model), "keywords": [], "flatten_includes": True}
    errs = catalog.validate_args(FLATTEN_OP, args)
    if errs:
        raise DeriveError(422, "bad_args", "펼침 잡 인자 검증 실패: " + "; ".join(errs))
    j = Job(id=ulid.new().str, session_id=s.id, user_id=s.user_id, operation=FLATTEN_OP, args=args, status="queued")
    db.add(j)
    s.derived_from = {**s.derived_from, "flatten_job_id": j.id}      # 새 dict 로 — JSONB 칸 바뀜을 ORM 이 알게
    return j


async def _promote_to_input(db, s: Session, out: str | None, demote: str | None = None) -> bool:
    f = (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id, SessionFile.filename == out))).scalar_one_or_none()
    if f is None or f.kind == "input":
        return False
    f.kind = "input"
    if demote:
        g = (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id, SessionFile.filename == demote))).scalar_one_or_none()
        if g is not None and g.kind in ("input", "output"):
            g.kind = KIND                            # *INCLUDE 가 남은 덱 — 입력 덱으로 세지 않는다
    s.updated_at = func.clock_timestamp()
    await db.commit()
    await db.refresh(s, ["updated_at"])          # 식이 아니라 굳은 값을 들고 있게
    return True


async def after_job_session(db, s: Session) -> bool:
    """파생 세션의 걸음을 민다(한 번 · 여러 번 불러도 같다) → 입력 덱을 올렸으면 True.

    - 펼침 잡이 있으면 — 성공했을 때 펼친 덱을 input 으로, *INCLUDE 가 남은 덱은 carryover 로.
    - 적용 잡이 성공했으면 — 산출 덱에 *INCLUDE 가 남았으면(인클루드 덱) 펼침 잡을 걸고, 아니면 산출 덱을 input 으로.
    세션 행의 고친 때를 지금(DB 시계)으로 — auto_changes 가 이 세션을 새 입력 덱과 함께 다시 낸다(커서가 산출 등록 때를 지나쳤어도)."""
    if not isinstance(s.derived_from, dict):
        return False
    fj = await flatten_job(db, s)
    if fj is not None:
        if fj.status != "succeeded":
            return False
        return await _promote_to_input(db, s, (fj.args or {}).get("output"), demote=(fj.args or {}).get("model"))
    job = await apply_job(db, s)
    if job is None or job.status != "succeeded":
        return False
    out = (job.args or {}).get("output")
    f = (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id, SessionFile.filename == out))).scalar_one_or_none()
    if f is None or f.kind == "input":
        return False
    if (f.meta or {}).get("includes"):
        await queue_flatten(db, s, out)
        await db.commit()
        return False
    return await _promote_to_input(db, s, out)


async def after_job(db, job_id: str) -> None:
    """러너가 잡을 끝낸 뒤 부른다 — 파생 세션의 적용 잡 · 펼침 잡이면 다음 걸음을. 깨져도 잡 기록은 그대로(로그만)."""
    try:
        job = await db.get(Job, job_id)
        if job is None or job.operation not in (APPLY_OP, FLATTEN_OP):
            return
        s = await db.get(Session, job.session_id)
        if s is not None and isinstance(s.derived_from, dict):
            await after_job_session(db, s)
    except Exception:  # noqa: BLE001 — 계보 · 상태 읽기가 다시 민다
        logger.exception("derive after_job %s crashed", job_id)
        await db.rollback()


# ── 요약 · 거절 쪽 보기(결정 8) ───────────────────────────────────────────────

def fold(problems) -> dict:
    """[{pid, kind, detail}] → {낱말: {count, pids: [앞 PID 다섯]}}(계약 §2 접기) — 많은 차례."""
    out: dict[str, dict] = {}
    for p in problems or []:
        if not isinstance(p, dict):
            continue
        k = str(p.get("kind") or "other")
        slot = out.setdefault(k, {"count": 0, "pids": []})
        slot["count"] += 1
        pid = p.get("pid")
        if isinstance(pid, int) and pid and pid not in slot["pids"] and len(slot["pids"]) < 5:
            slot["pids"].append(pid)
    return dict(sorted(out.items(), key=lambda kv: (-kv[1]["count"], kv[0])))


def _counts(rows, key) -> dict:
    out: dict[str, int] = {}
    for r in rows or []:
        if isinstance(r, dict) and r.get(key) is not None:
            out[str(r[key])] = out.get(str(r[key]), 0) + 1
    return out


def text_len(obj) -> int:
    """MCP text 블록 글자 수 — 들여쓰기 2 · 한글 그대로(계약 §11 잼 기준)."""
    return len(json.dumps(obj, ensure_ascii=False, indent=2))


def summarize(report: dict | None, plan: dict | None, *, plan_key: str, budget: int = SUMMARY_MAX) -> dict:
    """적용 보고(dynaforge-carryover-apply) → 요약(budget 자 안 · 거절 · 경고는 낱말 접기). 넘치면 적은 낱말부터 덜고 truncated.

    budget 은 이 요약이 들어갈 응답 전체가 1,500 자(계약 §11)를 지키도록 부르는 쪽이 남은 자리를 준다."""
    plan = plan or {}
    rows = plan.get("parts") if isinstance(plan.get("parts"), list) else []
    added = plan.get("added") if isinstance(plan.get("added"), list) else []
    counts = _counts(rows, "action")
    if added:
        counts["add"] = len(added)
    out_parts = {"left_out": len(left_out(plan))} if added else {}        # 덱에 넣지 않은 새 파트 수(사용자 결정 12-23) — 새 파트가 없으면 싣지 않는다
    if report is None:
        return _trim({"plan_key": plan_key, "counts": counts, **out_parts, "report": None, "truncated": False, "next_cursor": None}, budget)
    parts = report.get("parts") if isinstance(report.get("parts"), list) else []
    rep_added = report.get("added") if isinstance(report.get("added"), list) else []
    results = _counts([*parts, *rep_added], "result")
    inv = sum(int(r.get("inverted_after") or 0) for r in parts if isinstance(r, dict))
    flip = sum(int(r.get("flipped") or 0) for r in parts if isinstance(r, dict))
    deck = report.get("deck") if isinstance(report.get("deck"), dict) else {}
    out = {"plan_key": plan_key, "ok": bool(report.get("ok")), "output_written": bool(report.get("output_written")),
           "deck": {"sha256_in": deck.get("sha256_in"), "sha256_out": deck.get("sha256_out")},
           "counts": counts, **out_parts, "results": results,
           "refusals": fold(report.get("problems")), "warnings": fold(report.get("warnings")),
           "quality": {"inverted": inv, "flipped": flip}, "shift": report.get("shift"),
           "touches_changed": len(report.get("touches_changed") or []), "truncated": False, "next_cursor": None}
    # 다시 잇기 · 나눠 쓰는 절점(RB 보고 칸 policy · rebind[] · shared[] — 사용자 결정 12-19 이름 확정) — 기본 정책(refuse · refuse)이고 줄이
    # 없으면 싣지 않는다(옛 바이너리 보고에는 칸이 없다). 엔티티 표는 보고 JSON 그대로(콘솔 「개정 따라가기」)
    pol = report.get("policy") if isinstance(report.get("policy"), dict) else None
    rb = [e for e in (report.get("rebind") or []) if isinstance(e, dict)]
    sh = [e for e in (report.get("shared") or []) if isinstance(e, dict)]
    if pol and (pol.get("rebind") != "refuse" or pol.get("shared_nodes") != "refuse" or pol.get("rebind_tol") is not None
                or pol.get("new_part_contacts", "report") != "report" or pol.get("new_part_velocity", "report") != "report") or rb or sh:
        out["policy"] = pol
    if rb:
        mm = [e["max_mm"] for e in rb if isinstance(e.get("max_mm"), (int, float))]
        out["rebind"] = {"count": len(rb), "refused": sum(len(e.get("refused") or []) for e in rb), "max_mm": max(mm) if mm else None}
    if sh:
        ratios = [e["min_ratio"] for e in sh if isinstance(e.get("min_ratio"), (int, float))]
        out["shared"] = {"count": len(sh), "unchecked": sum(int(e.get("unchecked") or 0) for e in sh),
                         "min_ratio": min(ratios) if ratios else None}
    # 새 파트의 접촉(added[].contacts — DF-RL3 (e)) — 물려받은 수와 사람이 볼 수만(목록은 보고 JSON · 콘솔 「개정 따라가기」)
    cs = [a["contacts"] for a in rep_added if isinstance(a, dict) and isinstance(a.get("contacts"), dict)]
    if cs:
        out["contacts"] = {k: sum(len(c.get(k) or []) for c in cs) for k in ("inherited", "review")}
    return _trim(out, budget)


def _trim(out: dict, budget: int) -> dict:
    """budget 자 지키기 — 경고 낱말부터, 그다음 거절 낱말을 적은 것부터 던다(줄 목록은 view="refusals"). 그래도 넘으면 덧붙인 칸, 그다음
    계획 줄 · 결과 낱말(남이 지은 계획이라 낱말이 많을 수 있다 — 검토 D3)을 적은 것부터 던다."""
    for key in ("warnings", "refusals"):
        while text_len(out) > budget and out.get(key):
            last = list(out[key])[-1]
            out[key] = {k: v for k, v in out[key].items() if k != last}
            out["truncated"] = True
    for key in ("contacts", "shared", "rebind", "policy", "shift"):
        if text_len(out) > budget and key in out:
            out.pop(key)
            out["truncated"] = True
    for key in ("results", "counts"):
        while text_len(out) > budget and out.get(key):
            least = min(out[key], key=lambda k: (out[key][k], k))
            out[key] = {k: v for k, v in out[key].items() if k != least}
            out["truncated"] = True
    return out


def refusal_page(report: dict | None, cursor: str | None) -> dict:
    """거절 줄 쪽 보기 — 20 줄 + next_cursor · 한 줄 120 자(결정 8). 커서는 불투명 글(앞 쪽의 next_cursor 그대로)."""
    rows = [p for p in ((report or {}).get("problems") or []) if isinstance(p, dict)]
    start = _decode_cursor(cursor)
    items = []
    for p in rows[start:start + PAGE]:
        t = str(p.get("detail") or "")
        items.append({"pid": p.get("pid") or None, "kind": p.get("kind"), "text": t if len(t) <= LINE_MAX else t[:LINE_MAX - 1] + "…"})
    end = start + len(items)
    return {"items": items, "total": len(rows), "next_cursor": _encode_cursor(end) if end < len(rows) else None}


def _encode_cursor(n: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": n}).encode()).decode().rstrip("=")


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        n = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))["o"]
        if not isinstance(n, int) or isinstance(n, bool) or n < 0 or n > CURSOR_MAX:
            raise ValueError
        return n
    except Exception:  # noqa: BLE001 — 남이 준 글이다
        raise DeriveError(400, "bad_cursor", "커서를 읽을 수 없습니다 — 앞 응답의 next_cursor 를 그대로 주십시오") from None


def _read_json(path: Path) -> dict | None:
    try:
        if not path.is_file() or path.stat().st_size > REPORT_READ_MAX:
            return None
        d = json.loads(path.read_bytes())
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


async def _session_json(db, s: Session, filename: str | None) -> dict | None:
    if not filename:
        return None
    f = (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id, SessionFile.filename == filename))).scalar_one_or_none()
    return None if f is None else await asyncio.to_thread(_read_json, storage.abs_path(f.rel_path))   # 보고는 클 수 있다(64 MB 까지)


# ── 계보 읽기 ────────────────────────────────────────────────────────────

async def _viewable(db, user: User, s: Session | None) -> bool:
    """계보 읽기 — 내 것 · 공개 범위로 보이는 세션, 서비스 계정은 더해 StepForge 에 묶인 세션(검토 D9 — 파생과 같은 범위)."""
    if s is None:
        return False
    if s.user_id == user.id or (auto_svc.is_service(user) and _linked(s)):
        return True
    owner = await db.get(User, s.user_id)
    return vis.can_view(user, s, owner)


async def head_of(db, prior_id: str, project: str | None) -> str | None:
    """계보의 머리 — 같은 앞 세션 · 같은 새 판에서 적용이 끝난(입력 덱이 선) 가장 늦은 final 파생(결정 6). 견주려고 지은 옮긴 안은 사람이
    고르기 전에는 머리가 아니다."""
    q = select(Session).where(Session.derived_from["session_id"].astext == prior_id,
                              Session.derived_from["state"].astext == "final", ~auto_svc.unchosen())
    q = q.where(Session.derived_from["step_forge_project"].astext == project) if project else \
        q.where(Session.derived_from["step_forge_project"].astext.is_(None))
    for s in (await db.execute(q.order_by(Session.created_at.desc(), Session.id.desc()))).scalars():
        if await apply_job(db, s) is None:          # 이월 파생만(일괄 후보를 올린 자식은 머리가 아니다)
            continue
        job = await derive_job(db, s)                # 인클루드 덱은 펼침까지 끝나야
        if job is not None and job.status == "succeeded":
            return s.id
    return None


def _child_row(s: Session, job: Job | None, head: str | None) -> dict:
    d = s.derived_from or {}
    return {"session_id": s.id, "name": s.name, "plan_key": d.get("plan_key"), "state": d.get("state"),
            "step_forge_project": d.get("step_forge_project"), "at": d.get("at"), **kind_of(d),
            **({k: d.get(k) for k in ("app", "item", "revision")} if d.get("kind") == "app" else {}),
            "job_state": (job_view(job) or {}).get("state"), "head": s.id == head}


async def lineage(db, user: User, session_id: str, *, view: str = "summary", cursor: str | None = None) -> dict:
    s = await db.get(Session, session_id)
    if not await _viewable(db, user, s):
        raise DeriveError(404, "not_found", "세션을 찾을 수 없습니다.")
    _decode_cursor(cursor)                           # 어느 보기든 틀린 · 너무 큰 커서는 400(검토 D7)
    await after_job_session(db, s)
    from app.modules.sessions import setdeck
    await setdeck.finish(db, s)
    d = s.derived_from if isinstance(s.derived_from, dict) else None
    out: dict = {"session_id": s.id, "derived_from": public_origin(d), "view": view}
    # 앞으로 거슬러 — 지운 세션 · 못 보는 세션에서 멈춘다(그 칸은 앞 세션 행의 derived_from 이 말한다)
    anc, cur, seen = [], d, {s.id}
    while cur and len(anc) < ANCESTORS_MAX and cur.get("session_id") not in seen:
        p = await db.get(Session, str(cur.get("session_id")))
        seen.add(str(cur.get("session_id")))
        if p is None or not await _viewable(db, user, p):
            anc.append({"session_id": cur.get("session_id"), "plan_key": None, "state": None})
            break
        pd = p.derived_from if isinstance(p.derived_from, dict) else {}
        anc.append({"session_id": p.id, "plan_key": pd.get("plan_key"), "state": pd.get("state")})
        cur = pd or None
    out["ancestors"] = anc
    kids_q = select(Session).where(Session.derived_from["session_id"].astext == s.id)
    linked_expr = func.coalesce(Session.linked_cad["project_id"].astext, "") != ""
    kids_q = kids_q.where(or_(vis.visible_filter(user), linked_expr) if auto_svc.is_service(user) else vis.visible_filter(user))
    out["children_total"] = (await db.execute(select(func.count()).select_from(kids_q.subquery()))).scalar_one()
    if d is not None:
        # 부품 앱이 돌려준 세션 · 상세를 켠 세션은 이월의 머리를 따지지 않는다
        head = None if d.get("kind") in ("app", "setdeck") else await head_of(db, d.get("session_id"), d.get("step_forge_project"))
        # 부른 사람이 볼 수 없는 머리는 null(사용자 결정 12-20 Q-F — 범위 밖 형제 세션 id 를 알려 주던 것)
        out["head_session_id"] = head if head is not None and await _viewable(db, user, await db.get(Session, head)) else None
        out["job"] = job_view(await derive_job(db, s))
    else:
        out["head_session_id"] = None
        out["job"] = None
    if view == "children":
        start = _decode_cursor(cursor)
        kids = (await db.execute(kids_q.order_by(Session.created_at.desc(), Session.id.desc()).offset(start).limit(PAGE))).scalars().all()
        heads: dict = {}
        rows = []
        for k in kids:
            kd = k.derived_from or {}
            key = kd.get("step_forge_project")
            if key not in heads:
                heads[key] = await head_of(db, s.id, key)
            rows.append(_child_row(k, await derive_job(db, k), heads[key]))
        end = start + len(rows)
        out["children"] = {"items": rows, "total": out["children_total"],
                           "next_cursor": _encode_cursor(end) if end < out["children_total"] else None}
        return out
    job = await apply_job(db, s) if d is not None else None
    if job is None:                                  # 파생이 아니거나 적용 잡 없는 파생(일괄 후보를 올린 자식 세션)
        out["summary"] = None
        return out
    report = await _session_json(db, s, (job.args or {}).get("report") if job else None)
    if view == "refusals":
        out["refusals"] = refusal_page(report, cursor)
        return out
    plan = await _session_json(db, s, f"{KIND}/{d.get('plan_key')}/{PLAN_NAME}")
    _fit_summary(out, lambda budget: summarize(report, plan, plan_key=str(d.get("plan_key")), budget=budget))
    return out


def _fit_summary(out: dict, build) -> None:
    """응답 전체(MCP text 블록 — 요약은 한 단 안이라 줄마다 들여쓰기가 더 붙는다)로 1,500 자를 잰다(계약 §11). 넘치면 예산을 줄여 다시 접고,
    그래도 넘치면 앞 세션 줄을 id 만으로 · 가까운 것만 남기며 truncated 를 단다(검토 D3 — 앞 세션 다섯이면 1,790 자였고, 요약 몫이 들여쓰기를
    안 세어 truncated false 로 1,584 자가 나갔다)."""
    def fit() -> bool:
        out["summary"] = None
        room = SUMMARY_MAX - text_len(out) + len("null")
        for _ in range(8):
            out["summary"] = build(max(room, 0))
            over = text_len(out) - SUMMARY_MAX
            if over <= 0:
                return True
            room -= over + COPY_ROOM
        return False

    folded = lambda: bool((out["summary"] or {}).get("refusals"))
    full = build(SUMMARY_MAX * 100)                  # 자리가 넉넉할 때의 꼴 — 접기를 비웠는지 견주려고
    if fit() and (folded() or not full.get("refusals")):
        return
    # 거절 낱말을 다 덜어야 들어가거나 그래도 넘으면 — 앞 세션 줄을 id 만으로 줄이고 다시 접는다(줄은 그 세션의 계보로 이어 읽는다)
    if out.get("ancestors") and isinstance(out["ancestors"][0], dict):
        out["ancestors"] = [a.get("session_id") for a in out["ancestors"]]
    ok = fit()
    while not ok and len(out.get("ancestors") or []) > 1:
        out["ancestors"].pop()
        ok = fit()
    out["summary"]["truncated"] = True
