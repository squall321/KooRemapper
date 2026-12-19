# SP 허브의 코어 API 로 기준정보(과제 · 개발모델 …)를 **받는** 쪽(층 1) — 받기만 하고 고치지 않는다
"""출처: StandardPlatform `backend/app/modules/coreapi/kit/sp_core_pull.py`@e2676ad(키트 2026-11-06 판 — 받기는 2026-10-21 판과 같다 · 봉투 세 칸 · 선 참조 칸 key)와 지시서
`kit/01-AI-GUIDE.md` §5. 그 키트는 `requests`+`sqlite3` 이다 — 여기서는 **httpx + SQLAlchemy** 로 옮겼다.

**층 1 이다** — SP 규칙만 알고 이 플랫폼의 쓰임(개정 잇기 등)은 모른다. 반영은 층 2(`app/modules/ontology/services.py`)가
사본 표만 읽어서 한다. 규칙 번호는 지시서 §5.6 의 열여섯을 그대로 단다 — 한 줄을 고칠 때 무엇을 깨는지 보이게.

계약 —

    GET /core                                   → {system, revision, as_of, kit_version, types[]}
    GET /core/{type}?since=&cursor=&limit=      → {type_slug, as_of, since, next, items[]}
    GET /core/{type}/relations?since=&cursor=   → {…, reset, reset_reason, items[{src, relation, dst, dst_type, …}]}
    Authorization: Bearer <core:read 범위 토큰>

DynaForge 사정 셋(계획 `docs/01-plan/features/sp-receive-1030.plan.md`) —
- 선 표(`onto_relations`)에 허브 선과 우리 선(개정 · 리포트)이 함께 산다. 끊기 · 정리는 **허브 선(source=hub)만** 한다.
- 끊은 선은 지우지 않고 `deleted` 로 둔다(이 표의 규약 — 지시서는 한 가지로 일관하라고만 한다).
- 우리 선이 가리키는 허브 객체가 사라지거나 합쳐져도 우리 선은 그대로다 — 층 2 와 사람이 정한다(사용자 결정 10-30).

실패를 예외로 올리지 않는다 — 결과 사전으로 돌려준다(이 리포 규약). 결과는 셋이다(규칙 16): `ok`(정상) ·
`needs_check`(끝까지 돌았지만 사람이 볼 것이 있다) · `failed`(멈췄다). 토큰은 어디에도 찍지 않는다.
"""
from __future__ import annotations

import asyncio
import re
import weakref
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Awaitable, Callable, Iterable, Mapping

import httpx
from sqlalchemy import and_, delete, event, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import (
    SOURCE_HUB,
    OntoCatalog,
    OntoObject,
    OntoPreviousKey,
    OntoRelation,
    OntoRelationType,
    OntoSyncState,
    OntoType,
)

KIT_VERSION = "2026-12-19"
DEFAULT_TIMEOUT = 60.0
# 규칙 11 — 연결 오류 · 429 · 5xx 는 2초 · 4초 뒤 다시(모두 세 번 시도). 시험은 (0, 0) 을 준다.
RETRY_WAITS = (2.0, 4.0)
# 규칙 11 — 404 는 코드 **끝**으로 가른다(접두사는 설치마다 다를 수 있다).
NOT_PUBLISHED = "CORE-0001"
CURSOR_LOST = "CORE-0002"
# 한 흐름에서 받을 쪽 수 상한 — 커서가 제자리를 돌면(서버 버그 · 우리 오해) 영원히 돈다.
MAX_PAGES = 10_000
# 규칙 7 — 처음부터 받았는데 가진 것의 이 비율보다 많이(그리고 GONE_FLOOR 건보다 많이) 안 왔으면 정리하지 않는다.
GONE_LIMIT = 0.5
GONE_FLOOR = 10
_CHUNK = 400


class _NotPublished(Exception):
    """`-CORE-0001` — 공개되지 않은 타입(공개를 거두었거나 이름이 틀렸다). 그 타입만 건너뛴다(규칙 11 · 16)."""


class _Stop(Exception):
    """이번 실행을 멈출 오류 — 인증 거절 · 주소 오류 · 되풀이되는 커서 오류 · reset 되풀이 · 서버 오류 계속."""

    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind
        self.detail = detail


def _said(response: httpx.Response) -> str:
    try:
        body = response.json()
        return str((body.get("error") or {}).get("message") or body)[:300]
    except ValueError:
        return response.text[:300]


def _error_code(response: httpx.Response) -> str:
    try:
        return str((response.json().get("error") or {}).get("code") or "")
    except ValueError:
        return ""


def _chunks(items: list, size: int = _CHUNK) -> Iterable[list]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


class SpCoreClient:
    """코어 API 읽기 전용 클라이언트. 자격이 없으면 **아무것도 부르지 않는다**."""

    def __init__(self, base_url: str, token: str, *,
                 client: httpx.AsyncClient | None = None,
                 timeout: float = DEFAULT_TIMEOUT, page_size: int = 500,
                 retry_waits: tuple[float, ...] = RETRY_WAITS,
                 sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep) -> None:
        self.base = (base_url or "").strip().rstrip("/")
        self.token = (token or "").strip()
        self.page_size = page_size
        self.retry_waits = tuple(retry_waits)
        self._sleep = sleep
        self._timeout = timeout
        self._client = client
        self._owns_client = client is None

    @property
    def available(self) -> bool:
        return bool(self.base and self.token)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            # ★trust_env=False — 프록시 환경변수(HTTP(S)_PROXY)를 따르지 않는다(KR-14). 따르면
            #   NO_PROXY 에 허브가 빠졌을 때 `core:read` 토큰이 사내 프록시를 평문으로 지난다.
            self._client = httpx.AsyncClient(timeout=self._timeout, trust_env=False)
        return self._client

    async def get(self, path: str, params: Mapping[str, Any] | None = None) -> dict:
        """→ {"ok": True, "body": …} 또는 {"ok": False, "error": 종류, "code", "status", "detail"}.

        종류 — unavailable · auth(401 · 403, 즉시 멈춤) · not_published(`-CORE-0001`) · cursor_lost(`-CORE-0002`) ·
        not_found(그 밖 404 — 주소 오류) · server(429 · 5xx 가 세 번 계속) · transport(연결 오류 세 번) ·
        http_<n>(그 밖 4xx) · unparsable_reply · bad_url(주소가 URL 이 아니다 — 예시 .env 의 자리표시 `<…>` 를 그대로 둔 것,
        다시 하지 않는다).
        """
        if not self.available:
            return {"ok": False, "error": "unavailable",
                    "detail": "허브 주소 또는 토큰이 없습니다(KOORM_SP_CORE_URL/KOORM_SP_CORE_TOKEN)"}
        attempts = len(self.retry_waits) + 1
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                res = await self._http().get(
                    self.base + path,
                    headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
                    params=dict(params or {}), timeout=self._timeout)
            except httpx.InvalidURL as exc:
                # HTTPError 가 아니다 — 잡지 않으면 「예외로 올리지 않는다」 를 깨고 받기가 통째로 터진다(HP-71, 2026-11-25).
                #   보내기 전에 막힌 것이라 아무 데도 닿지 않았다.
                return {"ok": False, "error": "bad_url",
                        "detail": f"허브 주소가 URL 이 아닙니다 — KOORM_SP_CORE_URL 의 자리표시(<…>)를 바꿨는지 보십시오: {exc}"}
            except httpx.HTTPError as exc:
                if not last:
                    await self._sleep(self.retry_waits[attempt])
                    continue
                return {"ok": False, "error": "transport", "detail": f"{type(exc).__name__}: {exc}"}
            if res.status_code in (401, 403):
                return {"ok": False, "error": "auth", "status": res.status_code,
                        "detail": f"인증이 거절됐습니다(HTTP {res.status_code}) — 토큰과 범위(core:read)를 확인하십시오: {_said(res)}"}
            if res.status_code == 404:
                code = _error_code(res)
                if code.endswith(NOT_PUBLISHED):
                    return {"ok": False, "error": "not_published", "code": code, "status": 404, "detail": _said(res)}
                if code.endswith(CURSOR_LOST):
                    return {"ok": False, "error": "cursor_lost", "code": code, "status": 404, "detail": _said(res)}
                return {"ok": False, "error": "not_found", "code": code, "status": 404,
                        "detail": f"주소를 찾지 못했습니다(HTTP 404) — 허브 주소(KOORM_SP_CORE_URL)를 확인하십시오: {path}"}
            if res.status_code == 429 or res.status_code >= 500:
                if not last:
                    await self._sleep(self.retry_waits[attempt])
                    continue
                return {"ok": False, "error": "server", "status": res.status_code,
                        "detail": f"허브 오류가 계속됩니다(HTTP {res.status_code}): {_said(res)}"}
            if res.status_code >= 400:
                return {"ok": False, "error": f"http_{res.status_code}", "code": _error_code(res),
                        "status": res.status_code, "detail": _said(res)}
            try:
                return {"ok": True, "body": res.json()}
            except ValueError:
                return {"ok": False, "error": "unparsable_reply", "detail": res.text[:300]}
        return {"ok": False, "error": "transport", "detail": "시도가 남지 않았습니다"}   # 닿지 않는다

    async def catalog(self) -> dict:
        return await self.get("/core")

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None


# ── 쪽 ─────────────────────────────────────────────────────────────────────

def _new_counts() -> dict[str, int]:
    return {"rows": 0, "deleted": 0, "pages": 0, "reset": 0, "restarted": 0, "full": 0,
            "renamed": 0, "rekey_kept": 0, "revived": 0, "cut": 0, "gone": 0, "held_back": 0, "skipped_gone": 0,
            "moved": 0, "moved_waiting": 0}


