# 자동 파이프라인 원천 — 바뀐 세션(덱)을 쪽 커서로 끝까지 내고, 세션의 허브 과제 · 개발 단계 · 입력 지문을 싣는다(KR-AP1)
"""포털 자동 파이프라인 계약 v1.1 §1(포털 리포 docs/auto-pipeline/contract.md) · 계획 docs/01-plan/features/auto-pipeline-1127.plan.md.

- 「바뀐 때」 는 세션 수정 시각과 마지막 입력 파일 시각 가운데 늦은 것이다 — 세션 `updated_at` 은 세션 행이 바뀔 때만 움직여 파일이
  와도 그대로다.
- `subject.refs` 는 세션 id 하나로 고정한다(사용자 결정 11-27 — 포털이 같은 refs 로 막힘 줄을 걷는다). StepForge 과제 id 는 refs 밖
  `links.step_forge`.
- `project` · `revision` 은 세션 칸(`task_key` · `dev_rev`)이다. 비면 null — 짐작하지 않는다(계약 §0.1 · §4-5).
- 입력 지문은 세션 입력 파일의 sha256 이다. 빈 옛 행은 처음 볼 때 한 번 재서 남긴다(포털 입력 지문은 sha 를 쓴다).
- 시야 — 설정 `KOORM_AUTO_SERVICE_EMAILS` 의 사용자(게이트웨이 서비스 계정)는 모든 세션을, 그 밖은 볼 수 있는 세션만(사용자 결정
  「auto_* 만 모두 읽기」).
- 자동 실행이 덱을 복사해 둔 실행 세션은 원천이 아니다 — 목록에도 확인에도 들지 않는다(`run_copy`). 과제 · 개발 단계가 원천과 같아 접는 쪽이
  사본을 새 입력으로 읽었다.
- 부착 검토(sessions/attachment.py)에서 견주려고 지은 옮긴 안은 사람이 고르기 전에는 목록에 없다(`unchosen`). 검토가 남은 이월 덱은 목록에 있고
  확인이 `human_input` 으로 멈춘다.
- 낸 사람의 읽기 — 자동 실행을 낸 사람(created_by)은 그 실행 세션의 리포트 · 잡 · 파일을 읽는다(`submitted_run_sessions` — 사용자 결정
  12-03 「낸 사람에게 그 리포트 읽기」). 실행 세션은 비공개 그대로다.
- `ready.main_deck`(선택 칸 · 사용자 결정 12-23) — 다른 입력 덱이 부르지 않는 덱이 딱 하나일 때만 그 파일 이름. 둘 이상이거나 못 정하면 칸이 없다.
  `deck_ready` 의 뜻(덱 꼴 파일이 정확히 하나)은 그대로다.
- 계약 v1.2 — 준비 키 `final`(이월 파생 세션이 초안이면 거짓 — review 가 남았거나 새 파트가 빠졌다 · 그 밖은 늘 참 — 칸을 비우지
  않는다)과 선택 칸 `lineage` {derived_from, state, plan_key, kind}(파생 세션만 — 정보 칸 · kind 는 carryover · variant · app. app 은 부품 앱이 돌려준 덱이라 state · plan_key 가 null 이다). 파생 세션의 묶음 · 옛 덱은 종류 carryover 라 입력 지문에 들지 않는다(DF-RL1).
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import and_, func, select, tuple_

from app.config import settings
from app.models import AutoRun, Session, SessionFile, User
from app.modules.sessions.schemas import kind_of
from app.shared import storage, visibility

DECK_SUFFIXES = (".k", ".key", ".dyn")   # 낼 수 있는 덱 — 인클루드 꼴(.inc · .dynain)은 뺀다
CHANGES_MAX = 500


class AutoError(Exception):
    """계약 §0.3 의 실패 — `error` 낱말과 사람 글."""

    def __init__(self, error: str, detail: str, **extra):
        super().__init__(detail)
        self.error, self.detail, self.extra = error, detail, extra


def is_service(user: User) -> bool:
    return (user.email or "").strip().lower() in settings.auto_service_email_set


def submitted_run_sessions(user: User):
    """부른 사람이 낸 자동 실행의 실행 세션 id(SQL 서브쿼리) — 서비스 계정이면 None.

    실행 세션은 제출 계정 소유 · 비공개다. 그 실행을 낸 사람(created_by)은 그 실행이 낸 것(리포트 · 잡 · 파일)을 읽는다(사용자 결정 12-03
    「낸 사람에게 그 리포트 읽기」) — 리포트 읽기(reports/services._readable_scope · get_readable_report) · 잡 읽기(jobs/routes 의 읽기
    관문) · 파일 읽기(sessions/services.get_viewable_file)와 바뀐 것 목록의 같은 사건이 이 하나를 쓴다. 세션 자체(세션 보기 · 목록 ·
    세션의 리포트 목록 · 가져오기)는 이 길을 쓰지 않는다 — 다른 사람에게도 낸 사람에게도 비공개 그대로다. 게이트웨이 서비스 계정은 예전
    그대로다(auto_* 로 모든 실행을 읽고, 리포트 · 산출 읽기는 넓히지 않는다)."""
    if is_service(user):
        return None
    return select(AutoRun.run_session_id).where(AutoRun.created_by == user.id, AutoRun.run_session_id.is_not(None))


async def is_submitted_run_session(db, user: User, session_id: str | None) -> bool:
    """session_id 가 부른 사람이 낸 자동 실행의 실행 세션인가 — submitted_run_sessions 의 단건 판정."""
    if not session_id or is_service(user):
        return False
    return (await db.execute(select(AutoRun.run_ref).where(AutoRun.created_by == user.id,
                                                           AutoRun.run_session_id == session_id).limit(1))).first() is not None


def zulu(t: datetime | None) -> str | None:
    if t is None:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _encode_cursor(t: datetime, sid: str) -> str:
    raw = json.dumps({"t": t.astimezone(timezone.utc).isoformat(), "id": sid}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        d = json.loads(raw)
        t = datetime.fromisoformat(d["t"])
        if t.tzinfo is None:
            raise ValueError("시각에 시간대가 없습니다")
        return t, str(d["id"])
    except Exception as exc:  # noqa: BLE001 — 무엇이 틀렸든 남이 준 글이다
        raise AutoError("bad_cursor", f"커서를 읽을 수 없습니다 — 앞 호출의 next_since 를 그대로 주십시오({type(exc).__name__})") from None


def is_deck(filename: str) -> bool:
    return filename.lower().endswith(DECK_SUFFIXES)


def file_sha256(f: SessionFile) -> str | None:
    """입력 파일의 sha256 — 비어 있으면 파일을 한 번 재서 남긴다(부르는 쪽이 커밋한다). 파일이 없으면 None."""
    if f.sha256:
        return f.sha256
    path = storage.abs_path(f.rel_path)
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    f.sha256 = h.hexdigest()
    return f.sha256


def top_decks(files: list[SessionFile]) -> list[SessionFile]:
    """다른 입력 덱이 인클루드로(여러 겹이어도) 부르지 않는 덱들.

    덱을 열지 않는다 — 올릴 때 잰 `meta.includes` 만 본다. 그 정보가 없는 덱이 부르는 덱은 불린 줄 모르므로 여기에 남는다."""
    from app.modules.sessions.services import pulled_in   # 세션 서비스가 이 모듈을 부른다
    decks = [f for f in files if is_deck(f.filename)]
    called = {n for d in decks for n in pulled_in(files, d.filename) if n != d.filename}
    return [d for d in decks if d.filename not in called]


def main_deck(files: list[SessionFile]) -> str | None:
    """주 덱의 이름 — `top_decks` 가 **딱 하나**일 때만, 둘 이상이거나 못 정하면 None(사용자 결정 12-23)."""
    top = top_decks(files)
    return top[0].filename if len(top) == 1 else None


def subject(s: Session) -> dict:
    return {"project": s.task_key or None, "revision": s.dev_rev or None, "refs": {"dynaforge": s.id}}


def links(s: Session) -> dict:
    cad = s.linked_cad if isinstance(s.linked_cad, dict) else {}
    return {"step_forge": cad["project_id"]} if cad.get("project_id") else {}


async def session_inputs(db, s: Session) -> list[SessionFile]:
    return list((await db.execute(select(SessionFile).where(
        SessionFile.session_id == s.id, SessionFile.kind == "input").order_by(SessionFile.id))).scalars())


def input_item(f: SessionFile) -> dict:
    return {"kind": "deck" if is_deck(f.filename) else "file", "ref": str(f.id), "name": f.filename,
            "sha256": file_sha256(f), "at": zulu(f.created_at)}


def run_copy(session_id):
    """자동 실행이 덱을 복사해 둔 실행 세션인가(SQL 식) — 누가 냈든 · 어디까지 갔든 새 해석의 원천이 아니다."""
    return select(AutoRun.run_ref).where(AutoRun.run_session_id == session_id).exists()


def unchosen():
    """부착 검토에서 견주려고 지은 옮긴 안 가운데 사람이 고르지 않은 것(SQL 식) — 원천도 계보의 머리도 아니다."""
    d = Session.derived_from
    return func.coalesce(and_(d.has_key("moves"), ~d.has_key("review")), False)


async def changes(db, user: User, *, since: str | None, limit: int) -> dict:
    limit = max(1, min(int(limit or 200), CHANGES_MAX))
    last_file = (select(SessionFile.session_id, func.max(SessionFile.created_at).label("last_file"))
                 .where(SessionFile.kind == "input").group_by(SessionFile.session_id).subquery())
    changed = func.greatest(Session.updated_at, func.coalesce(last_file.c.last_file, Session.updated_at))
    q = (select(Session, changed.label("changed_at")).outerjoin(last_file, last_file.c.session_id == Session.id)
         .where(~run_copy(Session.id), ~unchosen()))
    if not is_service(user):
        q = q.where(visibility.visible_filter(user))
    if since:
        t, sid = _decode_cursor(since)
        q = q.where(tuple_(changed, Session.id) > tuple_(t, sid))
    rows = (await db.execute(q.order_by(changed, Session.id).limit(limit + 1))).all()
    page, more = rows[:limit], len(rows) > limit
    items = []
    for s, changed_at in page:
        files = await session_inputs(db, s)
        d = s.derived_from if isinstance(s.derived_from, dict) else None
        item = {"subject": subject(s), "inputs": [input_item(f) for f in files],
                "ready": {"deck_ready": sum(1 for f in files if is_deck(f.filename)) == 1,
                          "final": not (d is not None and d.get("state") == "draft")},
                "updated_at": zulu(changed_at), "title": s.name}
        if deck := main_deck(files):
            item["ready"]["main_deck"] = deck
        if links(s):
            item["links"] = links(s)
        if d is not None:
            item["lineage"] = {"derived_from": d.get("session_id"), "state": d.get("state"), "plan_key": d.get("plan_key"),
                               **kind_of(d)}
        items.append(item)
    await db.commit()                 # 처음 잰 sha256 을 남긴다 — 없으면 아무것도 안 바뀐다
    last = page[-1] if page else None
    return {"items": items, "next_since": _encode_cursor(last[1], last[0].id) if last else since,
            "complete": not more}
