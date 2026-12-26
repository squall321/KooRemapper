# 「지금 볼 것」 — 내 세션에서 손을 대야 하는 것을 모아 급한 차례로 낸다(대시보드와 MCP get_guide 가 같은 목록을 읽는다)
"""모으는 것은 다섯이다 — 마지막 시도가 실패로 남은 작업 · 오류가 있는 덱 · 부착 검토가 남아 자동 해석이 멈춘 이월 덱 · 부품 앱이 돌려준 뒤
손대지 않은 덱 · 위험 소견이 있는 새 리포트.

도는 작업은 따로 싣는다(할 일이 아니라 기다릴 일이다). 내 세션만 본다 — 공유받은 세션의 일은 주인의 것이다. 최근에 고친 세션 `SESSIONS` 개까지만 덱을
본다 — 그보다 많으면 `capped` 가 참이다."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ImpactReport, Job, Session, User
from app.modules.reports import services as reports
from app.modules.sessions import attachment
from app.modules.sessions import services as sessions

SESSIONS = 40
JOB_DAYS, RETURN_DAYS, REPORT_DAYS = 7, 7, 14
REPORTS = 3                # 낙하 리포트는 거의 늘 위험 소견을 낸다 — 세션마다 가장 새것 하나, 세션 몇 개까지만 말한다
CASES = 300                # 케이스가 이보다 많은 리포트는 여기서 결론을 세지 않는다(대시보드를 열 때마다 모두 읽게 된다)
LEVELS = ("error", "warn", "info")


def _why(text: str | None) -> str:
    """실패 요약에서 사람이 볼 한 줄 — [ERROR] 줄이 있으면 그것, 없으면 마지막 줄."""
    lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
    best = next((x for x in lines if "ERROR" in x.upper()), lines[-1] if lines else "")
    return best.replace("[ERROR]", "").strip()[:240]


def _item(level: str, kind: str, title: str, detail: str, href: str, s, at: datetime, ref: str | None = None) -> dict:
    return {"level": level, "kind": kind, "title": title, "detail": detail, "href": href, "session_id": s.id, "session_name": s.name, "at": at, "ref": ref}


async def _review(db: AsyncSession, user: User, s, more: str = "") -> dict | None:
    """부착 검토 한 줄 — 정할 것이 없거나 아직 고를 덱이 없으면 None."""
    d = await attachment.review(db, user, s)
    if d["status"] != "pending" or not any(c["deck"] for c in d["candidates"]) or any(c["chosen"] for c in d["candidates"]):
        return None
    return _item("warn", "attachment_review", "쓸 덱을 정해야 자동 해석에 나갑니다", f"{d['why']}.{more}" if more else d["why"], f"/sessions/{s.id}?tab=revision#attachment", s, s.created_at, s.id)


async def attention(db: AsyncSession, user: User, limit: int = 12) -> dict:
    now = datetime.now(timezone.utc)
    total = (await db.execute(select(func.count()).select_from(Session).where(Session.user_id == user.id))).scalar_one()
    rows = (await db.execute(select(Session).where(Session.user_id == user.id).order_by(Session.updated_at.desc(), Session.id.desc()).limit(SESSIONS))).scalars().all()
    by_id = {s.id: s for s in rows}
    items: list[dict] = []

    # 세션과 오퍼레이션마다 마지막 시도 — 뒤에 성공했으면 끝난 일이다
    last = (await db.execute(select(Job, Session).join(Session, Session.id == Job.session_id).where(Job.user_id == user.id, Job.created_at >= now - timedelta(days=JOB_DAYS))
                             .distinct(Job.session_id, Job.operation).order_by(Job.session_id, Job.operation, Job.created_at.desc(), Job.id.desc()))).all()
    for j, s in last:
        if j.status == "failed":
            items.append(_item("error", "job_failed", f"{j.operation} 작업이 실패한 채로 남아 있습니다", _why(j.error_summary), f"/jobs/{j.id}", s, j.finished_at or j.created_at, j.id))

    for sid, b in (await sessions.deck_briefs(db, list(by_id))).items():
        if b["errors"]:
            more = f" 외 {b['errors'] - 1}건" if b["errors"] > 1 else ""
            items.append(_item("error", "deck_error", f"덱에 오류가 {b['errors']}건 있습니다 — {b['filename']}", f"{b['top']}{more}", f"/sessions/{sid}", by_id[sid], by_id[sid].updated_at, str(b["file_id"])))

    # 이월 덱의 부착 검토 — 이어 지은 세션이 있으면 거기로 넘어갔고, 견주려고 지은 옮긴 안은 원래 덱에서 함께 묻는다
    grown = [s for s in rows if isinstance(s.derived_from, dict) and s.derived_from.get("session_id")]
    passed = {s.derived_from["session_id"] for s in grown if not s.derived_from.get("moves")}
    waiting: dict[str, list] = {}                                # 정할 자리 → 그것을 기다리는 세션들
    for s in grown:
        if s.id not in passed and not s.derived_from.get("moves") and (got := await attachment.look(db, s)).pending:
            waiting.setdefault(got.inherited[0]["session_id"] if got.only_inherited else s.id, []).append(s)
    for place, kids in waiting.items():
        # 앞 덱의 결정 하나를 여럿이 기다리면 그 덱에서 한 번만 묻는다 — 거기서 정할 수 없으면 저마다 묻는다
        up = await db.get(Session, place) if len(kids) > 1 else None
        one = await _review(db, user, up, f" 이 덱에서 이어 지은 세션 {len(kids)}개가 기다립니다.") if up is not None and up.user_id == user.id else None
        items += [one] if one else [i for s in kids if (i := await _review(db, user, s))]

    # 돌아온 덱 — 그 덱에서 다시 갈라져 나간 세션이 있거나 작업을 돌렸으면 이미 본 것이다
    came = [s for s in rows if isinstance(s.derived_from, dict) and s.derived_from.get("kind") == "app" and s.created_at >= now - timedelta(days=RETURN_DAYS)]
    if came:
        ids = [s.id for s in came]
        origin = Session.derived_from["session_id"].astext
        used = set((await db.execute(select(Job.session_id).where(Job.session_id.in_(ids)))).scalars()) | set((await db.execute(select(origin).where(origin.in_(ids)))).scalars())
        for s in came:
            if s.id not in used:
                d = s.derived_from
                what = " · ".join(x for x in (d.get("app"), d.get("item"), d.get("revision")) if x)
                items.append(_item("info", "deck_returned", f"부품 앱에서 덱이 돌아왔습니다 — {what}", "원본과 무엇이 달라졌는지 먼저 견주어 보십시오.", f"/sessions/{s.id}?tab=compare", s, s.created_at))

    risky = (await db.execute(select(ImpactReport, Session).join(Session, Session.id == ImpactReport.session_id)
                              .where(ImpactReport.user_id == user.id, ImpactReport.max_severity == "CRITICAL", ImpactReport.created_at >= now - timedelta(days=REPORT_DAYS))
                              .order_by(ImpactReport.created_at.desc(), ImpactReport.id.desc()).limit(50))).all()
    by_session: dict[str, list] = {}
    for r, s in risky:
        by_session.setdefault(s.id, []).append((r, s))
    for group in list(by_session.values())[:REPORTS]:
        r, s = group[0]
        head = await reports.report_headline(db, r, user_id=user.id, viewer=user) if r.n_cases <= CASES else None
        detail = head["headline"] if head and head["measured"] else "리포트의 개요에서 어느 파트가 나쁜지 보십시오."
        more = f" 이 세션에 위험 소견이 있는 리포트가 {len(group) - 1}개 더 있습니다." if len(group) > 1 else ""
        items.append(_item("warn", "report_critical", f"리포트에 위험 소견이 있습니다 — {r.label or r.project_name or r.id}", detail + more, f"/reports/{r.id}", s, r.created_at, r.id))

    live = (await db.execute(select(Job, Session).join(Session, Session.id == Job.session_id).where(Job.user_id == user.id, Job.status.in_(("queued", "running")))
                             .order_by(Job.created_at.desc()).limit(8))).all()
    running = [{"id": j.id, "operation": j.operation, "status": j.status, "progress": j.progress, "session_id": s.id, "session_name": s.name, "at": j.started_at or j.created_at} for j, s in live]
    items.sort(key=lambda x: (LEVELS.index(x["level"]), -x["at"].timestamp()))
    return {"items": items[:limit], "total": len(items), "running": running, "sessions": {"mine": total, "looked": len(rows)}, "capped": total > len(rows)}