async def _pages(client: SpCoreClient, path: str, since: str, counts: dict[str, int],
                 label: str) -> AsyncIterator[dict]:
    """쪽을 마지막까지 내준다 — 객체와 선이 **같은 규칙**(since · next · as_of · reset · 404).

    끝나면 `counts["full"]` 이 처음부터 받았는지(since 없이) 말한다 — 그때만 부재 대조를 한다(규칙 7).
    """
    cursor = ""
    while True:
        if counts["pages"] >= MAX_PAGES:
            raise _Stop("too_many_pages", f"{label}: 쪽이 {MAX_PAGES} 을 넘었습니다 — 커서가 제자리를 돕니다")
        params: dict[str, Any] = {"limit": client.page_size}
        if since:
            params["since"] = since          # 규칙 1 — 받은 as_of 를 글자 그대로
        if cursor:
            params["cursor"] = cursor        # `next` 는 그대로 돌려준다(모양은 약속이 아니다)
        reply = await client.get(path, params)
        if not reply["ok"]:
            kind = str(reply.get("error"))
            if kind == "cursor_lost":
                # 규칙 11 — 커서를 못 읽으면 커서 없이 **같은 since 로** 한 번 더(같은 행이 두 번 와도 덮어쓰면 그만이다).
                #   되풀이되면 무한히 돌 자리다.
                if not cursor or counts["restarted"]:
                    raise _Stop("cursor_lost", f"{label}: 커서를 읽을 수 없다는 답이 되풀이됩니다 — 허브에 물어야 합니다: "
                                               f"{reply.get('detail')}")
                cursor, counts["restarted"] = "", 1
                continue
            if kind == "not_published":
                # 코드를 남긴다 — `-CORE-0001`(공개 안 됨)은 고칠 곳이 허브 관리자다. 사유 문구만 남기면 어느 쪽인지 모른다.
                raise _NotPublished(f"[{reply.get('code') or '-'}] {reply.get('detail') or ''}")
            raise _Stop(kind, f"{label}: {reply.get('detail')}")
        body = reply["body"] or {}
        if body.get("reset"):
            # 규칙 9 — **처음부터 다시 받으라는 말이다.** 빈 쪽을 「바뀐 것 없음」 으로 읽으면 이미 끊긴 것을 영영
            #   들고 있다. 두 번 연속이면 멈춘다.
            if counts["reset"]:
                raise _Stop("reset_loop", f"{label}: since 를 비웠는데도 reset 이 옵니다 — 허브에 물어야 합니다: "
                                          f"{body.get('reset_reason') or ''}")
            since, cursor, counts["reset"] = "", "", 1
            continue
        counts["pages"] += 1
        cursor = str(body.get("next") or "")
        if not cursor:
            counts["full"] = 0 if since else 1
        yield body
        if not cursor:
            return            # 규칙 2 — `next` 가 빌 때까지 이어 받는다


# ── 객체 ───────────────────────────────────────────────────────────────────

def _old_keys(row: Mapping[str, Any]) -> list[str]:
    """이 행의 옛 식별자 — `previous_keys`(전부, 오래된 것부터)와 `renamed_from`(마지막 것)."""
    key = str(row.get("key") or "")
    out: list[str] = []
    for one in [*(row.get("previous_keys") or []), row.get("renamed_from")]:
        if one and str(one) != key and str(one) not in out:
            out.append(str(one))
    return out


async def _move_edge_ends(db, type_slug: str, key: str, olds: list[str]) -> None:
    """허브 선의 끝을 새 key 로 — 출발 쪽은 (그 타입, 옛 key), 도착 쪽은 (그 타입 또는 빈 도착 타입, 옛 key).

    새 끝으로 같은 선이 이미 있으면 옛 줄은 같은 선의 두 번째 줄이라 지운다(살아 있는 쪽을 남긴다).
    """
    rows = (await db.execute(select(OntoRelation).where(
        OntoRelation.source == SOURCE_HUB,
        or_(and_(OntoRelation.src_type == type_slug, OntoRelation.src_key.in_(olds)),
            and_(OntoRelation.dst_type.in_([type_slug, ""]), OntoRelation.dst_key.in_(olds)))))).scalars().all()
    for r in rows:
        src = key if (r.src_type == type_slug and r.src_key in olds) else r.src_key
        dst = key if (r.dst_type in (type_slug, "") and r.dst_key in olds) else r.dst_key
        clash = (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == r.relation, OntoRelation.src_type == r.src_type, OntoRelation.src_key == src,
            OntoRelation.dst_type == r.dst_type, OntoRelation.dst_key == dst, OntoRelation.id != r.id))).scalar_one_or_none()
        if clash is not None:
            if clash.deleted and not r.deleted:
                clash.deleted = False
            await db.delete(r)
        else:
            r.src_key, r.dst_key = src, dst
    await db.flush()


def _later(at: Any, than: Any) -> bool:
    """허브 시각 `at` 이 `than` 보다 **뒤**인가 — 어느 쪽이 비었으면 아니다. 둘 다 시각으로 읽히면 시각으로(`Z` · `+00:00` · 소수 자리가
    달라도 같은 때는 같다), 아니면 글자로 견준다."""
    if not at or not than:
        return False
    try:
        return (datetime.fromisoformat(str(at).replace("Z", "+00:00"))
                > datetime.fromisoformat(str(than).replace("Z", "+00:00")))
    except (TypeError, ValueError):
        return str(at) > str(than)


async def _rekey(db, type_slug: str, key: str, olds: list[str], *,
                 got: Mapping[str, list[str]] | None = None, at: Any = None) -> tuple[int, int, int]:
    """규칙 5 — 식별자가 바뀐 것: 가진 행과 허브 선을 **새 key 로 옮긴다.** (옮긴 행 수, 남긴 행 수, 그 가운데 ② 로만 남긴 수)를 돌려준다.

    옮기지 않으면 새 key 가 처음 보는 것이 되어 같은 것이 둘이 된다. 오래 안 받았으면 가진 것이 마지막 옛
    식별자가 아닐 수 있어(A→B→C 에서 A) 옛 식별자를 전부 본다. 옛 → 새 짝은 `onto_previous_keys` 에 남긴다 —
    다른 곳(우리 개정 · 별칭 · 다른 행의 참조 칸)에 남은 옛 값을 거기서 푼다(층 2).

    ★옛 key 로 가진 행이 **다른 객체**일 수 있다 — 허브는 비운 옛 key 를 다른 객체가 다시 쓰게 둔다. 아래 셋 가운데 하나면 그 행을 다른
    객체로 보고 **그대로 둔다**(옮기지도 지우지도 않는다 — 사용자 결정 12-05 「StepForge 의 세 조건을 우리도」).
      ① 새 key 행을 이미 가졌다   ② 그 행을 이번 받기에서 받았다(`got`)   ③ 그 행의 허브 시각이 들어온 행의 것(`at`)보다 뒤다
    ① 은 새 key 의 **아무 행**에 선다 — 남이 쓰다 떠난 무덤 · 숨긴 행 · 그만 쓴 행 · 부재로 비활성인 행이어도 선다(사용자 결정 12-13 Z3-2 (가)). 그
    꼴에서 이 객체의 옛 행이 산 유령으로 남는 것은 처음부터 받기가 고치는 알려진 한계다 — 12-12 에 ① 을 그 key 를 가리는 행에만 세웠다가(Z3) 옛 key
    를 다시 쓴 산 객체를 그 행으로 끌어가 잃는 꼴(이름 사슬 뒤 가장 옛 key 의 재사용 · 이 객체 자신의 무덤 · 숨김 · 그만 쓴 행 · 숨은 채 개명 —
    StepForge D-721)이 나와 되돌렸다. 낡은 행에 선 ① 은 옛 key 의 행(남의 것일 수 있다)을 남기고, 이 객체가 그 무덤 위에 앉는 것이 되살림이라 받기가
    선을 처음부터 받는다 — 유령은 데이터를 잃지 않는다. StepForge main 의 수신부와 ① · 옛 식별자 차례(허브가 준 차례 — 오래된 것부터)가
    같다(`tests/test_sp_rule5_guards.py`).
    남긴 행의 선은 그 객체의 것이라 끝을 옮기지 않는다. 짝은 남겼어도 적는다(이름이 바뀐 것은 사실이고 층 2 가 그 짝을 쓴다). ② 로만 남긴 행(① 이
    서지 않은 때)은 대개 원래 객체의 행을 앞 쪽(같은 쪽의 앞 행도 — `_pull_type` 은 행마다 옮기고 적용한다)의 다시 쓴 객체가 덮은 것이다 — 원래
    객체의 허브 선이 그 행에 매달려 있고 허브는 key 만 바뀐 객체의 선을 증분으로 다시 보내지 않는다. 그 수를 따로 돌려주면 받기가 선을 처음부터
    받는다(사용자 결정 12-05 「② 로만 남기면 선을 처음부터」). 예전엔 ① 에서 옛 행을 지웠다(키트 §5.4 「같은 것의 두 번째 줄」) — 다시 쓴 객체의
    행과 선이 받을 때마다 사라졌다. 이제 여기서는 객체 행을 지우지 않는다 — 정말 두 번째 줄이면 처음부터 받기의 정리(`_prune_rows`)가 치운다. 세
    조건으로도 못 가르는 꼴은 `docs/requests/sp-kit-rule5-key-reuse-1204.md` 에 적어 두었다.
    """
    moved = kept = taken = 0
    took: dict[str, datetime] = {}    # ② 로만 남긴 옛 key → 그 행을 맞춘 이번 받기의 앞선 트랜잭션이 굳은 때 — 짝의 처음 받은 때로 쓴다
    has_new = (await db.execute(select(OntoObject.id).where(
        OntoObject.type_slug == type_slug, OntoObject.key == key))).first() is not None
    held = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == type_slug, OntoObject.key == key, OntoObject.source == SOURCE_HUB))).scalars().first()
    held_prev = set((held.previous_keys or []) if held is not None else [])
    history = set(olds) | held_prev   # 이 객체의 이름 이력 — 옮긴 행의 옛 식별자를 아래에서 더한다(남긴 행 · 다른 객체의 것은 넣지 않는다)
    ends: list[str] = []              # 선의 끝을 새 key 로 옮길 옛 key — 남긴 행의 것은 뺀다
    for old in olds:
        obj = (await db.execute(select(OntoObject).where(
            OntoObject.type_slug == type_slug, OntoObject.key == old,
            OntoObject.source == SOURCE_HUB))).scalar_one_or_none()
        if obj is None:
            ends.append(old)          # 행은 없고 선만 이 key 를 끝으로 가졌을 수 있다 — 예전대로 이 객체의 선으로 보고 옮긴다
            continue
        if has_new or (got is not None and old in got) or _later(obj.updated_at, at):
            kept += 1                 # 다른 객체다 — 행도 선도 그대로 둔다
            if not has_new and got is not None and old in got:
                taken += 1            # ② 로만 남겼다 — 그 행에 매달린 원래 객체의 선을 처음부터 받아 맞춘다
                # 그 행을 이번 받기의 앞선 트랜잭션이 맞췄으면(쪽마다 굳히는 받기의 앞 쪽) 그 트랜잭션이 굳은 때부터 거울의 이 key 는 남의
                # 눈에도 다시 쓴 객체였다 — 짝의 처음 받은 때를 그때로 둔다(`_record_pairs` — 사용자 결정 12-12 Q3 W3 · 12-13 D-1). 이 트랜잭션만
                # 맞췄으면(같은 쪽 · 한 트랜잭션 받기) 예전대로 — 같은 트랜잭션인지도 그 기록으로 가린다(D-1 · 예전엔 `synced_at < now()` 로 가려
                # 산 행이 없는 묶음이 앞선 트랜잭션으로 읽혔다 — 적대 검토 rvpy10 F2)
                settled = _settled_at(db, type_slug, old)
                if settled is not None:
                    took[old] = settled
            continue
        history |= set(obj.previous_keys or [])
        obj.key = key
        obj.keyed_at = func.clock_timestamp()   # 이 행이 새 key 를 지금 얻었다(아래 save_rows 의 `keyed_at` 설명)
        obj.previous_keys = [k for k in dict.fromkeys([*(obj.previous_keys or []), *olds]) if k != key]
        has_new = True
        held = held or obj
        moved += 1
        ends.append(old)
    if held is not None:
        # 새 key 행이 이 이름 이력을 지닌다 — 같은 사실을 다시 받으면 짝 장부를 안 건드린다(아래). 예전엔 옮긴 행만 지녀, 남긴 꼴로 새로
        # 들어간 행은 다시 받을 때마다 짝을 다시 셌다
        held.previous_keys = [k for k in dict.fromkeys([*(held.previous_keys or []), *olds]) if k != key]
    await db.flush()
    if ends:
        await _move_edge_ends(db, type_slug, key, ends)
    # 짝 장부 — 새 key 행이 이미 지닌 옛 식별자는 이번 받기에 새 사실이 아니다(허브는 옛 식별자를 행마다 늘 다시 싣는다). 그것은 장부를
    # 건드리지 않는다(사용자 결정 12-05 D1 「거울 행이 이미 지닌 옛 식별자는 장부를 안 건드림」 — 예전엔 원래 B 를 다시 받을 때마다 사슬
    # 고쳐 쓰기가 다른 것의 짝 X → A 를 X → B 로 바꾸거나, 다른 것의 이름 바뀜이 된 짝을 다시 셌다)
    fresh = [o for o in olds if o not in held_prev]
    if fresh:
        await _record_pairs(db, type_slug, key, olds, fresh, history, got, took)
    return moved, kept, taken


