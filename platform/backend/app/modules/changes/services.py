# 바뀐 것 목록(포털 공통 계약 R1) — 있는 시각 칸에서 사건을 지어 (시각 · 이름 · id) 오름차순 커서로 낸다. 새 표는 없다
"""계획 docs/01-plan/features/finish-all-1203.plan.md 갈래 α(B1). 게이트웨이가 이 목록을 묻고 `io.modelcontextprotocol/events` 로 다시 낸다.

사건 일곱 — 이름은 `dynaforge.<대상>.<일>`. 시야는 그 대상의 읽기 라우트와 같은 술어다(사건으로만 보이는 것이 없게).

  session.created        sessions.created_at          세션이 보이면(shared/visibility.visible_filter — 내 것 · 같은 그룹 · 전사)
  file.uploaded          session_files.created_at     kind input 만 · 세션이 보이면
  job.finished           jobs.finished_at             잡 주인이거나 세션이 보이면(jobs/routes 의 읽기 관문)
  report.ingested        impact_reports.created_at    reports/services._readable_scope(주인 · 같은 소속 · 보이는 세션)
  campaign_run.ingested  campaign_runs.ingested_at    캠페인 주인 · 리포트를 가진 런만(ingest_status 가 받은 시각을 그렇게 읽는다)
  auto_run.finished      auto_runs.finished_at        만든 사람 · 게이트웨이 서비스 계정(auto/drop._run)
  recipe_run.finished    recipe_runs.finished_at      돌린 사람 · 시스템 관리자(recipes/routes 의 실행 읽기)

차례는 (at, event, id) 오름이다. 커서가 마지막 줄의 셋을 다 들고 다음 쪽은 그보다 큰 줄부터라, 같은 시각이 여럿이어도 겹치거나 빠지지
않는다. 이름 · id 는 "C" 정렬(바이트 순)로 견준다 — DB 로캘과 무관하다.

⚠ 시각은 행에 적힌 값이다(대개 그 쓰기 트랜잭션이 시작한 때). 오래 걸리는 쓰기(큰 리포트 반입은 파싱을 마친 뒤 커밋한다)가 커밋되기
전에 다른 호출이 그보다 늦은 사건까지 읽어 커서를 넘기면, 늦게 나타난 그 줄은 다음 쪽에 오지 않는다. 빠짐 없는 원장이 필요하면 사건
표를 따로 둬야 한다. 행이 지워지면(세션 · 리포트 · 캠페인) 그 사건도 목록에서 사라진다.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

from sqlalchemy import Text, cast, func, literal, or_, select, true, tuple_, union_all
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AutoRun, Campaign, CampaignRun, ImpactReport, Job, Recipe, RecipeRun, Session, SessionFile, User
from app.modules.auto.services import is_service
from app.modules.reports.services import _readable_scope
from app.shared import visibility

SESSION_CREATED = "dynaforge.session.created"
FILE_UPLOADED = "dynaforge.file.uploaded"
JOB_FINISHED = "dynaforge.job.finished"
REPORT_INGESTED = "dynaforge.report.ingested"
CAMPAIGN_RUN_INGESTED = "dynaforge.campaign_run.ingested"
AUTO_RUN_FINISHED = "dynaforge.auto_run.finished"
RECIPE_RUN_FINISHED = "dynaforge.recipe_run.finished"
EVENTS = (SESSION_CREATED, FILE_UPLOADED, JOB_FINISHED, REPORT_INGESTED, CAMPAIGN_RUN_INGESTED, AUTO_RUN_FINISHED,
          RECIPE_RUN_FINISHED)
LIMIT_DEFAULT = 100
LIMIT_MAX = 500
_BYTES = "C"   # 이름 · id 를 견주는 정렬 — 커서 비교와 ORDER BY 가 같은 것을 써야 겹치거나 빠지지 않는다


class BadCursor(ValueError):
    """커서를 읽을 수 없다 — 라우트가 400 으로 돌린다."""


def encode_cursor(at: datetime, event: str, id_: str) -> str:
    raw = json.dumps({"t": at.astimezone(timezone.utc).isoformat(), "e": event, "i": id_}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str, str]:
    """next_cursor → (시각, 이름, id). 무엇이 틀렸든 남이 준 글이라 BadCursor 하나로 돌린다."""
    try:
        d = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode())
        t, e, i = datetime.fromisoformat(d["t"]), d["e"], d["i"]
    except Exception as exc:  # noqa: BLE001
        raise BadCursor(f"커서를 읽을 수 없습니다 — 앞 호출의 next_cursor 를 그대로 줍니다({type(exc).__name__}).") from None
    if t.tzinfo is None or e not in EVENTS or not isinstance(i, str) or not i:
        raise BadCursor("커서를 읽을 수 없습니다 — 앞 호출의 next_cursor 를 그대로 줍니다(칸이 틀렸다).")
    return t, e, i


def _cols(at, event: str, id_, session_id, **extra) -> tuple:
    """사건 한 줄의 칸 — at · event · id · session_id · extra(싸게 얻는 요약, 위 칸과 이름이 겹치지 않는다)."""
    pairs = [x for k, v in extra.items() for x in (cast(literal(k), Text), v)]
    return (at.label("at"), cast(literal(event), Text).label("event"), cast(id_, Text).label("id"),
            cast(session_id, Text).label("session_id"), func.jsonb_build_object(*pairs, type_=JSONB).label("extra"))


def _sources(viewer: User, affiliation: str) -> dict:
    """사건 이름 → 그 사건 줄을 내는 SELECT(시야를 건 것)."""
    seen = select(Session.id).where(visibility.visible_filter(viewer))
    return {
        SESSION_CREATED: select(*_cols(Session.created_at, SESSION_CREATED, Session.id, Session.id, name=Session.name))
        .where(visibility.visible_filter(viewer)),
        FILE_UPLOADED: select(*_cols(SessionFile.created_at, FILE_UPLOADED, SessionFile.id, SessionFile.session_id,
                                     filename=SessionFile.filename, size_bytes=SessionFile.size_bytes))
        .where(SessionFile.kind == "input", SessionFile.session_id.in_(seen)),
        JOB_FINISHED: select(*_cols(Job.finished_at, JOB_FINISHED, Job.id, Job.session_id, operation=Job.operation,
                                    status=Job.status))
        .where(Job.finished_at.is_not(None), or_(Job.user_id == viewer.id, Job.session_id.in_(seen))),
        REPORT_INGESTED: select(*_cols(ImpactReport.created_at, REPORT_INGESTED, ImpactReport.id, ImpactReport.session_id,
                                       kind=ImpactReport.kind, label=ImpactReport.label))
        .where(_readable_scope(viewer.id, affiliation, viewer)),
        # 리포트를 잃은 런(지워져 report_id 가 빈 런)은 받은 시각도 없는 것으로 본다 — ingest_status 와 같다
        CAMPAIGN_RUN_INGESTED: select(*_cols(CampaignRun.ingested_at, CAMPAIGN_RUN_INGESTED, CampaignRun.id,
                                             ImpactReport.session_id, campaign_id=CampaignRun.campaign_id,
                                             run_key=CampaignRun.run_key, report_id=CampaignRun.report_id))
        .select_from(CampaignRun).join(Campaign, Campaign.id == CampaignRun.campaign_id)
        .join(ImpactReport, ImpactReport.id == CampaignRun.report_id)
        .where(Campaign.created_by == viewer.id, CampaignRun.ingested_at.is_not(None)),
        AUTO_RUN_FINISHED: select(*_cols(AutoRun.finished_at, AUTO_RUN_FINISHED, AutoRun.run_ref, AutoRun.run_session_id,
                                         state=AutoRun.stage, profile=AutoRun.profile, report_id=AutoRun.report_id))
        .where(AutoRun.finished_at.is_not(None), true() if is_service(viewer) else AutoRun.created_by == viewer.id),
        RECIPE_RUN_FINISHED: select(*_cols(RecipeRun.finished_at, RECIPE_RUN_FINISHED, RecipeRun.id, RecipeRun.session_id,
                                           status=RecipeRun.status, recipe=Recipe.name, version=RecipeRun.version))
        .select_from(RecipeRun).join(Recipe, Recipe.id == RecipeRun.recipe_id)
        .where(RecipeRun.finished_at.is_not(None), true() if viewer.is_system_admin else RecipeRun.user_id == viewer.id),
    }


async def changes(db: AsyncSession, viewer: User, *, affiliation: str, cursor: str | None, since: datetime | None,
                  kinds: list[str] | None, limit: int) -> dict:
    """사건 한 쪽 — `events`(시각 오름) · `next_cursor`(다음 호출에 그대로 · 사건이 없으면 받은 커서) · `truncated`(더 있다)."""
    after = decode_cursor(cursor) if cursor else None
    src = _sources(viewer, affiliation)
    ev = union_all(*(src[k] for k in (kinds or EVENTS))).subquery("ev")
    event, id_ = ev.c.event.collate(_BYTES), ev.c.id.collate(_BYTES)
    q = select(ev.c.at, ev.c.event, ev.c.id, ev.c.session_id, ev.c.extra)
    if since is not None:
        q = q.where(ev.c.at >= (since if since.tzinfo else since.replace(tzinfo=timezone.utc)))
    if after is not None:
        q = q.where(tuple_(ev.c.at, event, id_) > tuple_(*after))
    rows = (await db.execute(q.order_by(ev.c.at, event, id_).limit(limit + 1))).all()
    page, more = rows[:limit], len(rows) > limit
    events = [{"event": r.event, "at": r.at, "id": r.id, "session_id": r.session_id, **(r.extra or {})} for r in page]
    last = page[-1] if page else None
    return {"events": events, "next_cursor": encode_cursor(last.at, last.event, last.id) if last else (cursor or None),
            "truncated": more}
