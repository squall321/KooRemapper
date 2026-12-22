# 덱 내용 · 내보내기 보고 OData(읽기 전용 · v4.0) — 세션 파일 하나가 서비스 뿌리 하나다: 서비스 문서 · $metadata · 표 · $count · 줄 하나
"""설계 docs/02-design/features/deck-odata-1222.design.md. 결정 12-22 「절점 · 요소 · 파트 · 재질 · 접촉과 변환 보고를 표로 열어 Excel · Power BI 가 걸러 읽게 한다」.

- 읽기 판정은 세션과 같다 — 보이는 세션의 파일이면 읽는다(같은 그룹 · 전사 공개 그대로). 아니면 404.
- 오류 본문은 규격 꼴 `{"error": {"code", "message"}}` 이다(401 · 429 도) — 이 라우터의 라우트만 그렇다.
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import SessionFile, User
from app.modules.odata import edm, store
from app.modules.odata.login import table_credentials, table_user
from app.modules.odata.query import ODataError, bad, parse, unsupported
from app.modules.sessions import services as svc
from app.runner import surfmesh
from app.shared import storage
from app.shared.ratelimit import _TRUSTED_PROXY_PEERS, rate_limit

_VERSION = {"OData-Version": "4.0"}
_CODES = {401: "Unauthorized", 403: "Forbidden", 404: "NotFound", 422: "BadRequest", 429: "TooManyRequests"}


def _error(status: int, code: str, message: str, headers: dict | None = None) -> Response:
    return Response(json.dumps({"error": {"code": code, "message": message}}, ensure_ascii=False), status_code=status,
                    media_type="application/json", headers={**(headers or {}), **_VERSION, "Content-Language": "ko"})


class _ODataRoute(APIRoute):
    """의존성(인증 · 율 한도)이 낸 것까지 이 라우트의 오류를 규격 꼴로 — 처리하지 못한 예외는 앱의 처리기로 그대로 간다."""

    def get_route_handler(self):
        inner = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await inner(request)
            except ODataError as e:
                return _error(e.status, e.code, e.message, {"Retry-After": str(e.retry_after)} if e.retry_after else None)
            except HTTPException as e:
                return _error(e.status_code, _CODES.get(e.status_code, "Error"), str(e.detail), e.headers)
            except RequestValidationError:
                return _error(400, "BadRequest", "주소의 꼴이 올바르지 않습니다.")
        return handle


router = APIRouter(prefix="/sessions/{session_id}/files/{file_id}/odata", tags=["odata"], route_class=_ODataRoute,
                   dependencies=[Depends(rate_limit("odata", settings.ratelimit_odata_per_min, table_credentials))])

_HOST = re.compile(r"(?:[A-Za-z0-9._-]{1,253}|\[[0-9A-Fa-f:.]{2,45}\])(?::\d{1,5})?")
_PREFIX = re.compile(r"(?:/[A-Za-z0-9._~-]{1,64}){1,6}")


def service_root(request: Request, session_id: str, file_id: int) -> str:
    """바깥에서 닿는 서비스 뿌리(끝 `/`) — 응답의 `@odata.context` · `@odata.nextLink` 가 절대 주소라야 한다.

    ★받는 쪽은 이 주소로 비밀을 싣고 다시 온다 — 틀린 주소(특히 http)를 내면 그 비밀이 평문으로 간다. 그래서 허브 문(Caddy 가
    `X-Forwarded-Prefix` 를 단다)으로 온 요청은 설정된 포털 원점(KOORM_PUBLIC_BASE)으로만 짓고, 그 설정이 없으면 지어내지 않고 멈춘다(Caddy 는 앞단의
    TLS 를 모른다). 접두는 어느 이웃에서 왔든 본다 — 운영 노드는 허브가 터널로 닿아 이웃이 루프백이 아닐 수 있고, 지어 보낸 접두는 보낸 사람의
    응답만 바꾼다. 우리 nginx 로 온 요청은 nginx 가 덮어쓴 세 머리로, 바로 온 요청은 요청의 주소로 짓는다."""
    path = f"/api/v1/sessions/{session_id}/files/{file_id}/odata/"
    h, trusted = request.headers, bool(request.client and request.client.host in _TRUSTED_PROXY_PEERS)
    prefix = h.get("x-forwarded-prefix", "")
    if prefix:
        if not settings.public_base or not _PREFIX.fullmatch(prefix):
            raise ODataError(503, "PublicAddressUnknown", "이 서버가 바깥 주소를 모릅니다 — 운영자가 KOORM_PUBLIC_BASE 를 설정해야 합니다.")
        return settings.public_base.rstrip("/") + prefix + path
    proto, host, port = h.get("x-forwarded-proto"), h.get("x-forwarded-host"), h.get("x-forwarded-port", "")
    if trusted and proto in ("http", "https") and host and _HOST.fullmatch(host):
        if port.isascii() and port.isdigit() and not re.search(r":\d+$", host) and port != {"http": "80", "https": "443"}[proto]:
            host += f":{port}"
        return f"{proto}://{host}{path}"
    return f"{request.url.scheme}://{request.url.netloc}{path}"


def _format(request: Request, fmt: str | None) -> tuple[str, bool]:
    """Accept · $format → (metadata 낱말 minimal · none, 큰 정수를 글자로). 낼 수 없는 꼴만 받겠다고 하면 406."""
    ver = request.headers.get("odata-maxversion", "")
    if ver and not re.fullmatch(r"\s*(?:[4-9]|\d{2,})(?:\.\d+)?\s*(?:;.*)?", ver):
        raise bad("OData 4.0 만 냅니다 — OData-MaxVersion 이 그보다 낮습니다.")
    accept = {"json": "application/json", "xml": "application/xml"}.get(fmt, fmt) if fmt is not None else request.headers.get("accept") or "*/*"
    best: tuple[float, str, bool] | None = None
    for item in accept.split(","):
        kind, *rest = [p.strip().lower() for p in item.split(";")]
        opts = dict(p.split("=", 1) for p in rest if "=" in p)
        meta = opts.get("odata.metadata", opts.get("metadata", "minimal"))
        if kind not in ("application/json", "application/*", "*/*") or meta not in ("minimal", "none") or "odata" in opts:
            continue
        try:
            weight = float(opts.get("q", "1"))
        except ValueError:
            weight = 0.0
        if weight > 0 and (best is None or weight > best[0]):
            best = (weight, meta, opts.get("ieee754compatible") == "true")
    if best is None:
        raise ODataError(406, "NotAcceptable", "application/json(odata.metadata=minimal · none)만 냅니다.")
    return best[1], best[2]


def _json(body: dict, meta: str, big_as_text: bool, headers: dict | None = None, rows: list[str] | None = None) -> Response:
    """`rows` 는 이미 JSON 글이 된 줄들이다 — `value` 자리에 그대로 잇는다."""
    if meta == "none":
        body.pop("@odata.context", None)
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    if rows is not None:
        text = text[:-1] + ("," if body else "") + '"value":[' + ",".join(rows) + "]}"
    kind = f"application/json;odata.metadata={meta}" + (";IEEE754Compatible=true" if big_as_text else "")
    return Response(text, headers={
        "Content-Type": kind + ";charset=utf-8", "Cache-Control": "private, no-store", **_VERSION, **(headers or {})})


async def _file(db: AsyncSession, user: User, session_id: str, file_id: int) -> tuple[SessionFile, edm.Feed]:
    """보이는 파일과 그 표 묶음 — 덱도 내보내기 보고도 아니면 422."""
    f = await svc.get_viewable_file(db, user, session_id, file_id)
    if f is None:
        raise HTTPException(404, "파일을 찾을 수 없습니다.")
    feed = edm.feed_of(f.filename)
    if feed is None:
        raise ODataError(422, "NoTables", "표가 없는 파일입니다 — LS-DYNA 덱과 솔버 내보내기 보고(.json)만 됩니다.")
    return f, feed


async def _store(db: AsyncSession, f: SessionFile, feed: edm.Feed, big: bool) -> store.Store:
    sig = ""                   # 보고는 그 파일 하나가 전부다
    if feed is edm.DECK:       # 덱은 인클루드가 바뀌면 다시 짓는다
        files = await svc.list_files(db, f.session_id)
        sig = surfmesh.session_signature([(x.filename, x.sha256) for x in files if x.kind == "input" or x.id == f.id])
    await db.commit()          # 읽기는 끝났다 — 표를 짓는 동안 트랜잭션을 열어 두지 않는다(바뀐 것 목록의 울타리 — sessions/routes._surface 와 같다)
    return await store.get_store(feed, big, storage.abs_path(f.rel_path), file_sha=f.sha256 or f"file:{f.id}", session_sig=sig,
                                 modelmeta=(f.meta or {}).get("modelmeta") if isinstance(f.meta, dict) else None)


@router.get("")
@router.get("/", include_in_schema=False)
async def service_document(session_id: str, file_id: int, request: Request, user: User = Depends(table_user), db: AsyncSession = Depends(get_db)):
    """덱 표 서비스의 뿌리 — Excel · Power BI 의 「OData 피드」 에 이 주소를 넣으면 표 목록이 나온다. 세션이 보이면 읽을 수 있다."""
    _, feed = await _file(db, user, session_id, file_id)
    parse(request.query_params.multi_items(), feed.sets[0], allow=frozenset({"$format"}))
    meta, wide = _format(request, request.query_params.get("$format"))
    return _json({"@odata.context": service_root(request, session_id, file_id) + "$metadata",
                  "value": [{"name": s.name, "kind": "EntitySet", "url": s.name} for s in feed.sets]}, meta, wide)


@router.get("/$metadata")
async def metadata(session_id: str, file_id: int, user: User = Depends(table_user), db: AsyncSession = Depends(get_db)):
    """표마다의 칸 · 꼴 · 설명(CSDL XML)과 되는 질의(Capabilities 주석)."""
    _, feed = await _file(db, user, session_id, file_id)
    return Response(edm.metadata_xml(feed), media_type="application/xml", headers=_VERSION)


def _page_size(request: Request) -> tuple[int, dict]:
    """Prefer: odata.maxpagesize=N — 우리 쪽 크기보다 작을 때만 따르고, 따랐으면 Preference-Applied 로 말한다."""
    m = re.search(r"(?:^|[,;\s])((?:odata\.)?maxpagesize)=\"?(\d{1,9})\"?", request.headers.get("prefer", ""), re.IGNORECASE | re.ASCII)
    if m and 0 < int(m[2]) <= settings.odata_page_size:
        return int(m[2]), {"Preference-Applied": f"{m[1]}={int(m[2])}"}
    return settings.odata_page_size, {}


@router.get("/{resource:path}")
async def read_table(session_id: str, file_id: int, resource: str, request: Request, user: User = Depends(table_user),
                     db: AsyncSession = Depends(get_db)):
    """표 읽기 — 덱은 `Parts` · `Materials` · `Sections` · `Contacts` · `ContactPairs` · `Sets` · `Nodes` · `Elements` · `SetMembers`, 솔버 내보내기 보고는 `ExportKeywords` · `ExportCards`(+ `/$count` · `(열쇠)`). $filter · $select · $orderby · $top · $skip · $count 를
    받고, 줄이 많으면 쪽으로 나눠 `@odata.nextLink` 를 준다. 큰 표(절점 · 요소 · 세트 멤버)는 처음 청할 때 짓고, 오래 걸리면 503 과
    `Retry-After` 로 다시 오라고 한다(짓기는 이어진다)."""
    f, feed = await _file(db, user, session_id, file_id)
    m = re.fullmatch(r"(\w+)(?:\((?:(\w+)=)?(-?\d{1,18})\))?(/\$count)?", resource, re.ASCII)
    es = feed.by_name.get(m[1]) if m else None
    if es is None:
        if any(resource.startswith(s.name + c) for s in feed.sets for c in "/(") or resource in ("$batch", "$all", "$entity") or \
                resource.startswith("$crossjoin"):
            raise unsupported(f"{resource[:80]} 는 받지 않습니다 — 표 · 표/$count · 표(열쇠)만 됩니다.")
        raise ODataError(404, "NotFound", f"{resource[:80]} 표가 없습니다 — 있는 것은 {' · '.join(feed.by_name)} 입니다.")
    items, key = request.query_params.multi_items(), m[3]
    if key is not None:
        if m[2] not in (None, es.key):
            raise bad(f"{es.name} 의 열쇠는 {es.key} 입니다.")
        if m[4]:
            raise unsupported("줄 하나에는 /$count 가 없습니다.")
        q = parse(items, es, allow=frozenset({"$select", "$format"}))
    elif m[4]:
        q = parse(items, es, allow=frozenset({"$filter"}))
    else:
        q = parse(items, es)
    meta, wide = _format(request, request.query_params.get("$format")) if not m[4] else ("none", False)
    root = service_root(request, session_id, file_id)
    st = await _store(db, f, feed, es.big)
    if m[4]:
        return Response(str(await store.count(st, es, q)), headers={"Content-Type": "text/plain;charset=utf-8", **_VERSION})
    shape = f"({','.join(q.select)})" if q.select else ""
    if key is not None:
        row = await store.one(st, es, int(key), q.select, wide)
        if row is None:
            raise ODataError(404, "NotFound", f"{es.name}({key}) 줄이 없습니다.")
        return _json({"@odata.context": f"{root}$metadata#{es.name}{shape}/$entity", **row}, meta, wide)
    size, applied = _page_size(request)
    pg = await store.page(st, es, q, size, wide)
    body: dict = {"@odata.context": f"{root}$metadata#{es.name}{shape}"}
    if pg.total is not None:
        body["@odata.count"] = str(pg.total) if wide else pg.total
    if pg.next_token:
        kept = [(k, v) for k, v in items if k != "$skiptoken"] + [("$skiptoken", pg.next_token)]
        body["@odata.nextLink"] = f"{root}{es.name}?" + urlencode(kept, quote_via=quote, safe="$~,()'")
    return _json(body, meta, wide, applied, pg.rows)