_STAMPED = "sp_core.stamped"     # 세션 info — (이 트랜잭션, {이 트랜잭션이 처음 받은 때를 찍은 짝: 그때 감싼 저장점들})
_WRITTEN = "sp_core.written"     # 세션 info — (이 트랜잭션, {이 트랜잭션이 맞춘 (타입, key): 그때 감싼 저장점들})
_SETTLED = "sp_core.settled"     # 세션 info — 이번 받기에서 굳은 트랜잭션마다 (굳은 DB 시각, 그 트랜잭션이 맞춘 (타입, key) 들) · 굳은 차례


def _listen(db) -> None:
    """굳기 바로 앞(`_restamp_before_commit`)과 저장점 되감기(`_forget_rolled_back_stamps`)를 세션마다 한 번 듣는다."""
    if not db.info.get("sp_core.restamp_hook"):
        event.listen(db.sync_session, "before_commit", _restamp_before_commit)
        event.listen(db.sync_session, "after_soft_rollback", _forget_rolled_back_stamps)
        db.info["sp_core.restamp_hook"] = True


def _this_transaction(db, name: str) -> dict:
    """세션 info 의 그 자리를 지금 트랜잭션의 것으로 — 다른(지난) 트랜잭션의 것이면 새로 연다. 트랜잭션이 아직 없으면(SQL 을 하나도 내지 않은
    쪽 사이 — 적을 것이 없다) 버릴 dict 를 돌려준다(적대 검토 rvpy11 F1 — 예전엔 `weakref.ref(None)` 이 TypeError 로 받기를 멈췄다)."""
    root = db.sync_session.get_transaction()
    if root is None:
        return {}
    held = db.info.get(name)
    if held is None or held[0]() is not root:
        held = (weakref.ref(root), {})
        db.info[name] = held
    return held[1]


def _savepoints(db) -> list[weakref.ref]:
    """지금 감싼 저장점들(안쪽부터)."""
    around: list[weakref.ref] = []
    point = db.sync_session.get_nested_transaction()
    while point is not None and point.nested:
        around.append(weakref.ref(point))
        point = point.parent
    return around


def _stamped_now(db, type_slug: str, old: str) -> None:
    """이 트랜잭션이 짝 (type_slug, old) 의 처음 받은 때를 찍었다고 적는다 — 굳기 바로 앞에 다시 찍는다(`_restamp_before_commit`). 그때 감싼
    저장점들(안쪽부터)도 함께 적는다 — 그 가운데 하나가 되감기면 이 찍음도 없던 일이라 걷는다(`_forget_rolled_back_stamps`)."""
    _listen(db)
    marks = _this_transaction(db, _STAMPED)
    if (type_slug, old) not in marks:
        marks[(type_slug, old)] = _savepoints(db)


def _wrote(db, type_slug: str, keys: Iterable[str]) -> None:
    """이 트랜잭션이 그 key 들의 행을 맞췄다고 적는다 — 굳기 바로 앞에 그 트랜잭션이 굳는 때와 함께 받기 한 번의 기록(`_SETTLED`)으로
    옮긴다(`_restamp_before_commit` · 사용자 결정 12-13 D-1). 감싼 저장점이 되감기면 그 안에서 처음 적은 key 는 걷는다(찍은 짝과 같다). key 가
    없으면(key 없는 행만 든 묶음 — SQL 도 없다) 곧바로 돌아간다."""
    keys = list(keys)
    if not keys:
        return
    _listen(db)
    marks = _this_transaction(db, _WRITTEN)
    around: list[weakref.ref] | None = None
    for key in keys:
        if (type_slug, key) not in marks:
            around = _savepoints(db) if around is None else around
            marks[(type_slug, key)] = around


def _settled_at(db, type_slug: str, key: str) -> datetime | None:
    """이번 받기에서 그 key 의 행을 맞춘 트랜잭션 가운데 **이미 굳은** 첫 것이 굳은 때 — 없으면 None(지금 트랜잭션만 맞췄다)."""
    for at, keys in db.info.get(_SETTLED) or []:
        if (type_slug, key) in keys:
            return at
    return None


def _new_receive(db) -> None:
    """받기 한 번의 굳은 기록을 새로 연다 — 「이번 받기」(규칙 5 의 조건 ② · `got`)와 같은 자리에서 연다(`_pull_type` 의 처음 · 다시 시작)."""
    db.info[_SETTLED] = []


def _forget_rolled_back_stamps(session, previous_transaction) -> None:
    """저장점이 되감겼다 — 그 안에서(그 안의 저장점에서도) 찍은 짝 · 맞춘 key 를 목록에서 뺀다. 그 찍음은 저장점과 함께 없던 일이라, 굳힐 때
    다시 찍으면 이미 굳어 있던 짝의 처음 받은 때를 고쳐 쓴다(적대 검토 r4). 맞춘 key 도 그 트랜잭션이 맞춘 것이 아니게 된다(D-1). 같은 짝 ·
    key 를 저장점 앞에서 먼저 적었으면 그것은 남는다(앞에서 적은 그대로다). 전체를 되감으면 손대지 않는다 — 목록이 그 트랜잭션의 것이라 다음
    굳기가 보지 않는다."""
    if not previous_transaction.nested:
        return
    for name in (_STAMPED, _WRITTEN):
        held = session.info.get(name)
        if not held:
            continue
        for mark, around in list(held[1].items()):
            if any(ref() is previous_transaction for ref in around):
                del held[1][mark]


def _restamp_before_commit(session) -> None:
    """굳기 바로 앞 — 이 트랜잭션이 찍은 짝의 처음 받은 때를 **지금**(문장 시각)으로 다시 찍는다(적대 검토 RVQ3 · 권고 (가)).

    받기가 짝을 찍고 굳기 전까지 그 짝은 남에게 안 보인다 — 그 창에 옛 key 로 확정한 판 · 별칭 · 다리 사람 선은 `keyed_now` 가 짝을 못 보고
    지금을 찍어 처음 받은 때보다 뒤가 되고, 그 뒤 어느 반영도 옮기지 않았다(화면은 「다음 받기가 옮긴다」). 그 창의 것은 옛 key 가 아직 원래
    것을 뜻하던 때 만든 것이다(읽기 ⓑ) — 굳는 때로 다시 찍으면 다음 반영이 옮긴다. ★그래서 반영은 짝을 찍은 트랜잭션이 굳은 **뒤에** 돈다
    — 같은 트랜잭션에서 반영이 먼저 돌면 반영이 옮겨 놓은 것(다시 쓴 옛 key 의 판 · 별칭 · 다리 사람 선)도 다시 찍은 짝보다 앞이 되어 다음
    반영이 바뀐 이름으로 끌고 간다(적대 검토 Z1 — `plm_sync.sync_once` 가 반영 앞에 굳힌다). 찍은 차례는 지킨다(먼저 찍은 것부터 한 문장씩 —
    한 받기 안의 짝 차례). 저장점(begin_nested)이 풀릴 때는 돌지 않고, 되감긴 저장점 안에서 찍은 짝은 다시 찍지 않는다(`_forget_rolled_back_stamps`).
    쪽마다 굳히는 받기(plm_sync)는 쪽마다 그 쪽의 짝을 다시 찍는다.
    ★끝으로 이 트랜잭션이 굳는 DB 시각(이 문장 시각)과 이 트랜잭션이 맞춘 key 를 받기 한 번의 기록(`_SETTLED`)에 적는다 — 뒤 트랜잭션이 그
    key 의 행을 ② 로만 남기면 이 때를 짝의 처음 받은 때로 쓴다(`_rekey` · 사용자 결정 12-13 D-1)."""
    if session.in_nested_transaction():
        return
    root = session.get_transaction()
    held = session.info.pop(_STAMPED, None)
    if held and held[0]() is root and held[1]:
        for type_slug, old in session.execute(select(OntoPreviousKey.type_slug, OntoPreviousKey.old_key).where(
                tuple_(OntoPreviousKey.type_slug, OntoPreviousKey.old_key).in_(list(held[1]))).order_by(OntoPreviousKey.seen_at)).all():
            session.execute(update(OntoPreviousKey).where(
                OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.old_key == old).values(seen_at=func.clock_timestamp()))
    written = session.info.pop(_WRITTEN, None)
    if written and written[0]() is root and written[1]:
        at = session.execute(select(func.clock_timestamp())).scalar_one()
        session.info.setdefault(_SETTLED, []).append((at, frozenset(written[1])))


