# 허브 코어 API 에서 기준정보를 **주기로 받는** 워커 쪽 — 설정이 비면 아무것도 하지 않는다
"""왜 잡이 아니라 주기 작업인가 — `Job` 은 세션에 매달린다(`session_id`·`user_id`). 기준정보
수신은 **세션의 일이 아니다.** 억지로 잡으로 만들면 "누구의 세션에서 돌린 동기화인가" 라는
답할 필요 없는 질문이 생기고, 세션을 지우면 이력이 함께 사라진다.

그래서 외부 잡 스캔(`runner_loop._poll_external_once`)과 **같은 자리·같은 모양**으로 둔다 —
시간 기준이고, 실패가 워커를 멈추지 않는다.

**켜짐은 주소·토큰이 정한다**(`enabled()` = `sp_core_url` · `sp_core_token` · `sp_core_sync_sec>0`).
주기 기본은 `sp_core_sync_sec=3600`(1시간)이고, 주소·토큰이 비어 있으면 어차피 안 돈다 —
그래서 주소·토큰만 넣으면 켜진다(간격까지 또 설정하지 않아도 된다). 받을 타입은
`KOORM_SP_CORE_TYPES`(기본 plm_project,plm_task,plm_model)로 고른다(KR-06).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import CONNECT_ARGS, SessionLocal
from app.models import OntoSyncRun
from app.runner.sp_core import SpCoreClient, sync_all
from app.shared.errors import short_error

logger = logging.getLogger("koorm.worker")


def enabled() -> bool:
    """주소·토큰·간격이 **모두** 있어야 돈다. 하나라도 비면 꺼진 것이다."""
    return bool(settings.sp_core_url.strip() and settings.sp_core_token.strip()
                and settings.sp_core_sync_sec > 0)


def wanted_types() -> list[str] | None:
    """받을 타입. 설정 `KOORM_SP_CORE_TYPES`(쉼표)로 고른다 — 기본은 **쓰는 것 셋**이다(KR-06).

    공개 35종을 다 받으면 약 1만 9천 건 + 관계 13종이 들어온다. 쓰는 것은 셋뿐이라 기본을 좁혔다.
    설정이 비면 `None` — 공개된 것 전부. 고른 타입 중 공개 안 된 것이 있어도 `sync_all` 이
    **거절하지 않고 건너뛰며 알린다**(응답 `skipped`).
    """
    raw = [t.strip() for t in (settings.sp_core_types or "").split(",") if t.strip()]
    return raw or None


def stopped_types(slugs, *, opened: set[str] | None) -> dict[str, str]:
    """거울에 있는데 **더 받지 않는** 타입 → 까닭(SRC-11). 받기는 받을 타입만 돌므로 나머지는 마지막으로 받은 그대로 멈춘다.

      `not_in_list`    받을 타입(`KOORM_SP_CORE_TYPES`) 밖이다 — 넓히는 것은 박스 설정이다(포털 BOX-01)
      `not_published`  받을 타입이 「공개된 것 전부」(빈 설정)인데 마지막 카탈로그(`opened`)에 없다 — 허브가 공개를 거뒀거나 바꿨다
    ★11-09 실측 — 32 타입이 10-28 에 받은 그대로였는데 타입 줄의 상태는 그때의 `ok` 로 보였다. 상태 칸은 마지막 실행의 기록이라
    고치지 않고, 이 표시를 따로 붙인다.
    """
    wanted = wanted_types()
    out: dict[str, str] = {}
    for slug in slugs:
        if wanted is not None:
            if slug not in wanted:
                out[slug] = "not_in_list"
        elif opened is not None and slug not in opened:
            out[slug] = "not_published"
    return out


# 규칙 14 — 두 실행이 겹치지 않게(워커 주기와 관리자 버튼은 다른 프로세스다). 쥐는 길 가운데 받기(`sync_once`)만 **세션** advisory
# 잠금이고 나머지는 트랜잭션 잠금(`try_lock` — 커밋 · 실패 때 저절로 풀린다)이다. 받기는 허브를 부를 때마다 커밋하므로(트랜잭션을 연 채
# 망을 기다리지 않으려고 — `_CommitBeforeCall`) 트랜잭션 잠금으로는 잠금이 첫 커밋에 풀린다. 세션 잠금은 받기 전용 연결(풀 밖 —
# `_sync_connection`)에 쥐고 그 연결로 받는다 — 받기가 끝나면 연결이 닫히고 닫히면 잠금이 풀린다(어느 길로 나가도 · 예외 · 취소 · 프로세스
# 죽음). 풀에 잠금 쥔 연결이 돌아가 남는 일이 없다. 세션 잠금과 트랜잭션 잠금은 다른 백엔드끼리 서로 막고, 같은 연결(받기 뒤 잇기)은 막지
# 않는다.
LOCK_NAME = "dynaforge.sp_core_sync"
# 이 잠금을 쥐는 길 전부 — 못 쥐어 건너뛰거나 거절하는 문구가 함께 쓴다. 문구마다 따로 적다가 새로 생긴 길(리포트 하나의 과제 잇기)이
# 빠져, 반입끼리 겹친 것을 받기 탓으로 말했다(재검토 11-14 F-14). 쥐는 길을 더하면 여기에 더한다.
# ★이 잠금은 판 이름을 여럿 쥐는 두 길도 가른다 — 자동 잇기 회차(리포트 차례로 판 이름을 하나씩)와 받기 반영(과제마다 key 차례). 둘이 겹치면
# 이름끼리 교착할 수 있다 — 판 이름을 여럿 쥐는 새 길은 이 잠금 아래에서 돈다(`onto.lock_revision_names` · 고침 커밋 적대 검토 12-04)
LOCK_HOLDERS = "받기(뒤따르는 자동 잇기까지) · 합친 과제 옮기기 · 관리자 일괄 적용 · 리포트 하나의 과제 잇기(반입 뒤 · 끊은 기록을 지운 뒤)"
# 관리자 누름(일괄 적용 · 합친 과제 옮기기)이 잠금을 못 쥐었을 때의 409 글 — 한 벌(예전엔 둘의 말끝이 달랐다 — 다음 판 목록 11-15)
BUSY_PRESS = f"busy: 지금 {LOCK_HOLDERS} 가운데 하나가 돌고 있습니다 — 끝난 뒤 다시 누르십시오"


async def try_lock(db) -> bool:
    """이 트랜잭션에 받기 잠금을 건다(못 걸면 `False` — `LOCK_HOLDERS` 가운데 하나가 쥐고 있다)."""
    return bool((await db.execute(text("SELECT pg_try_advisory_xact_lock(hashtext(:k))"), {"k": LOCK_NAME})).scalar())


_SYNC_ENGINE = None


@asynccontextmanager
async def _sync_connection():
    """받기 전용 연결 — 풀 밖(NullPool)이라 나가면 정말 닫힌다(그때 그 연결이 쥔 세션 잠금도 풀린다). 앱 접속과 같은 세션 설정(유휴 한도)."""
    global _SYNC_ENGINE
    if _SYNC_ENGINE is None:
        _SYNC_ENGINE = create_async_engine(settings.database_url, poolclass=NullPool, connect_args=CONNECT_ARGS)
    async with _SYNC_ENGINE.connect() as conn:
        yield conn


async def _hold_lock(conn) -> bool:
    """이 연결에 받기 잠금을 **세션** 잠금으로 건다(못 걸면 `False`). 트랜잭션은 바로 끝낸다 — 잠금은 연결이 닫힐 때까지 남는다."""
    got = bool((await conn.execute(text("SELECT pg_try_advisory_lock(hashtext(:k))"), {"k": LOCK_NAME})).scalar())
    await conn.commit()
    return got


class _CommitBeforeCall:
    """허브를 부르기 **전에** 받기 세션을 커밋하는 감싸개 — 쪽을 받는 동안(망 · 재시도 기다림) 트랜잭션을 열어 두지 않는다. 열어 두면 바뀐 것
    목록의 울타리가 받기 내내 그 시작에 멈춘다(changes/services.py 머리글 · 검토 2차). 키트 §5.3 「쪽마다 커밋해도 된다 — 같은 행이 두 번
    와도 덮어쓰면 그만이다. 기준 시각만 마지막 쪽 뒤에 저장한다」 — 기준 시각은 sync_all 이 흐름을 끝까지 받았을 때만 옮기고, 처음부터
    다시 받아야 하는 것은 상태에 남긴다(sp_core.sync_all 머리글)."""

    def __init__(self, client: SpCoreClient, db) -> None:
        self._client, self._db = client, db

    @property
    def page_size(self) -> int:
        return self._client.page_size

    async def catalog(self) -> dict:
        await self._db.commit()
        return await self._client.catalog()

    async def get(self, path: str, params=None) -> dict:
        await self._db.commit()
        return await self._client.get(path, params)


async def _open_run(*, mode: str, allow_shrink: bool, trigger: str, requested_by: str) -> int:
    """실행 기록을 **따로** 연다 — 본 트랜잭션이 깨져도 기록은 남는다."""
    async with SessionLocal() as db:
        run = OntoSyncRun(mode=mode, allow_shrink=allow_shrink, trigger=trigger, requested_by=requested_by)
        db.add(run)
        await db.commit()
        return run.id


async def _close_run(run_id: int, got: dict) -> None:
    async with SessionLocal() as db:
        run = await db.get(OntoSyncRun, run_id)
        if run is None:
            return
        run.finished_at = datetime.now(timezone.utc)
        run.result = str(got.get("result") or "failed")
        run.revision = got.get("revision")
        run.counts = {"types": got.get("types") or {}, "relations": got.get("relations") or {},
                      "skipped": got.get("skipped") or [], "reflected": got.get("reflected"),
                      "task_links": got.get("task_links")}
        run.problems = list(got.get("problems") or [])
        run.notes = list(got.get("notes") or [])
        run.error = got.get("error")
        await db.commit()


# 받기 뒤 잇기를 건너뛴 까닭 — 층 2 반영이 이름 바뀜 옮기기를 미뤘거나 반영이 깨졌다(사용자 결정 12-03 · 이름 확인 · 12-04 「늘 건너뜀」)
REFLECT_DEFERRED = "reflect_deferred"


async def _link_tasks(db, *, reflect_deferred: int = 0, reflect_failed: bool = False) -> dict:
    """받은 것을 **커밋한 뒤에** 과제 잇기(붙는 것만 · 리포트 전부 — SRC-09). 깨져도 받은 것은 남고 `error` 로 돌려준다.
    ★층 2 반영이 이름 바뀜 옮기기를 미뤘으면(`reflect_deferred` — 미룬 과제 수) 이번 회차는 건너뛰고 `skipped: reflect_deferred` 다(사용자
    결정 12-03). 옛 이름의 판에 남은 리포트를 이 회차가 새 이름으로 풀어 새 판(새 과제@판)에 옮기면, 다음 받기의 옮기기가 그 판으로 접어야
    했다. 다음 받기가 옮긴 뒤에 잇는다. 반영이 깨진 것(`reflect_failed` — 저장점째 되감겨 옮기기도 안 됐다)도 옮기기를 미룬 것으로 보고 같은
    낱말로 건너뛴다(최종 검토 12-04 — 예전엔 미룬 수가 없어 그 회차가 돌았다). 그때 까닭 글은 이름 바뀜이 있었다고 말하지 않고(있었는지 모른다)
    다음 받기를 약속하지 않는다 — 결함이 그대로면 반영은 또 깨진다. 반영이 고쳐질 때까지 받기 뒤 잇기를 쉬고, 받기 결과의 「확인 필요」(층 2
    반영 실패 줄)를 보라고 쓴다(고침 커밋 적대 검토 12-04).

    잇기도 층 2 쓰기다(개정 · 리포트 선) — 이 트랜잭션에도 받기 잠금을 건다. 받기에서 부르면 같은 연결이 세션 잠금을 쥐고 있어 그대로
    걸린다. 못 걸면(다른 받기 · 합친 과제 옮기기 · 관리자 일괄 적용이 쥐었다) 건너뛰고 로그에 한 줄 남긴다(다음 받기가 전부를 다시 본다).
    ★받기 자체는 허브 설정만 보고 돈다(`enabled`) — 과제·개정 기능이 꺼져 있으면(`KOORM_ONTOLOGY=0` · 허브 설정 없음) 잇지 않고
    `skipped: off` 다(반입 뒤 잇기 · 라우트와 같은 판정 — 재검토 11-12). 층 2 반영(`reflect_after_sync` — 허브 이름 바뀜 옮기기)은
    예전처럼 스위치와 따로 돈다.
    """
    from app.modules.ontology import services as onto
    from app.shared.features import ontology_state
    st = ontology_state()
    if not st["enabled"]:
        return {"scope": "all", "skipped": "off", "detail": f"과제·개정 기능이 꺼져 있습니다 — {st['reason']}"}
    if reflect_failed:
        why = ("층 2 반영이 깨졌습니다(저장점째 되감겼습니다) — 옮길 이름 바뀜이 있었는지 모르니 옛 이름의 판을 새 과제로 잇지 않도록 이번 회차를 "
               "건너뛰었습니다. 반영이 고쳐질 때까지 받기 뒤 자동 잇기를 쉽니다 — 받기 결과의 「확인 필요」(층 2 반영 실패 줄)를 보십시오")
        logger.warning("plm task links skipped — %s", why)
        return {"scope": "all", "skipped": REFLECT_DEFERRED, "detail": why}
    if reflect_deferred:
        why = (f"이름이 바뀐 과제 {reflect_deferred}개의 개정 옮기기를 층 2 반영이 미뤘습니다 — 옛 이름의 판에 있는 리포트를 새 과제의 판으로 "
               "잇지 않도록 이번 회차를 건너뛰었습니다. 다음 받기가 옮긴 뒤 잇습니다")
        logger.warning("plm task links skipped — %s", why)
        return {"scope": "all", "skipped": REFLECT_DEFERRED, "detail": why}
    try:
        if not await try_lock(db):
            await db.rollback()
            why = f"{LOCK_HOLDERS} 가운데 하나가 잠금을 쥐어 건너뛰었습니다 — 다음 받기가 잇습니다"
            logger.warning("plm task links skipped — %s", why)
            return {"scope": "all", "skipped": "busy", "detail": why}
        got = await onto.auto_link_tasks(db)
        await db.commit()
        return got
    except Exception as exc:                           # noqa: BLE001 — 잇기 결함이 받기를 무르게 하면 안 된다
        await db.rollback()
        logger.exception("plm task links failed")
        return {"scope": "all", "error": short_error(exc)}               # 짧은 꼴 — 전문은 위 로그(재검토 11-12)


async def full_due(now: datetime | None = None) -> bool:
    """주 1회 처음부터 받을 때가 됐나 — 마지막으로 **끝까지 돈** 처음부터 받기(정상 · 확인 필요)에서 따진다."""
    days = int(settings.sp_core_full_every_days or 0)
    if days <= 0:
        return False
    async with SessionLocal() as db:
        last = (await db.execute(select(func.max(OntoSyncRun.finished_at)).where(
            OntoSyncRun.mode == "full", OntoSyncRun.result.in_(["ok", "needs_check"])))).scalar_one()
    return last is None or (now or datetime.now(timezone.utc)) - last >= timedelta(days=days)


async def sync_once(*, full: bool = False, allow_shrink: bool = False, client: SpCoreClient | None = None,
                    trigger: str = "worker", requested_by: str = "") -> dict:
    """한 번 받는다(층 1 → 커밋 → 층 2 반영 → 커밋). 실패를 예외로 올리지 않는다 — 워커가 이것 때문에 멈추면 안 된다.

    결과는 셋이다(규칙 16) — ok · needs_check · failed. 잠금이 잡혀 있으면(`LOCK_HOLDERS`) 시작하지 않고 `busy` 를 돌려준다(규칙 14).
    `client` 는 시험이 넣는다(MockTransport 를 실은 것) — 망 없이 계약을 고정하려면 필요하다.
    허브를 부를 때마다 커밋한다(`_CommitBeforeCall`) — 멈춘 실행 · 깨진 실행도 그때까지 받은 쪽은 남는다(키트 §5.3). 잠금은 받기 전용
    연결의 세션 잠금이다(`LOCK_NAME` 머리글).
    """
    if not enabled():
        return {"ok": False, "result": "failed", "error": "disabled",
                "detail": "KOORM_SP_CORE_URL/TOKEN/SYNC_SEC 중 비어 있는 것이 있습니다"}
    owns = client is None
    client = client or SpCoreClient(settings.sp_core_url, settings.sp_core_token,
                                    page_size=settings.sp_core_page_size)
    mode = "full" if full else "normal"
    try:
        async with _sync_connection() as conn, AsyncSession(bind=conn, expire_on_commit=False) as db:
            if not await _hold_lock(conn):
                return {"ok": False, "result": "busy", "error": "busy",
                        "detail": f"{LOCK_HOLDERS} 가운데 하나가 잠금을 쥐고 있습니다 — 끝난 뒤 다시 하십시오"}
            run_id = await _open_run(mode=mode, allow_shrink=allow_shrink, trigger=trigger,
                                     requested_by=requested_by)
            try:
                got = await sync_all(db, _CommitBeforeCall(client, db), types=wanted_types(), full=full,
                                     allow_shrink=allow_shrink)
                # 받은 것을 반영 **앞에** 굳힌다 — 굳기 바로 앞에 이 트랜잭션이 찍은 옛 → 새 짝의 처음 받은 때를 굳는 때로 다시 찍는데
                # (`sp_core._restamp_before_commit`), 반영이 같은 트랜잭션에서 먼저 돌면 반영이 옮겨 놓은 것(다시 쓴 옛 key 의 판 · 별칭 · 다리
                # 사람 선)의 때가 늦춘 짝보다 앞이 되어 다음 받기의 반영이 그것을 바뀐 이름으로 끌고 갔다(적대 검토 Z1). 허브를 더 부르지
                # 않고 끝난 받기(마지막 타입에 선 흐름이 없다)만 그랬다 — 부를 때마다 그 앞에서 굳힌다(`_CommitBeforeCall`).
                await db.commit()
                # 층 2 — 사본 표만 읽어 이 플랫폼에 반영한다(식별자 바뀜 → 우리 개정 · 별칭). 멈춘 실행도 끝까지
                # 받은 흐름은 이미 사본에 있으므로 반영한다. ★저장점 안에서 — 반영이 깨져도 받은 것(층 1)은 남기고
                # 「확인 필요」 로 알린다(반영 결함 하나가 받기를 영영 막으면 안 된다).
                from app.modules.ontology import services as onto
                try:
                    async with db.begin_nested():
                        got["reflected"] = await onto.reflect_after_sync(db)
                except Exception as exc:               # noqa: BLE001
                    logger.exception("plm reflect failed")
                    got["reflected"] = {"error": short_error(exc)}        # 짧은 꼴 — 전문은 위 로그(재검토 11-12)
                    got["problems"] = [*(got.get("problems") or []), f"층 2 반영 실패 — {short_error(exc)}"]
                    if got.get("result") == "ok":
                        got["result"] = "needs_check"      # ok 는 그대로 — 받기는 끝까지 돌았다(sync_all 과 같은 뜻)
                skipped = (got.get("reflected") or {}).get("bridge_ends_error")
                if skipped:
                    # 층 2 반영의 일부(코어 다리 사람 선의 끝 옮기기)만 건너뛰었다 — 나머지는 반영됐다. 받기는 끝까지 돌았으니 ok 를
                    # 「확인 필요」 로만 낮춘다(층 2 반영 실패와 같은 자세)
                    got["problems"] = [*(got.get("problems") or []),
                                       f"층 2 반영 일부 건너뜀 — 코어 다리 사람 선의 끝 옮기기({skipped}). 다음 받기가 다시 봅니다"]
                    if got.get("result") == "ok":
                        got["result"] = "needs_check"
                deferred = (got.get("reflected") or {}).get("deferred")
                if deferred:
                    # 미룬 옮기기는 실패가 아니다(다음 받기가 옮긴다) — 그래도 그 사이 그 과제의 개정은 옛 이름에 남아 있으니 실행 기록의
                    # 알림 줄에 적는다. 예전엔 counts.reflected.deferred 수뿐이라 화면 어디에도 안 보였다(재검토 11-14 P-06)
                    logger.warning("plm reflect deferred %s task(s) — 다음 받기가 옮긴다", deferred)
                    # 미룬 수에는 미룬 과제의 옛 이름으로 바뀐 과제도 든다(함께 미룸 — 적대 검토 RVQ4) — 글이 두 까닭을 다 말한다(예전 글은
                    # 「누가 고치고 있었다」 하나뿐이라 함께 미룬 과제에 틀렸다 — 적대 검토 rvpy9)
                    got["notes"] = [*(got.get("notes") or []),
                                    f"이름이 바뀐 과제 {deferred}개의 개정을 옮기지 못하고 미뤘습니다 — 그 과제의 리포트 · 판을 그때 누가 "
                                    "고치고 있었거나, 미룬 과제의 옛 이름으로 바뀐 과제라 함께 미뤘습니다. 다음 받기가 옮깁니다"]
                # 반영한 것을 굳힌다 — 받은 것은 반영 앞에서 굳혔다(멈춘 실행도 끝까지 받은 흐름의 기준 시각은 그때 옮겨 두어 다음 실행이
                # 거기서 잇는다).
                await db.commit()
            except Exception as exc:                   # noqa: BLE001
                await db.rollback()
                logger.exception("plm sync failed")
                got = {"ok": False, "result": "failed", "error": "exception",
                       "detail": f"{type(exc).__name__}: {exc}"}
            # SRC-09 — 받은 것이 굳은 뒤(멈춘 실행도 받은 타입이 있으면) 과제 잇기. 결과는 실행 기록의 counts.task_links 에 남고,
            # 깨지면 받은 것은 그대로 두고 「확인 필요」 로 알린다(층 2 반영 실패와 같은 자세).
            if got.get("types"):
                reflected = got.get("reflected") or {}
                links = got["task_links"] = await _link_tasks(
                    db, reflect_deferred=int(reflected.get("deferred") or 0), reflect_failed="error" in reflected)
                if links.get("error"):
                    got["problems"] = [*(got.get("problems") or []), f"과제 잇기 실패 — {links['error']}"]
                    if got.get("result") == "ok":
                        got["result"] = "needs_check"
            await _close_run(run_id, got)
            got["run_id"] = run_id
    except Exception as exc:                           # noqa: BLE001 — 잠금 · 기록을 못 열었다
        logger.exception("plm sync could not start")
        return {"ok": False, "result": "failed", "error": "exception", "detail": f"{type(exc).__name__}: {exc}"}
    finally:
        if owns:
            await client.close()
    if got.get("result") == "ok":
        counts = {k: v.get("rows", 0) for k, v in (got.get("types") or {}).items()}
        logger.info("plm sync ok — 판 %s · %s", got.get("revision"), counts)
    else:
        logger.warning("plm sync %s — %s", got.get("result"), got.get("error") or got.get("problems"))
    links = got.get("task_links") or {}
    if "linked" in links:
        logger.info("plm task links — 이음 %s · 후보 %s · 못 붙임 %s · 이름 없음 %s · 이미 %s · 사람 판 %s · 합친 과제 %s",
                    links["linked"], links["candidates"], links["unmatched"], links["reports_without_a_name"],
                    links["already"], links["kept_manual"], links["kept_merged"])
    return got
