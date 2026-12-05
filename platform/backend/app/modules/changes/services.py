# 바뀐 것 목록(포털 공통 계약 R1) — 있는 시각 칸에서 사건을 지어 (시각 · 이름 · id) 오름차순 커서로 낸다. 새 표는 없다
"""계획 docs/01-plan/features/finish-all-1203.plan.md 갈래 α(B1). 게이트웨이가 이 목록을 묻고 `io.modelcontextprotocol/events` 로 다시 낸다.

사건 일곱 — 이름은 `dynaforge.<대상>.<일>`. 시야는 그 대상의 읽기 라우트와 같은 술어다(사건으로만 보이는 것이 없게).

  session.created        sessions.created_at          세션이 보이면(shared/visibility.visible_filter — 내 것 · 같은 그룹 · 전사)
  file.uploaded          session_files.created_at     kind input 만 · 세션이 보이면
  job.finished           jobs.finished_at             잡 주인이거나 세션이 보이거나 낸 자동 실행의 실행 세션이면(jobs/routes 의 읽기 관문)
  report.ingested        impact_reports.created_at    reports/services._readable_scope(주인 · 같은 소속 · 보이는 세션 · 낸 자동 실행)
  campaign_run.ingested  campaign_runs.ingested_at    캠페인 주인 · 리포트를 가진 런만(ingest_status 가 받은 시각을 그렇게 읽는다)
  auto_run.finished      auto_runs.finished_at        만든 사람(auto/drop._run)
  recipe_run.finished    recipe_runs.finished_at      돌린 사람 · 시스템 관리자(recipes/routes 의 실행 읽기)

게이트웨이 서비스 계정(auto 와 같은 KOORM_AUTO_SERVICE_EMAILS — auto/services.is_service)은 위 술어 대신 **모든** 사건을 보되 머리 칸
(event · at · id · session_id)만 받는다 — 이름 · 파일명 · 종류 · 라벨 같은 요약 칸은 싣지 않고, 내용은 사용자 신원으로 다시 읽는다(사용자
결정 「서비스 계정은 전부, 머리만」).

차례는 (at, event, id) 오름이다. 커서가 마지막 줄의 셋을 다 들고 다음 쪽은 그보다 큰 줄부터라, 같은 시각이 여럿이어도 겹치거나 빠지지
않는다. 이름 · id 는 "C" 정렬(바이트 순)로 견준다 — DB 로캘과 무관하다. 행이 지워지면(세션 · 리포트 · 캠페인) 그 사건도 목록에서
사라진다. 다시 받은 캠페인 런은 같은 (event, id) 가 새 시각으로 다시 오므로 받는 쪽은 (event, id, at) 으로 겹침을 거른다.

울타리(사용자 결정 「열린 트랜잭션으로 막기」) — 늦게 커밋되는 사건이 빠지지 않게, 아직 열린 트랜잭션 가운데 가장 먼저 시작한 때(그리고
읽은 때 − 1초) 이후의 사건은 내지 않는다. 그 트랜잭션이 끝나면 다음 호출에 온다 — 커서는 울타리를 넘지 않으므로 빠지는 것이 없고, 긴
트랜잭션이 열린 동안 목록은 기다린다(응답 `held_back_since` · `held_back`).
  · 불변식 — 사건 시각은 그 행을 쓰는 트랜잭션 **안에서** 잰 DB 시각이다. created_at(세션 · 파일 · 리포트)은 서버 기본값 now()(트랜잭션
    시작), 캠페인 런의 ingested_at 은 bind_run 의 now(), 잡 · 자동 실행 · 레시피 실행의 finished_at 은 clock_timestamp()(쓰는 문장의 때).
    그래서 아직 커밋되지 않은 사건의 시각은 늘 그 트랜잭션의 시작 시각 이상이다. 트랜잭션 밖에서 잰 시각(파이썬 시계 · 스캔 첫 시각)을
    적으면 울타리를 빠져나간다 — tests/test_changes_fence.py 가 앱 코드를 훑는다.
  · 울타리는 이 DB 의 다른 클라이언트 세션 전부(idle in transaction · aborted 포함 — xid 가 아직 없는 읽기만 한 트랜잭션도 끝에 적는 행은
    그 시작 시각을 단다)에서 xact_start 의 최솟값을 사건 질의 **앞의** 따로 된 문장으로 읽는다(pg_stat_activity 는 트랜잭션마다 처음 읽을
    때 굳으므로 pg_stat_clear_snapshot 뒤에). 읽은 때 − 1초로도 자른다 — 읽은 뒤 시작한 트랜잭션은 목록에 없고, 막 시작해 시작 시각을
    아직 내걸지 않은 트랜잭션의 틈(마이크로초)도 덮는다.
  · pg_stat_activity 는 다른 DB 롤의 세션의 상태 · 시작 시각을 가린다. 이 배포는 API 와 워커가 한 프로세스 · 한 접속 주소(롤 하나 ·
    _common.sh 가 POSTGRES_USER 와 같은지 본다 — 초기화 슈퍼유저)라 가려지는 세션이 없다. 그래도 가려진(또는 track_activities 가 꺼진)
    세션이 있으면 시작을 알 수 없으므로 읽은 때 − 설정 changes_max_txn_age_s(KOORM_CHANGES_MAX_TXN_AGE_S) 이후를 미룬다(`held_back` 에 까닭).
    보이는 세션의 xact_start 가 비었으면(접속 중 · 커밋 직후) 트랜잭션 밖이라 세지 않는다(`_ACTIVITY`).
  · 밤 백업의 pg_dump(application_name `koorm-backup` — infra/scripts/backup-db.sh 가 PGAPPNAME 으로 단다)는 울타리에서 뺀다. 덤프 내내
    스냅숏 트랜잭션을 열지만 읽기만 해 늦게 커밋되는 사건을 낼 수 없다 — 세면 매일 04:10 부터 덤프가 끝날 때까지 목록이 멈췄다. 같은 이름으로
    붙어 쓰는 클라이언트를 두지 않는다(그 트랜잭션의 사건은 울타리 밖으로 빠질 수 있다).
  · 트랜잭션을 연 채 잊은 앱 접속(새는 접속)이 울타리를 묶는 시간은 앱 접속의 idle_in_transaction_session_timeout(설정
    db_idle_in_txn_timeout_s · 기본 30분 — app/database.py)이 끊는다 — 그 뒤 DB 가 그 접속을 닫아 트랜잭션이 끝난다.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import Text, and_, cast, func, literal, or_, select, text, true, union_all
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AutoRun, Campaign, CampaignRun, ImpactReport, Job, Recipe, RecipeRun, Session, SessionFile, User
from app.modules.auto.services import is_service, submitted_run_sessions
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
_SETTLE = timedelta(seconds=1)   # 읽은 때보다 이만큼 앞에서 자른다 — 막 시작한 트랜잭션이 시작 시각을 내걸기 전의 틈
# 이 DB 의 다른 클라이언트 세션 가운데 트랜잭션 안인 것의 가장 이른 시작(xact_start 가 보이는 것)과 시작을 알 수 없는 것의 수.
# 「알 수 없다」 는 둘뿐이다 — 다른 롤이라 가려진 줄(backend_type 까지 비어 NULL 로 받는다)과 활동 수집이 꺼진 줄(state 'disabled').
# 보이는 클라이언트 줄의 xact_start 가 비었으면 트랜잭션 밖이다 — 접속하는 중(state NULL) · 커밋 직후 · 문장을 받고 트랜잭션을 열기 전
# (active)이라 커밋 안 된 옛 행을 쥘 수 없다(막 연 트랜잭션이 시작 시각을 내걸기 전의 틈은 읽은 때 − 1초가 덮는다). 예전엔 이 줄까지 세어
# 새 접속 · 커밋 직후마다 울타리가 changes_max_txn_age_s 만큼 물러났다(검토 2차 — 접속을 되풀이하는 동안 600번 읽어 34번).
# 밤 백업(infra/scripts/backup-db.sh · 04:10)의 pg_dump 는 이 이름(PGAPPNAME)으로 붙는다 — 덤프 내내 스냅숏 트랜잭션을 열지만 읽기만 하므로
# 늦게 커밋되는 사건을 낼 수 없어 울타리에서 뺀다. 두 곳의 이름이 같아야 한다(tests/test_changes_fence.py 가 본다).
BACKUP_APP = "koorm-backup"
_ACTIVITY = text(
    "SELECT statement_timestamp() AS read_at, min(xact_start) AS oldest, "
    "count(*) FILTER (WHERE backend_type IS NULL OR state = 'disabled') AS unknown "
    "FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid() "
    f"AND (backend_type = 'client backend' OR backend_type IS NULL) AND application_name IS DISTINCT FROM '{BACKUP_APP}'"
)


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
        raise BadCursor(f"커서를 읽을 수 없습니다 — 앞 호출의 next_cursor 를 그대로 주십시오({type(exc).__name__}).") from None
    if t.tzinfo is None or e not in EVENTS or not isinstance(i, str) or not i:
        raise BadCursor("커서를 읽을 수 없습니다 — 앞 호출의 next_cursor 를 그대로 주십시오(칸이 틀렸습니다).")
    return t, e, i


def _cols(at, event: str, id_, session_id, **extra) -> tuple:
    """사건 한 줄의 칸 — at · event · id · session_id · extra(싸게 얻는 요약, 위 칸과 이름이 겹치지 않는다)."""
    pairs = [x for k, v in extra.items() for x in (cast(literal(k), Text), v)]
    return (at.label("at"), cast(literal(event), Text).label("event"), cast(id_, Text).label("id"),
            cast(session_id, Text).label("session_id"), func.jsonb_build_object(*pairs, type_=JSONB).label("extra"))


def _sources(viewer: User, affiliation: str) -> dict:
    """사건 이름 → (그 사건 줄을 내는 SELECT(시야를 건 것), 시각 칸, id 칸). 시각 칸마다 색인이 있다(0032 · 리포트는 처음부터).
    게이트웨이 서비스 계정은 시야 술어 없이 모든 사건을 머리 칸만으로 본다(머리글)."""
    head_only = is_service(viewer)

    def see(cond):
        return true() if head_only else cond

    def cols(at, event: str, id_, session_id, **extra) -> tuple:
        return _cols(at, event, id_, session_id, **({} if head_only else extra))
    seen = select(Session.id).where(visibility.visible_filter(viewer))
    runs = submitted_run_sessions(viewer)   # 낸 자동 실행의 실행 세션(12-03 — 서비스 계정은 None · 위에서 모두 본다)
    job_seen = or_(Job.user_id == viewer.id, Job.session_id.in_(seen), *([Job.session_id.in_(runs)] if runs is not None else []))
    return {
        SESSION_CREATED: (select(*cols(Session.created_at, SESSION_CREATED, Session.id, Session.id, name=Session.name))
                          .where(see(visibility.visible_filter(viewer))), Session.created_at, Session.id),
        FILE_UPLOADED: (select(*cols(SessionFile.created_at, FILE_UPLOADED, SessionFile.id, SessionFile.session_id,
                                     filename=SessionFile.filename, size_bytes=SessionFile.size_bytes))
                        .where(SessionFile.kind == "input", see(SessionFile.session_id.in_(seen))),
                        SessionFile.created_at, SessionFile.id),
        JOB_FINISHED: (select(*cols(Job.finished_at, JOB_FINISHED, Job.id, Job.session_id, operation=Job.operation,
                                    status=Job.status))
                       .where(Job.finished_at.is_not(None), see(job_seen)),
                       Job.finished_at, Job.id),
        REPORT_INGESTED: (select(*cols(ImpactReport.created_at, REPORT_INGESTED, ImpactReport.id, ImpactReport.session_id,
                                       kind=ImpactReport.kind, label=ImpactReport.label))
                          .where(see(_readable_scope(viewer.id, affiliation, viewer))), ImpactReport.created_at, ImpactReport.id),
        # 리포트를 잃은 런(지워져 report_id 가 빈 런)은 받은 시각도 없는 것으로 본다 — ingest_status 와 같다
        CAMPAIGN_RUN_INGESTED: (select(*cols(CampaignRun.ingested_at, CAMPAIGN_RUN_INGESTED, CampaignRun.id,
                                             ImpactReport.session_id, campaign_id=CampaignRun.campaign_id,
                                             run_key=CampaignRun.run_key, report_id=CampaignRun.report_id))
                                .select_from(CampaignRun).join(Campaign, Campaign.id == CampaignRun.campaign_id)
                                .join(ImpactReport, ImpactReport.id == CampaignRun.report_id)
                                .where(see(Campaign.created_by == viewer.id), CampaignRun.ingested_at.is_not(None)),
                                CampaignRun.ingested_at, CampaignRun.id),
        AUTO_RUN_FINISHED: (select(*cols(AutoRun.finished_at, AUTO_RUN_FINISHED, AutoRun.run_ref, AutoRun.run_session_id,
                                         state=AutoRun.stage, profile=AutoRun.profile, report_id=AutoRun.report_id))
                            .where(AutoRun.finished_at.is_not(None), see(AutoRun.created_by == viewer.id)),
                            AutoRun.finished_at, AutoRun.run_ref),
        RECIPE_RUN_FINISHED: (select(*cols(RecipeRun.finished_at, RECIPE_RUN_FINISHED, RecipeRun.id, RecipeRun.session_id,
                                           status=RecipeRun.status, recipe=Recipe.name, version=RecipeRun.version))
                              .select_from(RecipeRun).join(Recipe, Recipe.id == RecipeRun.recipe_id)
                              .where(RecipeRun.finished_at.is_not(None),
                                     see(true() if viewer.is_system_admin else RecipeRun.user_id == viewer.id)),
                              RecipeRun.finished_at, RecipeRun.id),
    }


def _after(event: str, at, id_, cur: tuple[datetime, str, str]):
    """이 갈래에서 커서 뒤의 줄 — (at, event, id) > (t, e, i) 는 at > t OR (at = t AND (event, id) > (e, i)) 다. 갈래 안에서 event 는
    상수라 (event, id) > (e, i) 가 참 · 거짓 · id > i 가운데 하나로 풀리고, 식은 시각 칸의 범위 조건이 되어 시각 색인이 걸린다(줄 묶음
    비교 그대로는 색인을 못 쓴다). 견줌은 바이트 순(C)이다 — ORDER BY 와 같다."""
    t, e, i = cur
    if event.encode() > e.encode():
        return at >= t
    if event.encode() < e.encode():
        return at > t
    return and_(at >= t, or_(at > t, cast(id_, Text).collate(_BYTES) > i))


async def _horizon(db: AsyncSession) -> tuple[datetime, str]:
    """울타리 — (이 시각 이후(같은 시각 포함)의 사건은 아직 내지 않는다, 그 까닭 글). 사건 질의 앞의 따로 된 문장으로 읽는다."""
    await db.execute(text("SELECT pg_stat_clear_snapshot()"))      # 이 트랜잭션이 앞서 읽은 활동 스냅숏을 버린다
    read_at, oldest, unknown = (await db.execute(_ACTIVITY)).one()
    fence, why = read_at - _SETTLE, f"방금({_SETTLE.seconds}초 안) 적힌 사건은 다음 호출에 옵니다"
    if oldest is not None and oldest < fence:
        fence, why = oldest, (f"{oldest.astimezone(timezone.utc).isoformat()} 에 시작한 트랜잭션이 아직 열려 있어 그 뒤의 사건을 미뤘습니다 — "
                              "끝나면 다음 호출에 옵니다(빠지지 않습니다)")
    if unknown:
        floor = read_at - timedelta(seconds=settings.changes_max_txn_age_s)
        if floor < fence:
            fence, why = floor, (f"시작 시각을 볼 수 없는 DB 세션이 {unknown}개 있어(다른 DB 롤 · 활동 수집 꺼짐) 최근 "
                                 f"{settings.changes_max_txn_age_s}초의 사건을 미뤘습니다(KOORM_CHANGES_MAX_TXN_AGE_S)")
    return fence, why


async def changes(db: AsyncSession, viewer: User, *, affiliation: str, cursor: str | None, since: datetime | None,
                  kinds: list[str] | None, limit: int) -> dict:
    """사건 한 쪽 — `events`(시각 오름) · `next_cursor`(다음 호출에 그대로 · 사건이 없으면 받은 커서) · `truncated`(더 있다) ·
    `held_back_since` · `held_back`(울타리에 걸려 미룬 사건이 있으면 울타리 시각과 까닭, 없으면 null)."""
    after = decode_cursor(cursor) if cursor else None
    fence, why = await _horizon(db)
    since = since if since is None or since.tzinfo else since.replace(tzinfo=timezone.utc)
    src, branches = _sources(viewer, affiliation), []
    for k in kinds or EVENTS:
        q, at, rid = src[k]
        if since is not None:
            q = q.where(at >= since)
        if after is not None:
            q = q.where(_after(k, at, rid, after))
        branches.append(q)
    ev = union_all(*branches).subquery("ev")
    event, id_ = ev.c.event.collate(_BYTES), ev.c.id.collate(_BYTES)
    q = select(ev.c.at, ev.c.event, ev.c.id, ev.c.session_id, ev.c.extra)
    rows = (await db.execute(q.order_by(ev.c.at, event, id_).limit(limit + 1))).all()
    ready = [r for r in rows if r.at < fence]       # 시각 오름이라 앞부분이다 — 울타리 뒤의 줄은 미룬 것
    page, more = ready[:limit], len(ready) > limit
    held = not more and len(ready) < len(rows)
    events = [{"event": r.event, "at": r.at, "id": r.id, "session_id": r.session_id, **(r.extra or {})} for r in page]
    last = page[-1] if page else None
    return {"events": events, "next_cursor": encode_cursor(last.at, last.event, last.id) if last else (cursor or None),
            "truncated": more, "held_back_since": fence if held else None, "held_back": why if held else None}