async def _record_pairs(db, type_slug: str, key: str, olds: list[str], fresh: list[str], history: set[str],
                        got: Mapping[str, list[str]] | None, took: Mapping[str, datetime] | None = None) -> None:
    """옛 → 새 짝을 `onto_previous_keys` 에 적는다(규칙 5 · 층 2 가 다른 곳에 남은 옛 값을 푼다).

    짝의 `seen_at` 은 **처음 받은 때**다 — 층 2 가 우리 개정 · 별칭 · 다리 사람 선 가운데 이보다 먼저 지금 key 를 얻은 것만 옮긴다(사용자
    결정 12-04 「판이 만들어진 때로 가른다」). 같은 것의 이름 바뀜을 다시 받으면(짝이 가리키던 key 가 이번 key 거나 이번 행의 옛 식별자 —
    A→B→C 의 A 도) 그때를 그대로 두고, 그 옛 key 가 **다른 것**의 이름 바뀜이 되면(다시 쓴 A 가 D 로 바뀜) 그때로 다시 센다. 시각은 문장
    시각(clock_timestamp)이다 — 한 트랜잭션 안에서도 앞뒤가 갈린다.
    ★한 받기 안에서 옛 key 가 같은 받기의 앞 쪽에서 받은 다른 행의 새 key 이면(X → A 를 받은 뒤 A → B 가 온다) 이 짝을 그 짝보다 **먼저**
    둔다 — 그 짝의 처음 받은 때 바로 앞으로 찍는다(사용자 결정 12-05 D1). 반영은 받은 차례로 옮기므로 A → B 가 먼저 돌아야 X 의 것이 A 로
    올 때 원래 A 의 판 · 선에 접히지 않는다. 한 쪽 안의 차례는 `_rename_order` 가 맞춘다(받기는 그 차례로 행마다 옮기고 적용한다).
    ★쪽 경계 꼴 — 옛 key 의 행을 이번 받기의 앞선 트랜잭션(쪽마다 굳히는 받기의 앞 쪽)이 맞춰 ② 로만 남겼으면(`took` — 옛 key → 그 트랜잭션이 굳은
    때 · 굳기 바로 앞의 DB 시각) 그때부터 남의 눈에도 거울의 그 key 가 원래 것을 뜻하지 않는다 — 짝의 처음 받은 때를 그때로 찍고 굳을 때 다시 찍지
    않는다(사용자 결정 12-12 Q3 W3 「반영이 다시 쓴 A 가 거울에 굳은 때를 견주어 그 뒤에 정한 판은 A 에 남긴다」 · 12-13 D-1 — 예전엔 뒤 쪽을 받은
    때로 찍어 두 쪽 사이에 다시 쓴 A 로 정한 판 · 별칭 · 다리 사람 선이 B 로 갔고, 그 뒤 한동안은 그 쪽을 맞춘 때로 찍어 맞춘 뒤 굳기 전에 정한 것이
    A 에 남았다 — 적대 검토 rvpy10 F3). 굳기 바로 앞의 문장과 COMMIT 사이에 정한 것만 A 에 남는다(RVQ3 의 짧은 창과 같은 꼴). 같은 트랜잭션에서
    덮었으면(같은 쪽 · 한 트랜잭션 받기 — 다시 쓴 A 가 아직 남에게 안 보인다) 예전대로 찍는다 — 같은 트랜잭션인지는 시각이 아니라 그 트랜잭션이 맞춘
    key 의 기록으로 가린다(`_wrote` · `_settled_at` — F2). 앞 쪽이 맞춘 것이 원래 것 자신이면(받기 도중 이름이 바뀜 — 키트 알림 글 §5-2 (바)) 봉투로
    못 가려 같은 때로 찍는다 — 그 뒤 정한 것은 남은 산 A 에 남는다.
    ★지금으로 찍은 짝은 그 트랜잭션이 굳기 바로 앞에 한 번 더 찍는다(`_restamp_before_commit` — 그 창에 옛 key 로 확정한 것도 따라간다)."""
    have = {o: (k, at) for o, k, at in (await db.execute(select(
        OntoPreviousKey.old_key, OntoPreviousKey.key, OntoPreviousKey.seen_at).where(
        OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.old_key.in_(fresh)))).all()}
    for old in fresh:
        stamp: Any = func.clock_timestamp()
        fresh_stamp = True
        if got is not None and got.get(old):
            first = (await db.execute(select(func.min(OntoPreviousKey.seen_at)).where(
                OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.key == old,
                OntoPreviousKey.old_key.in_(list(got[old]))))).scalar_one_or_none()
            if first is not None:
                stamp, fresh_stamp = first - timedelta(microseconds=1), False
        if fresh_stamp and took and old in took:
            stamp, fresh_stamp = took[old], False
        was = have.get(old)
        if was is None or not (was[0] == key or was[0] in olds):
            if fresh_stamp:
                _stamped_now(db, type_slug, old)
        if was is None:
            stmt = pg_insert(OntoPreviousKey).values(type_slug=type_slug, old_key=old, key=key, seen_at=stamp)
            await db.execute(stmt.on_conflict_do_update(index_elements=["type_slug", "old_key"],
                                                        set_={"key": key, "seen_at": stmt.excluded.seen_at}))
        elif was[0] == key or was[0] in olds:
            if was[0] != key:         # A→B 를 남긴 뒤 B→C 가 오면 A 도 C 를 가리키게 — 처음 받은 때는 그대로(같은 것이다)
                await db.execute(update(OntoPreviousKey).where(
                    OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.old_key == old).values(key=key))
        else:
            await db.execute(update(OntoPreviousKey).where(
                OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.old_key == old).values(key=key, seen_at=stamp))
    # 사슬 고쳐 쓰기 — 이 객체의 이름 이력 안의 옛 key 짝만(오래 안 받아 허브의 옛 식별자 목록이 잘린 꼴 — 이력 10 개). 예전엔 이번 행의 옛
    # key 를 가리키는 짝을 모두 고쳐, 다른 것이 옛 이름으로 바뀐 짝(X → A)까지 원래 것의 새 key 로 끌고 갔다(사용자 결정 12-05 D1)
    await db.execute(update(OntoPreviousKey).where(
        OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.key.in_(olds),
        OntoPreviousKey.old_key.in_(sorted(history - {key}))).values(key=key))
    # 이름이 갔다가 돌아오면(A→B→A) 돌아온 이름의 짝(A → B — B 는 이번 행의 옛 식별자)은 이제 옛 이름이 아니다 — 걷는다. ★그 짝만이다 —
    # 다른 것이 옛 이름으로 바뀌면(A → B 뒤에 X → A) A → B 는 원래 A 의 이름 바뀜이라 남긴다(층 2 가 원래 A 의 판 · 별칭 · 다리 선을 B 로
    # 옮기는 근거다 — 사용자 결정 12-04 「좁힌다」)
    await db.execute(delete(OntoPreviousKey).where(
        OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.old_key == key,
        or_(OntoPreviousKey.key == key, OntoPreviousKey.key.in_(olds))))


async def _cut_touching(db, type_slug: str, keys: list[str]) -> int:
    """규칙 10 — 그 객체를 끝으로 하는 **허브 선**을 끊는다(지워졌거나 · 합쳐졌거나 · 더 이상 안 보이는 객체).

    허브는 객체를 지우면 그 선을 내보내지 않을 뿐 「끊긴 선」 으로 알려 주지 않는다(합치기도 같다 — 진 쪽의 선은
    이긴 쪽으로 옮겨 새로 오고, 옛 선의 끊김은 안 온다). 받는 쪽이 끊지 않으면 없는 객체에 매달린 선이 남는다.
    """
    cut = 0
    for part in _chunks(sorted(set(keys))):
        res = await db.execute(update(OntoRelation).where(
            OntoRelation.source == SOURCE_HUB, OntoRelation.deleted.is_(False),
            or_(and_(OntoRelation.src_type == type_slug, OntoRelation.src_key.in_(part)),
                and_(OntoRelation.dst_type.in_([type_slug, ""]), OntoRelation.dst_key.in_(part)))
        ).values(deleted=True, synced_at=func.now()))
        cut += int(res.rowcount or 0)
    return cut


def _holds(deleted: bool, hidden: bool, status: str | None, merged: str | None, moved: str | None) -> bool:
    """허브 행이 지금 그 key 를 **가리나** — 산 것(그만 쓰지 않은), 또는 안 보이지 않고 합쳐졌거나 옮겨진 것(층 2 `_reused_live` 와 같은 뜻 ·
    `_masking` 이 쓴다 — `_rekey` 의 ① 은 12-13 부터 다시 아무 행에 선다)."""
    return (not deleted and status != "deprecated") or (deleted and not hidden and bool(merged or moved))


async def _masking(db, type_slug: str, keys: list[str]) -> dict[str, bool]:
    """그 key 들의 거울 허브 행이 지금 그 key 를 **가리나**(`_holds`)."""
    out: dict[str, bool] = {}
    for part in _chunks(sorted(set(keys))):
        for key, deleted, hidden, status, merged, moved in (await db.execute(select(
                OntoObject.key, OntoObject.deleted, OntoObject.hidden, OntoObject.status, OntoObject.merged_into,
                OntoObject.moved_to).where(OntoObject.type_slug == type_slug, OntoObject.key.in_(part),
                                           OntoObject.source == SOURCE_HUB))).all():
            out[key] = _holds(deleted, hidden, status, merged, moved)
    return out


def _rename_order(rows: list[dict]) -> list[dict]:
    """한 쪽 안의 이름 바뀜 차례 — 옛 식별자가 같은 쪽의 다른 행의 key 인 행을 **먼저**(X → A 와 A → B 가 함께 오면 A → B 를 먼저 — 허브에서
    먼저 일어난 일이다. 사용자 결정 12-05 D1). 그래야 원래 A 의 행이 B 로 옮겨진 뒤 X 의 행이 A 로 오고, 짝 A → B 가 X → A 보다 먼저 적혀
    반영이 받은 차례로 옮긴다. 서로를 가리키는 꼴(이름 맞바꿈)은 그 행들을 온 차례대로 둔다(봉투로는 못 가른다 — 키트 알림 글)."""
    named = [(i, str(r.get("key") or ""), _old_keys(r)) for i, r in enumerate(rows)]
    owner = {k: i for i, k, olds in named if k and olds}
    after: dict[int, set[int]] = {i: set() for i, _, _ in named}      # i 는 after[i] 의 행들보다 먼저
    for i, k, olds in named:
        for o in olds:
            j = owner.get(o)
            if j is not None and j != i:
                after[i].add(j)
    need = {i: sum(1 for j in after if i in after[j]) for i in after}  # 먼저 와야 할 행 수
    out: list[int] = []
    ready = [i for i in sorted(after) if need[i] == 0]
    while ready:
        i = ready.pop(0)
        out.append(i)
        for j in sorted(after[i]):
            need[j] -= 1
            if need[j] == 0:
                ready.append(j)
        ready.sort()
    out += [i for i in sorted(after) if i not in out]                  # 맞바꿈 고리 — 온 차례대로
    return [rows[i] for i in out]


def _fold(rows: list[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """같은 key 가 한 쪽 안에 두 번 오면 **나중 것이 이긴다**(그것이 더 새것이다).

    Postgres 는 한 `INSERT … ON CONFLICT DO UPDATE` 문장에서 같은 행을 두 번 못 고친다(실측:
    `CardinalityViolationError`) — 접지 않으면 트랜잭션이 통째로 깨져 그 쪽의 멀쩡한 행까지 안 들어간다.
    """
    out: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        key = str(row.get("key") or "")
        if key:
            out[key] = row
    return out


async def save_rows(db, type_slug: str, rows: list[dict], *, got: Mapping[str, list[str]] | None = None) -> dict:
    """객체 한 쪽을 사본에 맞춘다(§5.4). 규칙 3 · 4 · 5 · 6 · 8 · 10 이 여기 산다.

    `got` — 이번 받기에서 이 행들 **앞까지** 받은 key → 그 행의 옛 식별자(`_pull_type` 이 넘긴다 — 규칙 5 의 남기는 조건 ② · 짝의 차례). 받기는
    옛 식별자를 단 행을 한 줄씩 넘겨 같은 쪽의 앞 행도 여기에 든다(`_save_in_order`). 안 넘기면 그 둘은 보지 않는다.
    답의 `edges_again` 은 셈이 아니라 표시다 — ② 로만 남긴 행이 있었다(부르는 쪽이 선을 처음부터 받는다)."""
    done = {"rows": len(rows), "deleted": sum(1 for r in rows if r.get("deleted")),
            "hidden": sum(1 for r in rows if r.get("hidden")), "renamed": 0, "rekey_kept": 0, "revived": 0, "cut": 0,
            "edges_again": False}
    if not rows:
        return done
    # 규칙 5 — 바뀐 식별자를 **먼저** 옮긴다. 그래야 아래 upsert 가 「새로 만들기」 가 아니라 「고침」 이 된다. 옛 key 로 가진 행이 다른
    # 객체로 보이면 옮기지 않고 남긴다(`_rekey` 의 세 조건) — 그때 새 key 는 아래에서 새 행으로 들어간다. `renamed` 는 옮긴 행만 센다
    for row in _rename_order(rows):
        olds = _old_keys(row)
        if olds and row.get("key"):
            moved, kept, taken = await _rekey(db, type_slug, str(row["key"]), olds, got=got, at=row.get("updated_at"))
            done["renamed"] += moved
            done["rekey_kept"] += kept
            done["edges_again"] = done["edges_again"] or taken > 0

    shown = [r for r in rows if r.get("key") and not r.get("hidden")]
    alive = _fold([r for r in shown if not r.get("deleted")])
    dead = _fold([r for r in shown if r.get("deleted")])
    if alive:
        # 규칙 8 — 비활성이던 (타입, key) 가 다시 왔다. 그 선은 바뀐 것이 아니라 증분으로 다시 오지 않으므로
        #   부르는 쪽이 선을 처음부터 다시 받는다.
        done["revived"] = int((await db.execute(select(func.count()).select_from(OntoObject).where(
            OntoObject.type_slug == type_slug, OntoObject.key.in_(list(alive)),
            OntoObject.deleted.is_(True)))).scalar_one())
    now = datetime.now(timezone.utc)
    # 허브 행의 `keyed_at` — 이 행이 그 key 를 **가리기 시작한 때**(산 것 · 합쳐진 것 · 옮겨진 것 — 층 2 `_reused_live` 와 같은 뜻). 새로
    # 들어올 때 · 가리지 않던 처지(지움 · 안 보임 · 그만 씀)에서 가리는 처지로 돌아올 때 지금을 찍고, 그대로 가리는 동안은 두고, 이름 바뀜으로
    # 옮겨 오면 `_rekey` 가 찍는다. 층 2 자동 잇기가 「다시 쓴 옛 이름이 나타나기 전에 이은 기계 선」 을 가른다(사용자 결정 12-09 D4 테두리 —
    # 다시 쓴 A 를 받은 때와 이은 때를 견준다). 예전 행은 비어 있다(층 2 는 그때 받은 때 `synced_at` 으로 본다)
    masked_before = await _masking(db, type_slug, [*alive, *dead])

    def values(key: str, row: Mapping[str, Any]) -> dict[str, Any]:
        return {"type_slug": type_slug, "key": key, "label": str(row.get("label") or ""),
                "status": str(row.get("status") or "active"),
                # 규칙 6 — **모르는 칸도 그대로 담는다**(층 2 가 무시한다). 참조 칸의 값은 상대의 key 다 — 풀지 않는다.
                "properties": row.get("properties") or {},
                "deleted": bool(row.get("deleted")), "hidden": False,
                "merged_into": row.get("merged_into"), "moved_to": None, "source": SOURCE_HUB,
                # 처음 들어가는 행은 허브가 준 옛 식별자를 지닌다(가진 행은 `_rekey` 가 더해 두었다 — 아래 upsert 는 이 칸을 고치지 않는다)
                "previous_keys": _old_keys(row) or None,
                "updated_at": row.get("updated_at"), "synced_at": now}

    if alive:
        # 규칙 6 — 살아 있는 행은 칸을 **통째로** 바꾼다. 기존 칸에 합치면 허브에서 비운 칸이 안 지워진다.
        stmt = pg_insert(OntoObject).values([values(k, r) for k, r in alive.items()])
        await db.execute(stmt.on_conflict_do_update(
            constraint="uq_onto_objects_type_key",
            set_={c: stmt.excluded[c] for c in ("label", "status", "properties", "deleted", "hidden",
                                                  "merged_into", "moved_to", "source", "updated_at", "synced_at")}))
    if dead:
        # 규칙 4 — 지운 행은 칸이 빈 채로 온다. **가진 칸은 두고**(이미 쓴 기록이 그 값을 보인다) 비활성 + merged_into.
        #   가진 적 없으면 비활성 행으로 만든다(merged_into 를 남기려고).
        stmt = pg_insert(OntoObject).values([values(k, r) for k, r in dead.items()])
        await db.execute(stmt.on_conflict_do_update(
            constraint="uq_onto_objects_type_key",
            set_={c: stmt.excluded[c] for c in ("label", "status", "deleted", "hidden",
                                                  "merged_into", "source", "updated_at", "synced_at")}))
    start = [k for k, r in alive.items() if str(r.get("status") or "active") != "deprecated" and not masked_before.get(k)]
    start += [k for k, r in dead.items() if r.get("merged_into") and not masked_before.get(k)]
    for part in _chunks(sorted(start)):
        await db.execute(update(OntoObject).where(
            OntoObject.type_slug == type_slug, OntoObject.key.in_(part), OntoObject.source == SOURCE_HUB
        ).values(keyed_at=func.clock_timestamp()))
    hidden = [r for r in rows if r.get("key") and r.get("hidden")]
    for row in hidden:
        # 규칙 4 — hidden 은 지운 것이 아니라 이 토큰으로 더 이상 안 보이는 것(소유 부서가 옮겨 감). 이름 · 칸은
        #   오지 않으므로(오는 이름은 식별자다) 가진 것을 그대로 두고 비활성만 한다. **없던 것은 만들지 않는다.**
        await db.execute(update(OntoObject).where(
            OntoObject.type_slug == type_slug, OntoObject.key == str(row["key"])
        ).values(deleted=True, hidden=True, updated_at=row.get("updated_at"), synced_at=now))
    # 규칙 10 — 사라진 것(지움 · 합침 · 안 보임 — hidden 도 deleted 로 온다)을 끝으로 하는 허브 선을 끊는다.
    done["cut"] = await _cut_touching(db, type_slug, [str(r["key"]) for r in rows if r.get("key") and r.get("deleted")])
    _wrote(db, type_slug, [str(r["key"]) for r in rows if r.get("key")])      # 이 트랜잭션이 맞춘 key — 굳을 때 받기의 기록으로(D-1)
    return done


# ── 선 ─────────────────────────────────────────────────────────────────────

async def save_relations(db, type_slug: str, rows: list[dict]) -> dict:
    """그 타입에서 출발하는 선 한 쪽을 사본에 맞춘다(§5.4 선). 규칙 10 · 15.

    선의 키는 **다섯 칸**(출발 타입 · 출발 · 관계 · 도착 · 도착 타입)이다 — key 는 타입 안에서만 하나라, 끝이
    인터페이스인 관계는 같은 도착 key 가 두 타입에 있다(규칙 15).
    """
    done = {"rows": len(rows), "deleted": sum(1 for r in rows if r.get("deleted")), "skipped_gone": 0}
    if not rows:
        return done
    folded: dict[tuple[str, str, str, str], Mapping[str, Any]] = {}
    for row in rows:
        src, rel, dst = row.get("src"), row.get("relation"), row.get("dst")
        if not src or not rel or not dst:
            continue
        folded[(str(src), str(rel), str(dst), str(row.get("dst_type") or ""))] = row
    # 규칙 10 — 도착 객체가 이쪽에서 비활성이면 넣지 않는다(허브는 출발이 지워진 선만 거르고 도착이 지워진 선은 보낸다).
    wanted: dict[str, set[str]] = {}
    for (_s, _r, dst, dst_type), row in folded.items():
        if dst_type and not row.get("deleted"):
            wanted.setdefault(dst_type, set()).add(dst)
    gone: set[tuple[str, str]] = set()
    for dst_type, keys in wanted.items():
        for part in _chunks(sorted(keys)):
            found = (await db.execute(select(OntoObject.key).where(
                OntoObject.type_slug == dst_type, OntoObject.key.in_(part),
                OntoObject.deleted.is_(True)))).scalars().all()
            gone.update((dst_type, k) for k in found)
    now = datetime.now(timezone.utc)
    payload: list[dict[str, Any]] = []
    for (src, rel, dst, dst_type), row in folded.items():
        if row.get("deleted") or (dst_type, dst) in gone:
            # 끊는다 — 이 다섯 칸의 허브 선(도착 타입이 빈 옛 줄도 같은 선으로 본다)
            await db.execute(update(OntoRelation).where(
                OntoRelation.source == SOURCE_HUB, OntoRelation.relation == rel,
                OntoRelation.src_type == type_slug, OntoRelation.src_key == src,
                OntoRelation.dst_key == dst, OntoRelation.dst_type.in_([dst_type, ""])
            ).values(deleted=True, synced_at=now))
            if not row.get("deleted"):
                done["skipped_gone"] += 1
            continue
        payload.append({"relation": rel, "src_type": type_slug, "src_key": src,
                        "dst_type": dst_type, "dst_key": dst,
                        "properties": row.get("properties") or {},
                        "evidence_note": row.get("evidence_note"), "updated_at": row.get("updated_at"),
                        "deleted": False, "source": SOURCE_HUB, "synced_at": now})
    if payload:
        stmt = pg_insert(OntoRelation).values(payload)
        await db.execute(stmt.on_conflict_do_update(
            constraint="uq_onto_relations_edge",
            set_={c: stmt.excluded[c] for c in ("properties", "evidence_note", "updated_at",
                                                  "deleted", "source", "synced_at")}))
    return done


# ── 처음부터 받았을 때 — 부재 대조(규칙 7) ─────────────────────────────────

def _too_many(gone: int, held: int) -> bool:
    """한 번에 너무 많이 안 왔나 — 비율은 GONE_FLOOR 위에서만 보지만, 가진 것이 **전부** 안 왔으면 작은 표여도 멈춘다(키트 11-27 —
    예전에는 10건 이하인 표가 빈 응답 한 번에 전부 비활성이 됐다)."""
    if gone <= 0:
        return False
    if gone >= held:
        return True
    return gone > GONE_FLOOR and gone > GONE_LIMIT * held


# ── 다른 타입으로 옮긴 타입(키트 11-28 · 규칙 17) ─────────────────────────────

def _moved_types(catalog: Mapping[str, Any]) -> dict[str, tuple[str, str]]:
    """카탈로그에서 다른 타입으로 옮긴 타입 — slug → (moved_to 또는 "", moved_at). 이 칸이 없는 허브(그 판 전)면 빈 사전."""
    return {str(one["slug"]): (str(one.get("moved_to") or ""), str(one["moved_at"]))
            for one in catalog.get("types") or [] if one.get("slug") and one.get("moved_at")}


def _before(at: Any, moved_at: str) -> bool:
    """이 행의 시각(허브 updated_at)이 옮긴 때와 같거나 앞인가 — 시각을 못 읽으면 앞으로 본다(키트 before 와 같다)."""
    if not at:
        return True
    try:
        return (datetime.fromisoformat(str(at).replace("Z", "+00:00"))
                <= datetime.fromisoformat(moved_at.replace("Z", "+00:00")))
    except (TypeError, ValueError):
        return str(at) <= moved_at


async def _waiting_keys(db, type_slug: str, moved_at: str) -> set[str]:
    """옮긴 타입에서 아직 옮겨 놓지 못한 허브 행(활성이고 옮긴 때 앞) — 정리(부재 대조)에서 뺀다."""
    if not moved_at:
        return set()
    rows = (await db.execute(select(OntoObject.key, OntoObject.updated_at).where(
        OntoObject.type_slug == type_slug, OntoObject.source == SOURCE_HUB, OntoObject.deleted.is_(False)))).all()
    return {str(k) for k, at in rows if _before(at, moved_at)}


async def _relocate_relations(db, type_slug: str, moved_to: str, keys: list[str]) -> None:
    """옮긴 행의 **허브** 선을 간 곳으로 — 나가는 선은 출발 타입을, 들어오는 선은 도착 타입을 moved_to 로. 허브는 이 선들을 다시
    보내지 않는다(선은 그대로고 끝 객체의 타입만 바뀌었다). 같은 선(다섯 칸)이 이미 있으면 하나로 둔다. 우리 선(사람이 이은 것)은
    옮기지 않는다 — 사용자 결정 11-30 「합침과 같게 — 알리고 사람이 옮긴다」(층 2 가 알린다)."""
    if not keys:
        return
    now = datetime.now(timezone.utc)
    for part in _chunks(keys):
        for side in ("src", "dst"):
            col_type, col_key = ((OntoRelation.src_type, OntoRelation.src_key) if side == "src"
                                 else (OntoRelation.dst_type, OntoRelation.dst_key))
            types = [type_slug] if side == "src" else [type_slug, ""]
            rows = (await db.execute(select(OntoRelation).where(
                OntoRelation.source == SOURCE_HUB, col_type.in_(types), col_key.in_(part),
                OntoRelation.deleted.is_(False)))).scalars().all()
            for r in rows:
                want = {"relation": r.relation, "src_type": moved_to if side == "src" else r.src_type,
                        "src_key": r.src_key, "dst_type": moved_to if side == "dst" else r.dst_type, "dst_key": r.dst_key}
                there = (await db.execute(select(OntoRelation).where(
                    *(getattr(OntoRelation, c) == v for c, v in want.items())))).scalar_one_or_none()
                if there is None:
                    setattr(r, f"{side}_type", moved_to)
                    r.synced_at = now
                else:
                    if there.source == SOURCE_HUB and there.deleted:
                        there.deleted, there.synced_at = False, now
                    r.deleted, r.synced_at = True, now
            await db.flush()


async def _settle_moved(db, type_slug: str, moved_to: str, moved_at: str) -> tuple[int, int]:
    """허브가 이 타입의 객체를 **다른 타입으로 옮겼다**(카탈로그의 moved_at) — (옮겨 놓은 수, 아직 못 옮긴 수). 규칙 17 · §5.4-7.

    옮긴 때 앞의 활성 행만 본다(그 뒤의 것은 이 타입에 새로 생긴 것이다). moved_to 가 있으면 그 타입에 **같은 key 가 온 것만**
    비활성(지우지 않음 · `moved_to` 에 간 곳)으로 두고 그 허브 선을 간 곳으로 옮긴다. 아직 안 온 것은 그대로 두고 알린다(간 곳을 안
    받거나 받기가 실패했다). moved_to 가 비었으면 공개하지 않은 타입으로 옮긴 것 — hidden 처럼 비활성으로 두고 선을 끊는다.
    몇 번 불러도 같다(이미 옮겨 놓은 행은 비활성이라 다시 안 본다)."""
    due = sorted(await _waiting_keys(db, type_slug, moved_at))
    if not due:
        return 0, 0
    if moved_to:
        there: set[str] = set()
        for part in _chunks(due):
            there.update(str(k) for k in (await db.execute(select(OntoObject.key).where(
                OntoObject.type_slug == moved_to, OntoObject.key.in_(part),
                OntoObject.source == SOURCE_HUB))).scalars())
        done = [k for k in due if k in there]
    else:
        done = due
    now = datetime.now(timezone.utc)
    for part in _chunks(done):
        await db.execute(update(OntoObject).where(
            OntoObject.type_slug == type_slug, OntoObject.key.in_(part), OntoObject.source == SOURCE_HUB
        ).values(deleted=True, moved_to=moved_to or None, hidden=not moved_to, synced_at=now))
    if moved_to:
        await _relocate_relations(db, type_slug, moved_to, done)
    else:
        await _cut_touching(db, type_slug, done)
    return len(done), len(due) - len(done)


def _alive_wins(items: list[dict], seen: set[str]) -> list[dict]:
    """한 번 받기 안에서 **같은 key 의 산 행이 이긴다**(키트 11-28 · §5.4-5) — 그 key 의 무덤은 버린다.

    한 흐름에 같은 key 가 둘 오면 서로 다른 객체다 — 지웠다 같은 key 로 다시 만들었거나, 다른 타입에서 옮겨 와 같은 key 의 객체로
    병합됐다(진 쪽의 무덤은 `merged_into` 가 제 key 다). 이미 이 받기에서 산 채로 왔거나(`seen`) 이 쪽에 산 채로 있으면 무덤을
    버리고, 제 key 로 합쳐졌다는 무덤도 버린다. 무덤을 뒤에 적용하면 산 행을 비활성으로 만든다."""
    here = {str(one.get("key")) for one in items if one.get("key") and not one.get("deleted")}
    return [one for one in items
            if not (one.get("deleted") and (str(one.get("key")) in seen or str(one.get("key")) in here
                                            or (one.get("merged_into") and one.get("merged_into") == one.get("key"))))]


async def _prune_rows(db, type_slug: str, seen: set[str], *, allow_shrink: bool,
                      moved_at: str = "") -> tuple[int, int]:
    """처음부터 받았으면 **이번에 안 온 허브 객체를 비활성으로** — (정리한 수, 멈춘 수).

    `since` 없이 받으면 지워진 것은 오지 않는다 — 부재로만 안다. 마지막 쪽까지 받은 뒤에만 부른다(중간에 대조하면
    아직 안 받은 것이 지워진다). **먼저 비우지 않는다** — 받다가 끊기면 아직 안 받은 것까지 사라진다.
    """
    held = set((await db.execute(select(OntoObject.key).where(
        OntoObject.type_slug == type_slug, OntoObject.source == SOURCE_HUB,
        OntoObject.deleted.is_(False)))).scalars().all())
    # 규칙 17 — 옮긴 타입이면 옮긴 때 앞의 행은 안 온 것이 아니라 옮겨 간 것이다(옮겨 놓지 못한 것도 지우지 않고 남긴다)
    held -= await _waiting_keys(db, type_slug, moved_at)
    gone = sorted(held - seen)
    if _too_many(len(gone), len(held)) and not allow_shrink:
        return 0, len(gone)       # 안전장치 — 토큰의 부서 · 공개 범위가 바뀐 날 전부를 비활성으로 만들지 않는다
    for part in _chunks(gone):
        await db.execute(update(OntoObject).where(
            OntoObject.type_slug == type_slug, OntoObject.key.in_(part),
            OntoObject.source == SOURCE_HUB).values(deleted=True, synced_at=func.now()))
    await _cut_touching(db, type_slug, gone)
    return len(gone), 0


async def _prune_relations(db, type_slug: str, seen: set[tuple[str, str, str, str]], *,
                           allow_shrink: bool, moved_at: str = "") -> tuple[int, int]:
    """선도 같다 — 처음부터 받았으면 이번에 안 온 허브 선을 끊는다. (끊은 수, 멈춘 수). 옮긴 때 앞의 행에서 나가는 선은 대조하지 않는다."""
    waiting = await _waiting_keys(db, type_slug, moved_at)
    held = {(r.src_key, r.relation, r.dst_key, r.dst_type): r.id for r in (await db.execute(
        select(OntoRelation).where(OntoRelation.src_type == type_slug, OntoRelation.source == SOURCE_HUB,
                                   OntoRelation.deleted.is_(False)))).scalars().all() if r.src_key not in waiting}
    gone = [rid for edge, rid in held.items() if edge not in seen]
    if _too_many(len(gone), len(held)) and not allow_shrink:
        return 0, len(gone)
    for part in _chunks(gone):
        await db.execute(update(OntoRelation).where(OntoRelation.id.in_(part)).values(
            deleted=True, synced_at=func.now()))
    return len(gone), 0


# ── 흐름 ───────────────────────────────────────────────────────────────────

async def _save_in_order(db, type_slug: str, items: list[dict], got: dict[str, list[str]]) -> dict:
    """한 쪽을 **행마다 옮기기 → 적용** 차례로 맞춘다 — 쪽 안의 차례는 `_rename_order`(D1) 그대로이고, 맞춘 행은 곧바로 「이번 받기에서
    받았다」(`got` — 규칙 5 의 조건 ②)에 든다(사용자 결정 12-12 Q5 「같은 쪽의 앞 행도 「이번 받기에서 받았다」(②)에 넣고, 쪽 안의 차례는
    _rename_order(D1) 그대로 둔다(StepForge 와 같은 차례 · 같은 쪽 둘째 꼴의 선은 ㉢ 가 맞춘다)」). 예전엔 쪽 하나의 옮기기를 모두 먼저 하고
    적용해(같은 쪽의 행은 ② 가 아니었다) 한 쪽에 온 임시 key 맞바꿈 · 다시 쓴 A 의 고침 · 되살림이 뒤 행의 옮기기에 끌려갔다(StepForge 반례
    SF-1a · 1b · 1c — 유령 · 선 뒤바뀜 · 결과 ok · 처음부터 받기만 고쳤다). 같은 쪽에 [다시 쓴 A, B(옛 A)] 가 오면 이제 A 행을 남기고 B 를 새로
    넣으며 선은 그 받기가 처음부터 받아 맞춘다. 옛 식별자가 없는 행끼리는 차례가 결과를 바꾸지 않으므로 다음 옛 식별자 행 앞까지 모아 한 번에
    맞춘다(문장 수 — 이름 바뀜이 없는 쪽은 예전처럼 한 번이다)."""
    done = {"rows": len(items), "deleted": 0, "hidden": 0, "renamed": 0, "rekey_kept": 0, "revived": 0, "cut": 0,
            "edges_again": False}
    plain: list[dict] = []

    async def apply(part: list[dict]) -> None:
        if not part:
            return
        one = await save_rows(db, type_slug, part, got=got)
        for k in ("deleted", "hidden", "renamed", "rekey_kept", "revived", "cut"):
            done[k] += one[k]
        done["edges_again"] = done["edges_again"] or one["edges_again"]
        got.update({str(r["key"]): _old_keys(r) for r in part if r.get("key")})

    for row in _rename_order(items):
        if row.get("key") and _old_keys(row):
            await apply(plain)
            plain = []
            await apply([row])
        else:
            plain.append(row)
    await apply(plain)
    return done


async def _pull_type(db, client: SpCoreClient, type_slug: str, since: str, *,
                     allow_shrink: bool, moved: tuple[str, str] | None = None) -> tuple[dict[str, int], str | None, bool]:
    """한 타입의 객체. 처음부터 받았으면 끝까지 받은 뒤 안 온 것을 비활성으로 둔다. → (건수, 마지막 as_of, 선을 처음부터 받을 까닭 — 옛 key
    를 이번 받기에서 받은 다른 객체가 써서 그 key 의 행을 ② 로만 남겼나).

    `moved` — 카탈로그가 이 타입을 다른 타입으로 옮겼다고 하면 (moved_to, moved_at). 받은 뒤 그때 앞의 행을 옮겨 놓고(규칙 17),
    정리는 그 뒤에 생긴 행만 대조한다. 간 곳을 **먼저** 받아야 옮겨 놓을 수 있다 — sync_all 이 그 차례로 부른다."""
    counts = _new_counts()
    seen: set[str] = set()
    got: dict[str, list[str]] = {}   # 이번 받기에서 받은 key(산 것 · 지워진 표시 · hidden 모두) → 그 행의 옛 식별자 — 규칙 5 의 조건 ② · 짝의 차례
    begun = 0
    again = False                     # ② 로만 남긴 행이 있었다 — 이번 실행은 선을 처음부터 받는다
    last: dict[str, Any] = {}
    _new_receive(db)                  # 굳은 트랜잭션의 기록(D-1)도 「이번 받기」 와 같은 자리에서 연다
    async for body in _pages(client, f"/core/{type_slug}", since, counts, type_slug):
        if counts["restarted"] + counts["reset"] != begun:
            # 커서를 못 읽었거나 reset 이 와서 첫 쪽부터 다시 받는다 — 「이번 받기」 는 다시 시작한 데서부터다. 그 앞에 받은 것이 그 사이
            # 이름이 바뀌어 새 key 로 다시 오면 옮겨야 한다(남기면 같은 것이 둘이 된다). 산 채로 받은 key(seen)도 비운다 — 그 사이 지워진 것의
            # 무덤을 `_alive_wins` 가 버리거나 처음부터 받기의 부재 대조가 그것을 받은 것으로 보면 산 채로 남는다(키트 글 §5.3 「비워도, 그대로
            # 둬도 결과가 같다」 · 참조 구현은 틀렸다 — StepForge 는 비운다 · 사용자 결정 12-05 O1)
            got.clear()
            seen.clear()
            _new_receive(db)
            begun = counts["restarted"] + counts["reset"]
        items = _alive_wins(body.get("items") or [], seen)
        done = await _save_in_order(db, type_slug, items, got)
        if done["revived"] or done["edges_again"]:
            # §5.4-5 — 되살아난 객체의 선은 증분으로 다시 오지 않는다 — 모든 선 흐름의 기준 시각을 **지금** 비운다. 이번 실행은 `revived` 로
            # 처음부터 받고, 부르는 쪽이 쪽마다 커밋하다(plm_sync) 받기가 멈춰도 다음 실행이 선을 처음부터 받는다(되살린 쪽만 굳고 빠지지 않게).
            # ② 로만 남긴 행도 같다 — 그 행에 매달린 원래 객체의 선은 그 객체가 key 만 바꿔 증분으로 다시 오지 않는다(사용자 결정 12-05
            # 「② 로만 남기면 선을 처음부터」)
            await db.execute(update(OntoSyncState).values(relations_as_of=None))
            again = again or done["edges_again"]
        for k in ("renamed", "rekey_kept", "revived", "cut"):
            counts[k] += done[k]
        counts["rows"] += len(items)
        counts["deleted"] += done["deleted"]
        seen.update(str(r["key"]) for r in items if r.get("key") and not r.get("deleted"))
        last = body
    if moved is not None:
        counts["moved"], counts["moved_waiting"] = await _settle_moved(db, type_slug, *moved)
    if counts["full"]:
        counts["gone"], counts["held_back"] = await _prune_rows(db, type_slug, seen, allow_shrink=allow_shrink,
                                                                moved_at=moved[1] if moved else "")
    # 규칙 1 · 2 — **끝까지 받았을 때만** 서버가 준 as_of 를 글자 그대로 둔다(`next` 가 있으면 as_of 는 null 이다).
    return counts, (str(last["as_of"]) if last.get("as_of") else None), again


async def _pull_relations(db, client: SpCoreClient, type_slug: str, since: str, *,
                          allow_shrink: bool, moved_at: str = "") -> tuple[dict[str, int], str | None]:
    """그 타입에서 출발하는 선 — 객체와 **같은 규칙**. 기준 시각은 따로 둔다."""
    counts = _new_counts()
    seen: set[tuple[str, str, str, str]] = set()
    last: dict[str, Any] = {}
    async for body in _pages(client, f"/core/{type_slug}/relations", since, counts, f"{type_slug} 관계"):
        items = body.get("items") or []
        done = await save_relations(db, type_slug, items)
        counts["rows"] += len(items)
        counts["deleted"] += done["deleted"]
        counts["skipped_gone"] += done["skipped_gone"]
        seen.update((str(r.get("src")), str(r.get("relation")), str(r.get("dst")), str(r.get("dst_type") or ""))
                    for r in items if not r.get("deleted"))
        last = body
    if counts["full"]:
        counts["gone"], counts["held_back"] = await _prune_relations(db, type_slug, seen, allow_shrink=allow_shrink,
                                                                     moved_at=moved_at)
    return counts, (str(last["as_of"]) if last.get("as_of") else None)


# ── 카탈로그(규칙 12) ──────────────────────────────────────────────────────

def _diff_catalog(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    """두 카탈로그의 차이 — 타입 · 칸 · 관계. 표시 문구(이름 · 설명)는 보지 않는다."""
    old = {one["slug"]: one for one in before.get("types") or [] if one.get("slug")}
    new = {one["slug"]: one for one in after.get("types") or [] if one.get("slug")}
    out = [f"+ 타입 {slug}" for slug in sorted(set(new) - set(old))]
    out += [f"- 타입 {slug}(더 이상 공개되지 않음)" for slug in sorted(set(old) - set(new))]
    for slug in sorted(set(new) & set(old)):
        a = {one.get("key"): one for one in old[slug].get("properties") or []}
        b = {one.get("key"): one for one in new[slug].get("properties") or []}
        out += [f"+ {slug}.{key}({b[key].get('data_type')})" for key in sorted(set(b) - set(a), key=str)]
        out += [f"- {slug}.{key}" for key in sorted(set(a) - set(b), key=str)]
        for key in sorted(set(a) & set(b), key=str):
            changed = [n for n in ("data_type", "multi", "ref_type_slug", "enum_options", "unit")
                       if a[key].get(n) != b[key].get(n)]
            if changed:
                out.append(f"~ {slug}.{key}: {', '.join(changed)} 바뀜")
        was, now = set(old[slug].get("relations") or []), set(new[slug].get("relations") or [])
        out += [f"+ {slug} 관계 {one}" for one in sorted(now - was)]
        out += [f"- {slug} 관계 {one}" for one in sorted(was - now)]
    for slug in sorted(new):
        at = new[slug].get("moved_at")
        if at and at != (old.get(slug) or {}).get("moved_at"):
            out.append(f"> 타입 {slug} 의 객체를 {new[slug].get('moved_to') or '공개하지 않은 타입'}(으)로 옮김({at})")
    return out


async def _mirror_definitions(db, catalog: Mapping[str, Any], revision: str) -> None:
    """받은 정의를 `onto_types` · `onto_relation_types`(source=hub)에 둔다 — 화면이 이 정의로 타입 · 칸 · 관계를 그린다.

    지금 카탈로그에 없는 허브 정의는 지운다(정의는 데이터가 아니다 — 그 타입의 객체는 사본에 그대로 남는다).
    관계 종류의 방향 · 전이 · 순환 금지 · 카디널리티는 코어 API 가 싣지 않는다 — 기본값으로 둔다(지어내지 않는다).
    """
    types = [t for t in (catalog.get("types") or []) if t.get("slug")]
    now = datetime.now(timezone.utc)
    if types:
        stmt = pg_insert(OntoType).values([{
            "slug": str(t["slug"]), "label": str(t.get("label") or ""), "description": str(t.get("description") or ""),
            "properties": t.get("properties") or [], "relations": t.get("relations") or [],
            "source": SOURCE_HUB, "catalog_revision": revision, "updated_at": now} for t in types])
        await db.execute(stmt.on_conflict_do_update(
            constraint="uq_onto_types_slug",
            set_={c: stmt.excluded[c] for c in ("label", "description", "properties", "relations",
                                                  "source", "catalog_revision", "updated_at")},
            where=OntoType.source == SOURCE_HUB))
    await db.execute(OntoType.__table__.delete().where(
        OntoType.source == SOURCE_HUB, OntoType.slug.not_in([str(t["slug"]) for t in types] or [""])))
    kinds: dict[str, Mapping[str, Any]] = {}
    for t in types:
        for kind in t.get("relation_kinds") or []:
            if kind.get("slug"):
                kinds[str(kind["slug"])] = kind
    if kinds:
        stmt = pg_insert(OntoRelationType).values([{
            "slug": slug, "label": str(k.get("label") or ""), "src": k.get("src") or [], "dst": k.get("dst") or [],
            "source": SOURCE_HUB, "catalog_revision": revision, "updated_at": now} for slug, k in kinds.items()])
        await db.execute(stmt.on_conflict_do_update(
            constraint="uq_onto_relation_types_slug",
            set_={c: stmt.excluded[c] for c in ("label", "src", "dst", "source", "catalog_revision", "updated_at")},
            where=OntoRelationType.source == SOURCE_HUB))
    await db.execute(OntoRelationType.__table__.delete().where(
        OntoRelationType.source == SOURCE_HUB, OntoRelationType.slug.not_in(list(kinds) or [""])))


_KIT_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")    # 키트 판의 꼴(날짜) — 그 밖의 값은 견주지 않는다


def _kit_notice(catalog: Mapping[str, Any]) -> str | None:
    """허브가 나눠 주는 연동 키트(카탈로그의 `kit_version` — 날짜)가 우리가 받은 판(`KIT_VERSION`)보다 새것이면 실행 알림 한 줄 — 같거나
    옛 판, 또는 그 칸이 없는 옛 허브(SP 0.4.113 까지)면 None. 판은 날짜(`YYYY-MM-DD`)라 글자로 견준다. 받기는 막지 않는다(키트
    2026-12-06 — 지시서 §5.2 · UPGRADE.md 「2026-11-28 판에서 올릴 때」 B 의 「다음 판부터 알림을 받으려면」).
    ★앞뒤 공백을 떼고 날짜 꼴일 때만 견준다 — 허브는 키트 판을 못 읽으면 "unknown" 을 내는데(SP `coreapi/services.kit_version`) 글자로는
    어느 날짜보다 커서 키트 참조 구현(`kit_notice`)처럼 견주면 거짓 「새 판」 알림이 선다. 날짜 꼴이 아니면 알리지 않는다(사용자 결정 12-12
    Q4 — StepForge 와 같다 · 참조 구현의 같은 꼴은 키트 알림 글 §10 에 청으로)."""
    theirs = str(catalog.get("kit_version") or "").strip()
    if not _KIT_DATE.fullmatch(theirs) or theirs <= KIT_VERSION:
        return None
    return (f"허브가 나눠 주는 연동 키트는 {theirs} 판입니다(DynaForge 받는 쪽은 {KIT_VERSION}) — 담당자에게 알려 새 연동 키트를 받아 "
            f"UPGRADE.md 의 「{KIT_VERSION} 판에서 올릴 때」 절대로 받는 쪽을 맞추게 하십시오. 이번 받기는 그대로 합니다.")


async def _remember_catalog(db, catalog: Mapping[str, Any]) -> list[str]:
    """카탈로그를 남기고 — 정의 판이 바뀌었으면 **무엇이 달라졌나**를 돌려준다(처음이면 빈 목록)."""
    revision = str(catalog.get("revision") or "")
    prev = (await db.execute(select(OntoCatalog).order_by(OntoCatalog.id.desc()).limit(1))).scalar_one_or_none()
    lines: list[str] = []
    if prev is None or prev.revision != revision:
        if prev is not None:
            lines.append(f"정의 판이 바뀌었습니다: {prev.revision} → {revision}")
            lines.extend(_diff_catalog(prev.body or {}, catalog))
        db.add(OntoCatalog(revision=revision, body=dict(catalog)))
        await db.flush()
    await _mirror_definitions(db, catalog, revision)
    return lines


async def _state(db, type_slug: str) -> OntoSyncState:
    row = await db.get(OntoSyncState, type_slug)
    if row is None:
        row = OntoSyncState(type_slug=type_slug)
        db.add(row)
        await db.flush()
    return row


def _held_problem(label: str, counts: Mapping[str, int]) -> str:
    return (f"{label}: 처음부터 받았는데 가진 것 중 {counts['held_back']}건이 안 와서(절반이 넘거나 전부) 정리하지 않았습니다 — "
            "토큰의 부서 · 공개 범위를 허브에 확인하고, 정말 줄어든 것이면 「강제 정리」 로 한 번 더 받으십시오")


# ── 한 번 실행(§5.1) ───────────────────────────────────────────────────────

async def sync_all(db, client: SpCoreClient, *, types: list[str] | None = None,
                   full: bool = False, allow_shrink: bool = False) -> dict:
    """카탈로그를 읽고 공개된 타입을 받는다 — 객체를 **모든 타입 먼저**, 선은 그 뒤에(규칙 13).

    커밋은 부르는 쪽이 한다(잠금 · 실행 기록도 부르는 쪽 — `app/worker/plm_sync.py`). 멈춘 실행(`failed`)도
    그때까지 끝까지 받은 흐름의 기준 시각은 옮겨 둔다 — 다음 실행이 거기서 잇는다. 부르는 쪽은 허브를 부를 때마다 커밋해도 된다(키트
    §5.3 「쪽마다 커밋해도 된다」 — plm_sync 가 그렇게 한다). 그래서 처음부터 다시 받아야 하는 것(정의 판이 바뀜 · 되살아난 객체의 선 ·
    규칙 5 의 ② 로만 남긴 행에 매달린 선)은 실행 안의 표시로만 두지 않고 기준 시각을 비워 상태에 남긴다 — 중간에 멈춰도 다음 실행이 처음부터
    받는다. 키트 2026-12-19 가 같은 것을 규칙 8 · 12(§5.1-2 · §5.4-5 「비운 것은 받기 전에 · 곧바로 저장한다」)로 적었다 — 정의 판의 비우기는
    새 카탈로그를 적는 트랜잭션에, 되살림의 비우기는 되살린 쪽의 트랜잭션에 들고, 부르는 쪽이 허브를 부르기 **전에** 굳힌다(plm_sync
    `_CommitBeforeCall`) — 받다 끊겨 부르는 쪽이 커밋하지 못해도 비운 것은 남는다(시험장 10 · 11단계).
    """
    out: dict[str, Any] = {"ok": False, "result": "failed", "kit": KIT_VERSION, "system": None, "revision": None,
                           "opened": [], "skipped": [], "types": {}, "relations": {}, "problems": [], "notes": [],
                           "error": None}
    cat = await client.catalog()
    if not cat["ok"]:
        out["error"] = f"{cat.get('error')}: {cat.get('detail')}"
        return out
    catalog = cat["body"] or {}
    opened = [str(t.get("slug")) for t in (catalog.get("types") or []) if t.get("slug")]
    out.update(system=catalog.get("system"), revision=str(catalog.get("revision") or ""), opened=opened)
    notice = _kit_notice(catalog)
    if notice:
        out["notes"].append(notice)
    changed = await _remember_catalog(db, catalog)
    out["notes"].extend(changed)
    problems: list[str] = out["problems"]

    requested = list(types or opened)
    missing = [t for t in requested if t not in opened]
    if missing:
        # 규칙 16 — 받기로 한 타입이 카탈로그에 없다. 조용히 빠뜨리지 않는다.
        problems.append(f"공개되지 않은 타입은 건너뛰었습니다: {missing} — 허브 관리자에게 확인하십시오")
        out["skipped"] = missing
    wanted = [t for t in requested if t in opened]
    has_rel = {str(t.get("slug")): bool(t.get("relations")) for t in (catalog.get("types") or [])}
    # 규칙 17 — 다른 타입으로 옮긴 타입은 **간 곳을 먼저** 받는다(그래야 옮겨 놓을 행이 그 타입에 있다)
    moved = _moved_types(catalog)
    wanted = sorted(wanted, key=lambda slug: slug in moved)

    restart = bool(full)
    if changed:
        held = (await db.execute(select(func.count()).select_from(OntoSyncState).where(
            or_(OntoSyncState.objects_as_of.is_not(None), OntoSyncState.relations_as_of.is_not(None))))).scalar_one()
        if held:
            # 규칙 12 — 새로 열린 칸 · 관계의 기존 값은 바뀐 것이 아니라 증분으로 오지 않는다. 「모든 흐름을 처음부터」 를 기준 시각을 비워
            # 상태로 남긴다 — 부르는 쪽이 쪽마다 커밋하다(plm_sync) 받기가 멈춰도 바뀐 판의 기억만 굳고 다시 받기가 빠지지 않게
            out["notes"].append("정의가 바뀌어 전부 처음부터 다시 받습니다")
            restart = True
            await db.execute(update(OntoSyncState).values(objects_as_of=None, relations_as_of=None))

    now = datetime.now(timezone.utc)
    current = ""
    try:
        pulled: list[str] = []
        revived = False
        taken: list[str] = []         # ② 로만 남긴 행이 있었던 타입 — 선을 처음부터 받는다(`_rekey` · `_pull_type`)
        for slug in wanted:
            current = slug
            st = await _state(db, slug)
            try:
                counts, as_of, again = await _pull_type(db, client, slug, "" if restart else (st.objects_as_of or ""),
                                                        allow_shrink=allow_shrink, moved=moved.get(slug))
            except _NotPublished as exc:
                problems.append(f"{slug}: 공개되지 않은 타입이라 건너뛰었습니다 — {exc}")
                st.last_status, st.last_error, st.last_run_at = "skipped", str(exc)[:400], now
                continue
            if as_of:
                st.objects_as_of = as_of
            st.catalog_revision, st.last_run_at, st.last_status, st.last_error = out["revision"], now, "ok", None
            out["types"][slug] = counts
            pulled.append(slug)
            if counts["held_back"]:
                problems.append(_held_problem(slug, counts))
            if counts["moved_waiting"]:
                to, at = moved[slug]
                why = (f"{to} 를 받지 않아서입니다 — 받을 타입(KOORM_SP_CORE_TYPES)에 {to} 를 더하십시오" if to not in wanted
                       else f"{to} 에 아직 안 왔습니다 — 다음 실행에서 다시 봅니다")
                problems.append(f"{slug}: 허브가 객체를 {to}(으)로 옮겼는데({at}) {counts['moved_waiting']}건을 옮겨 놓지 못해 "
                                f"그대로 두었습니다(지우지 않음). {why}")
            revived = revived or counts["revived"] > 0
            if again:
                taken.append(slug)
        if revived:
            out["notes"].append("되살아난 객체가 있어 선을 처음부터 다시 받습니다")
        if taken:
            out["notes"].append(f"옛 key 를 다시 쓴 다른 객체를 이번 받기에서 받아 그 key 의 행을 남겼습니다 — 원래 객체의 허브 선을 맞추려고 "
                                f"선을 처음부터 다시 받습니다({', '.join(taken)})")
        for slug in pulled:
            if not has_rel.get(slug):
                continue
            current = f"{slug} 관계"
            st = await _state(db, slug)
            try:
                counts, as_of = await _pull_relations(
                    db, client, slug, "" if (restart or revived or taken) else (st.relations_as_of or ""),
                    allow_shrink=allow_shrink, moved_at=(moved.get(slug) or ("", ""))[1])
            except _NotPublished as exc:
                problems.append(f"{slug} 관계: 공개되지 않아 건너뛰었습니다 — {exc}")
                continue
            if as_of:
                st.relations_as_of = as_of
            out["relations"][slug] = counts
            if counts["held_back"]:
                problems.append(_held_problem(f"{slug} 관계", counts))
    except _Stop as exc:
        out["error"] = f"{exc.kind}: {exc.detail}"
        if current:
            st = await _state(db, current.split(" ")[0])
            st.last_status, st.last_error, st.last_run_at = "error", out["error"][:400], now
        return out
    out["ok"] = True
    out["result"] = "needs_check" if problems else "ok"
    return out
