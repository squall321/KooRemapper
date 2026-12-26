# 충격 리포트 HTML 인제스트·정규화 저장과 구조화 질의(케이스/파트/랭킹) 서비스.
"""Service layer for impact/drop report ingestion + structured queries.

Ingest: store the uploaded HTML as a SessionFile(kind="report") WITHOUT the
K-file inspector (it is not a deck), parse the embedded data via
``app.reports.parser``, and persist a normalized ImpactReport + per-case rows.
Query helpers back the routes and the MCP analysis tools.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
from pathlib import Path
from typing import Optional

import ulid
from sqlalchemy import asc, case, delete, desc, func, select
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession

import json

from app.models import SOURCE_SELF, ImpactCase, ImpactReport, OntoObject, OntoRelation, Session, SessionFile
from app.reports import analyze, blockstore, cad_bundle, compare, headline, onto_package, parser, render_result
from app.modules.auto import services as auto_svc
from app.modules.campaigns import services as camp_svc
from app.modules.reports import bridges
from app.reports.scenario import ScenarioParseError, summarize_scenario
from app.modules.sessions import services as sess_svc
from app.shared import storage
from app.shared import visibility as vis

# 케이스 랭킹에 허용되는 정렬 키(승격 컬럼) — 그 외 값은 거부해 임의 컬럼 정렬을 막는다.
_SORT_COLS = {
    "max_stress": ImpactCase.max_stress,
    "max_g": ImpactCase.max_g,
    "max_disp": ImpactCase.max_disp,
    "min_safety_factor": ImpactCase.min_safety_factor,
}



logger = logging.getLogger("koorm.reports")

# 곁파일(blockstore)을 새로 만드는 일은 한 번에 하나 — 1,000각도 리포트는 만드는 동안 전체를 메모리에 올린다(약 3 GB).
_BLOCK_BUILD_LOCK = asyncio.Lock()

# 리포트 받기는 한 번에 하나 — 풀린 데이터가 파일의 약 8 배라, 동시에 온 올리기가 그만큼 곱해지지 않게 줄을 세운다.
# 잠금 차례는 이 줄 → 캠페인 런 행 잠금 → `_BLOCK_BUILD_LOCK` 이다. 기다리는 올리기는 제 파일 바이트만 쥔 채 선다 — 줄 앞에서
# 커밋해 DB 연결을 풀에 돌려준다(2026-11-22 · 예전엔 연결을 쥔 채 서서 동시 40 건에 풀이 말라 500 이 23 건). 워커 길은 쥔다.
_PARSE_LOCK = asyncio.Lock()

async def _store_report_html(session: Session, filename: str, raw: bytes) -> SessionFile:
    """리포트 HTML 을 세션 디렉토리에 저장하고 SessionFile(kind=report) 로 기록.

    K파일 인스펙터를 태우지 않는다(리포트는 덱이 아님). meta 에 report 표식만 남긴다.
    이름 자리는 올리기와 같게 O_EXCL 로 잡는다(`storage.reserve_name`) — 예전엔 `exists()` 로 고르고 나중에 써서, 그 사이 같은 이름을 잡은
    올리기의 파일을 덮었고 그 올리기가 끊기면 제 자리를 지우며 이 리포트 HTML 을 지웠다(고침 커밋 적대 검토 12-04 RVX5). 쓰기 · 지문이
    깨지거나 끊기면 잡은 자리를 지운다.
    """
    safe = storage.safe_filename(filename)
    sess_dir = storage.ensure_session_dir(session.user_id, session.id)
    safe, dest, fd = storage.reserve_name(sess_dir, safe)
    box = {"fd": fd}
    try:
        await asyncio.to_thread(storage.write_reserved, box, raw)
        sha = await asyncio.to_thread(storage.sha256_of, dest)
    except BaseException:
        storage.close_unwritten(box)
        dest.unlink(missing_ok=True)
        raise
    return SessionFile(
        session_id=session.id,
        filename=safe,
        rel_path=f"{session.storage_path}/{safe}",
        kind="report",
        size_bytes=dest.stat().st_size,
        sha256=sha,
        meta={"report": True},
    )


_SEVERITY_RANK = {"CRITICAL": 3, "WARNING": 2, "INFO": 1}


def _search_axes(study: dict, cases: list[dict], scenario_summary: dict | None) -> dict:
    """리포트 검색·정렬용 승격 컬럼 값 계산(worst/severity/height/scenario_type)."""
    def _mx(key):
        xs = [c.get("rollup", {}).get(key) for c in cases]
        xs = [x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool)]
        return max(xs) if xs else None
    sev = None
    for f in study.get("findings") or []:
        s = (f.get("severity") or "").upper()
        if _SEVERITY_RANK.get(s, 0) > _SEVERITY_RANK.get(sev or "", 0):
            sev = s
    sp = study.get("sim_params") or {}
    stype = None
    if scenario_summary:
        scens = scenario_summary.get("scenarios") or []
        stype = scens[0].get("source_type") if scens else None
    return {
        "worst_stress": _mx("max_stress"),
        "worst_g": _mx("max_g"),
        "max_severity": sev,
        "drop_height": sp.get("drop_height"),
        "scenario_type": stype,
    }


def build_eng_meta(
    project: str | None, dev_rev: str | None,
    variation: str | None = None, doe: str | None = None,
) -> dict | None:
    """과제/개발단계 수동 메타 → eng_meta dict. 전부 비면 None. dev_rev 형식 검증.

    DataHub eng_meta 와 같은 모양({project, dev_revision, design_variation, doe})이라
    등재 폼 기본값으로 그대로 쓰인다. 형식 오류는 ValueError.
    """
    if not any(x for x in (project, dev_rev, variation, doe)):
        return None
    meta: dict = {}
    if project:
        meta["project"] = project
    if dev_rev:
        from app.reports.datahub import DataHubError, parse_stage
        try:
            meta["dev_revision"] = parse_stage(dev_rev)
        except DataHubError as exc:
            raise ValueError(str(exc))
        meta["dev_revision"]["code"] = dev_rev
    if variation:
        meta["design_variation"] = variation
    if doe:
        st, _, case = doe.partition(":")
        meta["doe"] = {"study": st, **({"case": case} if case else {})}
    return meta


async def _resolve_session_kfile(
    db: AsyncSession, session_id: str, kfile_id: int
) -> SessionFile:
    """kfile_id 가 이 세션의 파일인지 검증. 아니면 ValueError."""
    f = await db.get(SessionFile, kfile_id)
    if f is None or f.session_id != session_id:
        raise ValueError(f"kfile_id {kfile_id} 는 이 세션의 파일이 아닙니다.")
    return f


async def _match_kfile_by_templates(
    db: AsyncSession, session_id: str, templates: list[str]
) -> int | None:
    """scenario.json 의 template(.k 파일명)으로 세션 내 K파일을 자동 매칭.

    같은 이름을 재업로드하면 세션이 foo_1.k 로 dedup 하므로, 정확 일치뿐 아니라
    ``stem_N.ext`` 변형까지 후보로 보고 **가장 최근 것(id 최대)** 을 고른다 —
    안 그러면 항상 낡은 첫 업로드에 매칭된다.
    """
    if not templates:
        return None
    import re as _re
    rows = list((await db.execute(
        select(SessionFile).where(SessionFile.session_id == session_id)
    )).scalars())
    for tpl in templates:
        p = Path(tpl)
        pat = _re.compile(rf"^{_re.escape(p.stem)}(_\d+)?{_re.escape(p.suffix)}$")
        cands = [f for f in rows if pat.match(f.filename)]
        if cands:
            return max(cands, key=lambda f: f.id).id
    return None


def _parse_scenario_summary(raw: bytes) -> dict:
    """scenario.json 바이트 → 조건 요약. 디스크 쓰기 전에 호출해 검증 실패 시 고아 파일이
    안 생기게 한다. 오류는 ValueError."""
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"scenario.json 파싱 실패: {exc}")
    try:
        return summarize_scenario(data)
    except ScenarioParseError as exc:
        raise ValueError(str(exc))


async def _store_scenario(
    db: AsyncSession, session: Session, raw: bytes, filename: str,
    summary: dict | None = None,
) -> tuple[SessionFile, dict]:
    """scenario.json 저장(SessionFile kind=scenario) + 조건 요약. 오류는 ValueError."""
    if summary is None:
        summary = _parse_scenario_summary(raw)
    safe = storage.safe_filename(filename or "scenario.json")
    sess_dir = storage.ensure_session_dir(session.user_id, session.id)
    # 이름 자리는 올리기와 같게 O_EXCL 로 잡는다(리포트 HTML 과 같다 — 고침 커밋 적대 검토 12-04 RVX5)
    safe, dest, fd = storage.reserve_name(sess_dir, safe)
    box = {"fd": fd}
    try:
        await asyncio.to_thread(storage.write_reserved, box, raw)
        sha = await asyncio.to_thread(storage.sha256_of, dest)
    except BaseException:
        storage.close_unwritten(box)
        dest.unlink(missing_ok=True)
        raise
    row = SessionFile(
        session_id=session.id, filename=safe,
        rel_path=f"{session.storage_path}/{safe}", kind="scenario",
        size_bytes=dest.stat().st_size,
        sha256=sha,
        meta={"scenario": True},
    )
    db.add(row)
    await db.flush()
    return row, summary


async def ingest_report(db: AsyncSession, session: Session, *, keep_transaction: bool = False, **kw) -> ImpactReport:
    """리포트 받기는 한 번에 하나 — 인자와 동작은 `_ingest_report` 그대로다.

    줄에 서기 전에 커밋해 연결을 놓는다(`expire_on_commit=False` 라 객체는 그대로 쓴다 · 롤백은 객체를 만료시켜 쓰지 않는다).
    두 라우트는 여기 오기 전에 만든 세션 · K 파일을 이미 커밋했다. `keep_transaction=True` — 워커의 후처리 반입은 잡 원장을
    고친 채 부르고 리포트와 한 커밋으로 굳힌다(트랜잭션이 갈리지 않게 커밋하지 않는다 · 그 프로세스 안에서만 줄이 선다).
    """
    if not keep_transaction:
        await db.commit()
    async with _PARSE_LOCK:
        return await _ingest_report(db, session, **kw)


async def _ingest_report(
    db: AsyncSession,
    session: Session,
    *,
    filename: str,
    raw: bytes,
    kind_hint: str | None = None,
    label: str | None = None,
    scenario_raw: bytes | None = None,
    scenario_filename: str | None = None,
    kfile_id: int | None = None,
    project: str | None = None,
    dev_rev: str | None = None,
    variation: str | None = None,
    doe: str | None = None,
    focus: str | None = None,
    shared_affiliation: str = "",
    reservation: dict | None = None,
    campaign_run_id: int | None = None,
    before_commit=None,
) -> ImpactReport:
    """리포트 HTML 을 파싱·정규화해 ImpactReport + ImpactCase 로 저장한다.

    파싱 실패/케이스 없음(예: chunked 로 데이터가 분할돼 단일 HTML만으론 불완전)이면
    ValueError 를 던져 상위(라우트)에서 400 으로 변환한다.

    `reservation` — 후처리 예약(7-1)이 반입할 때의 예약 원장(`job_key` · `conditions` …). `job_key` 가
    유일 키(`external_job_key`)가 되고, 리포트에 낙하 높이가 없으면 예약 조건의 `height` 로 채운다
    (리포트 자신의 값은 덮지 않는다). 같은 키가 이미 있으면 커밋에서 IntegrityError — 부르는 쪽이 다룬다.

    `campaign_run_id` — 캠페인 런의 것으로 받을 때(DF-01). 쓰기 직전에 그 런 행을 잠그고, 이미 리포트를 가졌으면 아무것도
    쓰지 않고 `campaigns.RunTaken` 을 던진다. 리포트와 같은 커밋으로 런에 묶는다(리포트는 들어갔는데 런이 빈 중간 상태가 없다).

    `before_commit(report)` — 리포트를 굳히는 커밋 바로 앞에서 부른다(같은 커밋에 실을 것 — 7-1 반입의 잡 성공 · 원장).
    """
    text = raw.decode("utf-8", errors="replace")
    # 파싱을 스레드로 오프로드(대형 HTML JSON 로드가 이벤트 루프를 막지 않게).
    # 임베드 데이터는 한 번만 푼다 — sphere 면 같은 데이터로 곁파일(blockstore)을 쓴다.
    data = await asyncio.to_thread(parser.extract_embedded_data, text)
    del text
    study = await asyncio.to_thread(parser.parse_data, data, kind_hint=kind_hint)
    cases = study.get("cases") or []
    if not cases:
        raise ValueError(
            "리포트에서 케이스를 추출하지 못했습니다(데이터가 비었거나 chunked 임베드일 수 있음)."
        )

    # ── 검증·파싱을 전부 먼저 — 실패 시(400) 디스크에 고아 파일이 안 남게 한다 ──
    proj = (study.get("project") or {})
    # eng_meta.project 미지정 시 임베드 project_name 으로 폴백 — 수동 안 채워도 과제로 찾아진다.
    eng_meta = build_eng_meta(project or proj.get("name"), dev_rev, variation, doe)
    scenario_summary = None
    if scenario_raw is not None:  # 0바이트 동반도 조용히 무시하지 않고 명시 오류
        scenario_summary = _parse_scenario_summary(scenario_raw)
    source_kfile_id = None
    if kfile_id is not None:
        source_kfile_id = (await _resolve_session_kfile(db, session.id, kfile_id)).id

    # ── 여기부터 디스크/DB 쓰기 ──
    if campaign_run_id is not None:
        await camp_svc.lock_free_run(db, campaign_run_id)  # 같은 런이 동시에 와도 리포트는 하나 — 잠금은 커밋까지
    file_row = await _store_report_html(session, filename, raw)
    db.add(file_row)
    await db.flush()  # source_file_id 확보

    scenario_file_id = None
    if scenario_raw is not None:
        scen_row, _ = await _store_scenario(
            db, session, scenario_raw, scenario_filename or "scenario.json",
            summary=scenario_summary,
        )
        scenario_file_id = scen_row.id

    if source_kfile_id is None and scenario_summary:
        source_kfile_id = await _match_kfile_by_templates(
            db, session.id, scenario_summary.get("templates") or []
        )

    src = study.get("source") or {}
    axes = _search_axes(study, cases, scenario_summary)
    rid = ulid.new().str
    report = ImpactReport(
        id=rid,
        session_id=session.id,
        user_id=session.user_id,
        kind=study["kind"],
        label=label or proj.get("name") or study["kind"],
        focus=focus or None,
        external_job_key=(reservation or {}).get("job_key") or None,
        reservation=reservation,
        # 반입 시점에 검증한 소속을 얼려 적는다 — 소유자가 나중에 소속을 옮겨도 이 리포트의
        # 읽기 공유 범위는 움직이지 않는다(요청서 §8). 빈 값이면 소유자만 읽는다.
        shared_affiliation=shared_affiliation or None,
        source_file_id=file_row.id,
        source_kfile_id=source_kfile_id,
        scenario_file_id=scenario_file_id,
        scenario=scenario_summary,
        eng_meta=eng_meta,
        worst_stress=axes["worst_stress"],
        worst_g=axes["worst_g"],
        max_severity=axes["max_severity"],
        drop_height=(axes["drop_height"] if axes["drop_height"] is not None
                     else ((reservation or {}).get("conditions") or {}).get("height")),
        scenario_type=axes["scenario_type"],
        generator=src.get("generator"),
        generator_version=src.get("generator_version"),
        schema_str=src.get("schema"),
        project_name=proj.get("name"),
        doe_strategy=proj.get("doe_strategy"),
        test_dir=proj.get("test_dir"),
        sim_params=study.get("sim_params"),
        parts=study.get("parts"),
        findings=study.get("findings"),
        summary=study.get("summary"),
        n_cases=len(cases),
    )
    db.add(report)

    for c in cases:
        roll = c.get("rollup") or {}
        db.add(ImpactCase(
            report_id=rid,
            case_key=str(c.get("case_key")),
            identity=c.get("identity"),
            num_states=(c.get("meta") or {}).get("num_states"),
            success=(c.get("meta") or {}).get("success"),
            parts_metrics=c.get("parts_metrics"),
            max_stress=roll.get("max_stress"),
            max_g=roll.get("max_g"),
            max_disp=roll.get("max_disp"),
            min_safety_factor=roll.get("min_safety_factor"),
        ))

    # 개정 자동 잇기 — `eng_meta` 에 과제·코드가 있으면 찾거나 만들어 잇는다.
    # 어디에 잇는지는 반입 뒤 · 받기 뒤 자동 잇기와 **같은 판정**이다(11-12 — `ontology.services.link_from_eng_meta`). 허브가 아는
    # 이름이 과제 하나로 풀리면 그 과제의 판에(`rule`), 하나로 정해지지 않으면 **잇지 않고**(선 없이 들어간다 — 아래 반입 뒤 잇기가
    # 후보 · 못 붙임으로 센다), 허브가 모르는 이름만 예전처럼 수동 메타 글자 그대로(`eng_meta`) 잇는다. 과제·개정 기능이 꺼진
    # 박스에서는 판정 없이 어느 이름이든 글자 그대로 잇는다(`link_from_eng_meta` — 거울에 과제가 남아 있어도).
    # 커밋 **전에** 해서 한 트랜잭션으로 묶는다 — 리포트는 들어갔는데 선이 없는
    # 중간 상태를 만들지 않는다. 이을 것이 없으면(수동 메타 미기입) 조용히 지나간다.
    # ★이미 사람이 확정한 개정은 **건드리지 않는다**(`set_revision` 의 manual 보호).
    await _link_revision(db, report)
    if campaign_run_id is not None:
        await camp_svc.bind_run(db, campaign_run_id, report_id=rid, sha256=file_row.sha256)
    if before_commit is not None:
        before_commit(report)
    await db.commit()
    await db.refresh(report)
    # SRC-09 — 반입을 굳힌 **뒤에** 과제 잇기(붙는 것만 · 이 리포트만). 깨져도 반입은 그대로고, 결과는 부르는 쪽이 응답 · 잡 경고에 싣는다.
    # 위에서 이름이 허브 과제 하나로 풀려 이었으면 `already` 로 센다(11-12 — 허브가 모르는 이름은 글자 그대로 이어졌어도 후보 ·
    # 못 붙임으로 센다). 후보 · 못 붙임 수를 내는 자리고, 위 잇기가 깨졌을 때(그 저장점만 되감긴다)의 그물이다.
    from app.modules.ontology import services as onto
    report.auto_task_links = await onto.link_report(db, report)
    if report.kind == "sphere":
        # 곁파일은 상세 질의의 빠른 길일 뿐이다 — 못 써도 반입은 성공이고, 첫 상세 질의가 다시 만든다.
        try:
            async with _BLOCK_BUILD_LOCK:
                await asyncio.to_thread(blockstore.write, storage.abs_path(file_row.rel_path), data, file_row.sha256)
        except Exception as e:  # noqa: BLE001 — 어떤 실패든 반입을 되돌리지 않는다
            logger.warning("report %s: 곁파일을 못 썼다(%s) — 상세 질의는 원본을 읽는다", report.id, e)
    return report


async def attach_media(
    db: AsyncSession,
    session: Session,
    report: ImpactReport,
    *,
    media: list[dict],
    html: bytes,
) -> dict:
    """번들로 함께 온 결과 이미지·영상을 저장하고 리포트에 **붙인다**.

    `media` = `bundle.extract()` 의 `media` 항목들(`{path, data, kind, can_llm_view, bytes}`).
    `html` = 리포트 HTML 바이트 — 매핑 정본(`set_report.media`)을 **여기서** 읽는다.
    (인제스트가 안에서 이미 파싱하지만 그 결과를 돌려주지 않는다. 반입은 뜨거운 경로가
     아니므로 중복 파싱을 감수하고 **라우트가 파싱을 모르게** 둔다 — 경계가 단순해진다.)

    ★매핑은 **리포트가 선언한 것만** 쓴다. 선언이 없는 종류(deep)의 그림은 케이스에 묶지 않고
    목록으로만 둔다 — 파일명으로 추측한 매핑은 틀려도 그럴듯해서 가장 나쁘다.

    ★선언됐는데 번들에 없는 그림은 `missing_in_bundle` 로 **센다.** 조용히 빼면 받는 쪽이
    "그 위치는 그림이 없다" 로 읽는다(사실은 안 올라온 것이다).
    """
    await db.commit()          # 줄 앞에서 연결을 놓는다(받기와 같은 까닭) — 받기 뒤 과제 잇기가 연 트랜잭션이 있을 수 있다
    async with _PARSE_LOCK:    # 여기서도 리포트를 통째로 푼다 — 받기와 같은 줄에 선다
        try:
            data = parser.extract_embedded_data(html.decode("utf-8", "replace"))
        except Exception:      # noqa: BLE001 — 매핑을 못 읽어도 저장은 한다(목록으로만 둔다)
            data = {}
        decl = parser.report_media_map(data, report.kind)
        del data
    by_path = {d["path"]: d for d in decl["declared"]}
    rows: list[dict] = []
    stored_paths: set[str] = set()
    for item in media:
        path = item["path"]
        # ⚠ 하위 경로를 살려 저장한다 — 선언된 상대경로와 **같은 문자열**이어야 조인이 된다.
        f = await sess_svc.add_uploaded_file(
            db, session, filename=path, raw=item["data"], kind="media")
        d = by_path.get(path) or {}
        rows.append({
            "path": path,
            "stored_as": f.filename,
            "file_id": f.id,
            "bytes": item["bytes"],
            "kind": item["kind"],
            "can_llm_view": item["can_llm_view"],
            "case_key": d.get("case_key"),
            "set_name": d.get("set_name"),
            "set_title": d.get("set_title"),
            "role": d.get("role"),
            "face": d.get("face"),
            "declared": bool(d),
        })
        stored_paths.add(path)
    missing = [d for d in decl["declared"] if d["path"] not in stored_paths]
    report.media = rows
    # ⚠ **커밋**해야 한다. `ingest_report` 가 이미 커밋하고 돌아오므로, 여기서 flush 만 하면
    #   미디어 칸이 트랜잭션에 남아 **사라진다**(실측: 반입 응답은 16장 저장이라고 말하는데
    #   `/media` 가 0 을 냈다). 이 모듈의 다른 쓰기 함수들과 같은 규율이다.
    await db.commit()
    summary = {
        "n_stored": len(rows),
        "n_images": sum(1 for r in rows if r["can_llm_view"]),
        "n_videos": sum(1 for r in rows if not r["can_llm_view"]),
        "n_declared": decl["n_declared"],
        "n_mapped": sum(1 for r in rows if r["declared"]),
        "n_unmapped": sum(1 for r in rows if not r["declared"]),
        "n_empty_slots": decl["n_empty_slots"],
        "mapped_by": decl.get("mapped_by"),
    }
    if missing:
        summary["missing_in_bundle"] = [m["path"] for m in missing[:40]]
        summary["n_missing_in_bundle"] = len(missing)
        summary["missing_note"] = (
            "리포트가 선언한 그림 %d 장이 번들에 없습니다 — '그 위치는 그림이 없다' 가 아니라 "
            "**안 올라왔다**는 뜻입니다" % len(missing))
    if decl.get("generator_note"):
        summary["generator_note"] = decl["generator_note"]
    if summary["n_unmapped"]:
        summary["unmapped_note"] = (
            "그림 %d 장은 리포트가 케이스를 선언하지 않아 목록으로만 둡니다(파일명으로 "
            "추측하지 않습니다)" % summary["n_unmapped"])
    return summary


async def list_reports(
    db: AsyncSession, session_id: str, *, kfile_id: int | None = None
) -> list[ImpactReport]:
    """세션 리포트 목록. kfile_id 를 주면 그 K파일에 매달린 리포트만(1 K : N 결과 조회)."""
    q = select(ImpactReport).where(ImpactReport.session_id == session_id)
    if kfile_id is not None:
        q = q.where(ImpactReport.source_kfile_id == kfile_id)
    return list((await db.execute(q.order_by(ImpactReport.created_at.desc()))).scalars())


async def update_report_meta(
    db: AsyncSession,
    report: ImpactReport,
    *,
    label: str | None = None,
    project: str | None = None,
    dev_rev: str | None = None,
    variation: str | None = None,
    doe: str | None = None,
    kfile_id: int | None = None,
    focus: str | None = None,
) -> ImpactReport:
    """과제명·rev·초점 등 수동 메타 설정(부분 갱신). 형식/소속 오류는 ValueError.

    시맨틱: None=건드리지 않음, **빈 문자열("")=그 필드 삭제**, 값=설정. (빈 값을
    조용히 무시하면 '칸 비우고 저장'이 no-op 이 되어 낡은 과제로 등재될 수 있다.)
    kfile_id 는 세션 소속 검증.

    ★리포트 행을 먼저 잠그고 **새로 읽은 뒤** 고친다 — 겹친 저장 둘이면 뒤의 저장은 앞 저장이 굳힌 메타 위에 제 칸만 고치고 선도 그 결과를
    따른다(예전엔 읽어 둔 옛 메타로 앞 저장의 과제명을 덮고 그 이름으로 선을 옮겼다 — 기계 잇기 둘 발견 7). 그사이 리포트가 지워졌으면
    `bridges.ReportGone`(→ 404 — 예전엔 쓰기가 StaleDataError 로 깨져 500, 재검토 11-14 F-10). 굳힌 직후 · 다시 읽기 전에 지워져도
    `ReportGone` 이다(저장은 굳었다 — 최종 검토 12-04). 잠금 차례는 리포트 행 먼저 — 잇기(`lock_reports` → 판 이름)와 같다.
    """
    await bridges.lock_report(db, report.id)
    await db.refresh(report)
    if label is not None:
        report.label = label or None
    if focus is not None:
        report.focus = focus or None
    field_map = {  # 입력 인자 → eng_meta 키
        "project": ("project", project),
        "dev_rev": ("dev_revision", dev_rev),
        "variation": ("design_variation", variation),
        "doe": ("doe", doe),
    }
    if any(v is not None for _, (_, v) in field_map.items()):
        cur = dict(report.eng_meta or {})
        # ""=삭제 를 먼저 반영하고, 값이 있는 것만 build_eng_meta 로 검증·설정.
        for _, (meta_key, v) in field_map.items():
            if v == "":
                cur.pop(meta_key, None)
        new = build_eng_meta(project or None, dev_rev or None, variation or None, doe or None) or {}
        cur.update(new)
        report.eng_meta = cur or None
    if kfile_id is not None:
        report.source_kfile_id = (await _resolve_session_kfile(db, report.session_id, kfile_id)).id
    if project is not None or dev_rev is not None:
        # 과제·개정이 손으로 바뀌었다 — 기계가 이은 선만 따라간다. 어디로 가는지는 자동 잇기와 **같은 판정**이다(11-12 —
        # `ontology.services.link_from_eng_meta`). 허브가 아는 이름이 과제 하나로 풀리면 그 과제의 판으로(이미 거기면 아무것도 쓰지
        # 않는다), 하나로 정해지지 않으면 **어디로도 가지 않는다**(있던 선은 그대로다 — 그 선이 메타 글자와 다른 판이면 `mismatch` 가
        # 말하고, 메타 글자 그대로의 판이면 `mismatch` 는 비어 있다 — 재검토 11-14), 허브가 모르는 이름이면 예전처럼 글자 그대로의
        # 판으로. 과제·개정 기능이 꺼진 박스에서는 판정 없이 어느 이름이든 글자 그대로의 판으로 간다. 사람이 이 리포트를 개정 화면에서
        # 확정한 선 · 사람이 끊은 리포트는 set_revision 이 거절해 그대로 둔다(kept_manual · unlinked). 설계안 · DOE 만 고치면 선을
        # 보지 않는다(검토 R3).
        await _link_revision(db, report)
    rid = report.id
    await db.commit()
    try:
        await db.refresh(report)
    except InvalidRequestError as exc:
        # 굳힌 직후 · 다시 읽기 전에 그 리포트가 지워졌다 — 저장은 굳었지만 돌려줄 리포트가 없다. 404 로 말한다(라우트 — 「그사이
        # 지워졌다」). 예전엔 일반 500 이었다(최종 검토 12-04). 리포트가 있는데 깨진 것이면 그대로 올린다
        if (await db.execute(select(ImpactReport.id).where(ImpactReport.id == rid))).first() is None:
            raise bridges.ReportGone(f"리포트 {rid} 가 저장 직후 지워졌습니다") from exc
        raise
    return report


async def attach_scenario(
    db: AsyncSession,
    report: ImpactReport,
    *,
    raw: bytes,
    filename: str | None = None,
) -> ImpactReport:
    """이미 인제스트된 리포트에 scenario.json(시뮬 조건)을 첨부한다.

    저장+요약을 리포트에 캐시하고, K파일 미연결이면 template 로 자동 매칭 시도.
    """
    session = await db.get(Session, report.session_id)
    if session is None:
        raise ValueError("세션이 없습니다.")
    scen_row, summary = await _store_scenario(db, session, raw, filename or "scenario.json")
    report.scenario_file_id = scen_row.id
    report.scenario = summary
    scens = summary.get("scenarios") or []
    if scens and scens[0].get("source_type"):
        report.scenario_type = scens[0]["source_type"]  # 검색축 갱신
    if report.source_kfile_id is None:
        report.source_kfile_id = await _match_kfile_by_templates(
            db, report.session_id, summary.get("templates") or []
        )
    await db.commit()
    await db.refresh(report)
    return report


async def get_owned_report(
    db: AsyncSession, user_id: int, report_id: str
) -> Optional[ImpactReport]:
    """소유자만. 수정·삭제는 이 자리를 쓴다(요청서 §7 — 수정·삭제는 소유자만)."""
    row = await db.get(ImpactReport, report_id)
    if row is None or row.user_id != user_id:
        return None
    return row


async def get_readable_report(
    db: AsyncSession, user_id: int, report_id: str, affiliation: str = "", *, viewer=None
) -> Optional[ImpactReport]:
    """읽기(상세·판독·비교) 판정 — 소유자거나, 리포트에 얼린 소속과 읽는 사람의 소속이 같거나, 리포트가 든 세션이 보이거나, 리포트가
    읽는 사람이 낸 자동 실행의 실행 세션에 들었을 때.

    세션 길(같은 그룹 보기 · 12-02)은 `viewer`(User)를 줄 때만 — 세션 공개 범위 판정(`shared/visibility.py`)을 그대로 쓴다. 자동 실행 길
    (12-03 「낸 사람에게 그 리포트 읽기」 — `auto/services.submitted_run_sessions`)도 `viewer` 를 줄 때만이다.

    ⚠ 빈 소속은 매칭하지 않는다. 소속 없는 사람끼리 서로의 리포트를 읽게 되면
    '소속 공유' 가 사실상 전체 공개가 된다(shared/visibility.py 가 team·department 에서 지키는 규칙과 같다).
    affiliation 은 **요청마다 서명을 검증한 지금 값**이어야 한다 — 헤더를 그대로 넘기지 마라.
    """
    row = await db.get(ImpactReport, report_id)
    if row is None:
        return None
    if row.user_id == user_id:
        return row
    if affiliation and row.shared_affiliation and row.shared_affiliation == affiliation:
        return row
    if viewer is not None and row.session_id and await sess_svc.get_viewable_session(db, viewer, row.session_id) is not None:
        return row
    if viewer is not None and await auto_svc.is_submitted_run_session(db, viewer, row.session_id):
        return row
    return None


async def list_cases(
    db: AsyncSession,
    report_id: str,
    *,
    sort: str = "max_stress",
    order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> list[ImpactCase]:
    col = _SORT_COLS.get(sort, ImpactCase.max_stress)
    # NULL 을 항상 뒤로 보내고 값 기준 정렬.
    direction = desc if order == "desc" else asc
    q = (
        select(ImpactCase)
        .where(ImpactCase.report_id == report_id)
        .order_by(col.is_(None), direction(col), ImpactCase.id.asc())
        .limit(limit)
        .offset(offset)
    )
    return list((await db.execute(q)).scalars())


async def get_case(db: AsyncSession, report_id: str, case_key: str) -> Optional[ImpactCase]:
    return (await db.execute(
        select(ImpactCase).where(
            ImpactCase.report_id == report_id, ImpactCase.case_key == case_key
        )
    )).scalars().first()


async def part_risk(db: AsyncSession, report: ImpactReport, part_id: int | None = None) -> dict:
    """파트별 최악값과 그게 난 케이스를 케이스들을 훑어 계산한다.

    part_id 를 주면 그 파트만, 없으면 전 파트. sphere=최악 각도, impact=최악 위치,
    deep=단건. 안전율은 있으면 최소값을 함께 준다. where 는 그 케이스가 실제로 떨어진 쪽(부딪힌 자리)이다.
    """
    cases = list((await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == report.id)
    )).scalars())
    name_of = {int(p["part_id"]): p.get("name") for p in (report.parts or []) if _isint(p.get("part_id"))}

    acc: dict[int, dict] = {}
    for c in cases:
        for pid_s, m in (c.parts_metrics or {}).items():
            try:
                pid = int(pid_s)
            except (TypeError, ValueError):
                continue
            if part_id is not None and pid != part_id:
                continue
            a = acc.setdefault(pid, {
                "part_id": pid, "part_name": name_of.get(pid),
                "worst_stress": {"value": None, "case_key": None},
                "worst_g": {"value": None, "case_key": None},
                "worst_disp": {"value": None, "case_key": None},
                "min_safety_factor": None,
            })
            _bump(a["worst_stress"], m.get("peak_stress"), c.case_key)
            _bump(a["worst_g"], m.get("peak_g"), c.case_key)
            _bump(a["worst_disp"], m.get("peak_disp"), c.case_key)
            sf = m.get("safety_factor")
            if sf is not None and (a["min_safety_factor"] is None or sf < a["min_safety_factor"]):
                a["min_safety_factor"] = sf

    where = {c.case_key: headline.where_text(c.identity, report.kind) for c in cases}
    for a in acc.values():
        for k in ("worst_stress", "worst_g", "worst_disp"):
            a[k]["where"] = where.get(a[k]["case_key"])
    parts = sorted(acc.values(), key=lambda a: (a["worst_stress"]["value"] is None, -(a["worst_stress"]["value"] or 0)))
    return {"report_id": report.id, "kind": report.kind, "stress_unit": headline.stress_unit(report.summary, report.sim_params), "parts": parts}


async def publish_to_datahub(
    db: AsyncSession,
    report: ImpactReport,
    *,
    hub_url: str,
    project: str | None = None,
    stage: str | None = None,
    variation: str | None = None,
    doe: str | None = None,
    unit: str = "mm-t-s",
    title: str | None = None,
) -> dict:
    """리포트를 AI Data Hub 의 범용 sim_report 레코드로 등재한다.

    project/stage 를 안 주면 리포트에 수동 설정된 eng_meta 를 기본값으로 쓴다
    (한 번 설정해두면 등재 때 재입력 불필요). 둘 다 없으면 ValueError(400).
    원본 HTML(source_file_id)을 첨부로 싣는다.
    """
    from app.reports import datahub

    em = report.eng_meta or {}
    project = project or em.get("project")
    stage = stage or (em.get("dev_revision") or {}).get("code")
    variation = variation or em.get("design_variation")
    if doe is None and isinstance(em.get("doe"), dict):
        d = em["doe"]
        doe = d.get("study") and (d["study"] + (f":{d['case']}" if d.get("case") else ""))
    if not project or not stage:
        raise ValueError(
            "project/stage 가 없습니다 — 요청에 넣거나 리포트 메타(PATCH /reports/{id})에 먼저 설정하십시오."
        )

    cases = list((await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == report.id)
    )).scalars())

    html_name = "report.html"
    html_bytes = b""
    if report.source_file_id is not None:
        f = await db.get(SessionFile, report.source_file_id)
        if f is not None:
            html_name = f.filename
            p = storage.abs_path(f.rel_path)
            if p.exists():
                html_bytes = await asyncio.to_thread(p.read_bytes)
    if not html_bytes:
        raise ValueError("원본 리포트 HTML 을 찾을 수 없어 등재할 수 없습니다.")
    hotspots = await _datahub_hotspot_summary(db, report)
    # 읽기는 여기까지 — DataHub 를 부르는 동안(번호 받기 · 묶음 올리기) 트랜잭션을 열어 두지 않는다(바뀐 것 목록의 울타리 · 검토 3차).
    # 등재는 DB 에 쓰는 것이 없고, 읽은 객체는 만료되지 않는다(expire_on_commit=False).
    await db.commit()

    return await datahub.publish(
        report, cases, hub_url=hub_url, html_bytes=html_bytes, html_name=html_name,
        project=project, stage=stage, variation=variation, doe=doe, unit=unit, title=title,
        hotspots=hotspots,
    )


# DataHub 에 싣는 핫스팟 요약의 항목 수 — sphere 는 포락(파트 × 기준마다 가장 센 각도), deep 은 군집 순위
_DATAHUB_HOTSPOT_TOP = 10


async def _datahub_hotspot_summary(db: AsyncSession, report: ImpactReport) -> dict | None:
    """등재 레코드의 핫스팟 요약(결정 7A, 10-24) — `/hotspots` 와 같은 계산(parser.hotspot_clusters)을 그대로 쓴다.

    sphere 는 포락 상위 N(가장 센 각도 · 그 값 · 군집이 난 각도 수), deep 은 군집 상위 N. 핫스팟이 없는 리포트 · 다른 종류는 None
    (레코드에 키를 두지 않는다 — 없는 것을 빈 목록으로 지어내지 않는다).
    """
    if report.kind not in ("deep", "sphere"):
        return None
    hs = await hotspots(db, report, top=_DATAHUB_HOTSPOT_TOP)
    if not hs.get("available"):
        return None
    out = {k: hs.get(k) for k in ("n_clusters", "criteria", "parts", "order", "order_note")}
    if "envelope" in hs:
        out["envelope"] = hs["envelope"]
        out["envelope_note"] = hs.get("envelope_note")
        if hs.get("envelope_truncated"):
            out["envelope_truncated"] = hs["envelope_truncated"]
    else:
        out["clusters"] = hs.get("clusters")
        if hs.get("truncated"):
            out["truncated"] = hs["truncated"]
    return out


# fact 질의에 허용되는 물리량(parts_metrics 키) + 그 값이 나온 시각 키.
_QUERY_METRICS = {
    "peak_stress": "time_of_peak_stress", "peak_strain": None,
    "peak_g": "time_of_peak_g", "peak_disp": None, "peak_vel": None,
    "peak_plastic_strain": None,
    "peak_principal": None, "min_principal": None,
    "peak_principal_stress": None, "min_principal_stress": None,
    "peak_principal_strain": None, "min_principal_strain": None,
    "peak_vm_strain": None, "safety_factor": None,
    "peak_ie": "peak_ie_time", "peak_ke": "peak_ke_time",
    "final_ie": None, "final_ke": None,
}
_MAX_FACT_SCAN = 20000  # 한 질의가 훑는 케이스×파트 상한(서버 보호)


def _angle_of(identity: dict | None) -> dict:
    return ((identity or {}).get("angle") or {}) if isinstance(identity, dict) else {}


async def query_facts(
    db: AsyncSession,
    report: ImpactReport,
    *,
    part_id: int | None = None,
    category: str | None = None,
    angle_name: str | None = None,
    near_roll: float | None = None,
    near_pitch: float | None = None,
    near_yaw: float | None = None,
    angle_tol_deg: float | None = None,
    metric: str = "peak_stress",
    min_value: float | None = None,
    max_value: float | None = None,
    sort: str = "desc",
    limit: int = 200,
) -> dict:
    """리포트 내부를 서버에서 필터해 (케이스=각도 × 부품 × 물리량 = 값) fact 슬라이스를 준다.

    필터: part_id(특정 부품) · category(면/엣지/코너·F1~F6) · angle_name(F1_Back 등) ·
    near_(roll,pitch,yaw)+angle_tol_deg(그 자세의 낙하 방향에서 대원거리) · metric · min/max_value.
    정렬·limit 까지 서버에서 처리 — LLM 은 걸러진 결과만 받는다. 대형 sphere 안전.
    """
    from math import acos, degrees
    if metric not in _QUERY_METRICS:
        raise ValueError(f"metric 은 {sorted(_QUERY_METRICS)} 중 하나여야 합니다.")

    # SQL 선필터: report_id. 나머지는 로드 후 판정.
    cases = list((await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == report.id)
    )).scalars())

    # 각도 근접 — 물은 자세와 케이스의 자세를 같은 식(parser._angle_vec)으로 낙하 방향으로 바꿔 견준다
    target_vec = None
    if angle_tol_deg is not None or any(x is not None for x in (near_roll, near_pitch)):
        target_vec = parser._angle_vec({"roll": near_roll, "pitch": near_pitch, "yaw": near_yaw})
        tol = angle_tol_deg if angle_tol_deg is not None else 15.0

    name_of = {int(p["part_id"]): p.get("name") for p in (report.parts or []) if _isint(p.get("part_id"))}
    tkey = _QUERY_METRICS[metric]
    facts: list[dict] = []
    scanned = 0
    truncated_scan = False
    for c in cases:
        cat = _category_of(c, report.kind)
        if category and cat != category:
            continue
        ang = _angle_of(c.identity)
        if angle_name and ang.get("name") != angle_name:
            continue
        if target_vec is not None:
            dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(parser._angle_vec(ang), target_vec))))
            if degrees(acos(dot)) > tol:
                continue
        pm = c.parts_metrics or {}
        pids = [str(part_id)] if part_id is not None else list(pm.keys())
        for pid in pids:
            scanned += 1
            if scanned > _MAX_FACT_SCAN:
                truncated_scan = True
                break
            m = pm.get(pid)
            if not isinstance(m, dict):
                continue
            val = m.get(metric)
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                continue
            if min_value is not None and val < min_value:
                continue
            if max_value is not None and val > max_value:
                continue
            try:
                pid_i = int(pid)
            except (TypeError, ValueError):
                pid_i = pid
            fact = {
                "case_key": c.case_key,
                "identity": c.identity,
                "part_id": pid_i,
                "part_name": name_of.get(pid_i),
                "quantity": metric,
                "value": val,
            }
            if tkey and isinstance(m.get(tkey), (int, float)) and not isinstance(m.get(tkey), bool):
                fact["at_time"] = m.get(tkey)
            facts.append(fact)
        if truncated_scan:
            break

    facts.sort(key=lambda f: f["value"], reverse=(sort != "asc"))
    return {
        "report_id": report.id, "kind": report.kind, "metric": metric,
        "n_matched": len(facts),
        "returned": min(len(facts), limit),
        "truncated": len(facts) > limit or truncated_scan,
        "facts": facts[:limit],
    }


# 최악 응력을 MPa 로 — 단위계가 다른 리포트를 한 잣대로 거르고 줄 세운다(headline.worst_mpa 와 같은 규칙)
_UNIT_ID = func.coalesce(func.nullif(ImpactReport.summary[("unit_system", "id")].astext, ""), ImpactReport.sim_params["unit_system"].astext)
_WORST_MPA = ImpactReport.worst_stress * case(*[(_UNIT_ID == uid, headline.TO_MPA[u]) for uid, u in headline.UNIT.items()], else_=1.0)
_REPORT_SORTS = {
    "created_at": ImpactReport.created_at,
    "worst_stress": _WORST_MPA,
    "worst_g": ImpactReport.worst_g,
    "drop_height": ImpactReport.drop_height,
}


def _readable_scope(user_id: int, affiliation: str = "", viewer=None):
    """검색·facet 의 '읽을 수 있는 것' 범위 — 소유분 + 같은 소속으로 얼려 반입된 것 + (viewer 를 주면) 보이는 세션에 든 것 · 낸
    자동 실행의 실행 세션에 든 것.

    빈 소속은 매칭하지 않는다(get_readable_report 와 같은 규칙). 상세를 열 수 있는 것과
    찾을 수 있는 것이 어긋나면 비교가 안 되므로 두 자리가 같은 술어를 쓴다.
    """
    from sqlalchemy import or_ as _or
    conds = [ImpactReport.user_id == user_id]
    if affiliation:
        conds.append(ImpactReport.shared_affiliation == affiliation)
    if viewer is not None:
        # 같은 그룹 보기(12-02) — 세션 공개 범위와 같은 술어(get_viewable_session 과 같은 규칙)
        conds.append(ImpactReport.session_id.in_(select(Session.id).where(vis.visible_filter(viewer))))
        # 낸 자동 실행의 실행 세션(12-03 「낸 사람에게 그 리포트 읽기」 — get_readable_report 와 같은 규칙 · 서비스 계정은 None)
        runs = auto_svc.submitted_run_sessions(viewer)
        if runs is not None:
            conds.append(ImpactReport.session_id.in_(runs))
    return conds[0] if len(conds) == 1 else _or(*conds)


def _find_reports_query(
    user_id: int,
    *,
    is_admin: bool,
    affiliation: str = "",
    viewer=None,
    session_id: str | None = None,
    kind: str | None = None,
    project: str | None = None,
    dev_rev: str | None = None,
    variation: str | None = None,
    doe: str | None = None,
    kfile_id: int | None = None,
    focus: str | None = None,
    doe_strategy: str | None = None,
    scenario_type: str | None = None,
    drop_height: float | None = None,
    height_tol: float = 1.0,
    severity: str | None = None,
    min_worst_stress: float | None = None,
    min_worst_g: float | None = None,
    has_part: str | None = None,
    q_text: str | None = None,
    since=None,
    until=None,
    external_job_key: str | None = None,
    config_generation: str | None = None,
):
    """find_reports/facets 공용 WHERE 절 빌더 — 모든 필터를 서버(SQL)에서 건다."""
    from sqlalchemy import func as _f, or_
    stmt = select(ImpactReport)
    if not is_admin:
        stmt = stmt.where(_readable_scope(user_id, affiliation, viewer))
    if session_id:
        stmt = stmt.where(ImpactReport.session_id == session_id)
    if kind:
        stmt = stmt.where(ImpactReport.kind == kind)
    if external_job_key:
        # 후처리 예약이 반입한 리포트의 잡 키 `stcx:<Slurm 잡 id>` — 정확히 같음(2026-11-12, 포털 낙하 파이프라인 (b))
        stmt = stmt.where(ImpactReport.external_job_key == external_job_key)
    if config_generation:
        # 설정 세대(DF-02) — 부른 사람이 만든 캠페인의 런 가운데 그 세대에 묶인 리포트만. 캠페인은 만든 사람만 보므로 남의 세대는 세지 않는다
        from app.models import Campaign, CampaignRun
        stmt = stmt.where(ImpactReport.id.in_(
            select(CampaignRun.report_id).join(Campaign, Campaign.id == CampaignRun.campaign_id)
            .where(CampaignRun.config_generation == config_generation, Campaign.created_by == user_id,
                   CampaignRun.report_id.is_not(None))))
    if kfile_id is not None:
        stmt = stmt.where(ImpactReport.source_kfile_id == kfile_id)
    if focus:
        stmt = stmt.where(ImpactReport.focus == focus)
    if doe_strategy:
        stmt = stmt.where(ImpactReport.doe_strategy == doe_strategy)
    if scenario_type:
        stmt = stmt.where(ImpactReport.scenario_type == scenario_type)
    if project:
        # 과제 = 수동 eng_meta.project 또는 임베드 project_name (수동 미기입분도 잡힌다).
        stmt = stmt.where(or_(
            ImpactReport.eng_meta["project"].astext == project,
            ImpactReport.project_name == project,
        ))
    if dev_rev:
        stmt = stmt.where(ImpactReport.eng_meta[("dev_revision", "code")].astext == dev_rev)
    if variation:
        stmt = stmt.where(ImpactReport.eng_meta["design_variation"].astext == variation)
    if doe:
        stmt = stmt.where(ImpactReport.eng_meta[("doe", "study")].astext == doe)
    if drop_height is not None:
        stmt = stmt.where(ImpactReport.drop_height.between(drop_height - height_tol, drop_height + height_tol))
    if severity:
        # 「이 심각도 이상」 — INFO 는 셋 모두(예전엔 INFO 만 걸렸다 · 사용자 결정 12-03 D1).
        sev = severity.upper()
        want = [k for k, v in _SEVERITY_RANK.items() if v >= _SEVERITY_RANK[sev]] if sev in _SEVERITY_RANK else [sev]
        stmt = stmt.where(ImpactReport.max_severity.in_(want))
    if min_worst_stress is not None:
        stmt = stmt.where(_WORST_MPA >= min_worst_stress)
    if min_worst_g is not None:
        stmt = stmt.where(ImpactReport.worst_g >= min_worst_g)
    if has_part:
        # parts JSONB 배열에 그 부품명이 있는가 (부품 기준 리포트 검색). JSONB containment(@>)
        # 로 매칭 — 백슬래시 등 이스케이프를 Postgres 가 정확히 처리한다.
        stmt = stmt.where(ImpactReport.parts.contains([{"name": has_part}]))
    if q_text:
        like = f"%{q_text}%"
        stmt = stmt.where(or_(
            ImpactReport.label.ilike(like),
            ImpactReport.project_name.ilike(like),
            _f.coalesce(ImpactReport.eng_meta["project"].astext, "").ilike(like),
        ))
    if since is not None:
        stmt = stmt.where(ImpactReport.created_at >= since)
    if until is not None:
        stmt = stmt.where(ImpactReport.created_at <= until)
    return stmt


async def find_reports(
    db: AsyncSession,
    user_id: int,
    *,
    is_admin: bool = False,
    affiliation: str = "",
    viewer=None,
    sort: str = "created_at",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
    **filters,
) -> list[ImpactReport]:
    """소유(또는 admin=전사) 리포트를 다축 조건으로 서버에서 필터·정렬 — 슬라이스만.

    필터(kwargs): kind·project(eng_meta OR project_name)·dev_rev·variation·doe·
    kfile_id·focus·doe_strategy·scenario_type·drop_height(±height_tol)·severity·
    min_worst_stress·min_worst_g·has_part·q_text·since·until·external_job_key·config_generation.
    """
    stmt = _find_reports_query(user_id, is_admin=is_admin, affiliation=affiliation, viewer=viewer, **filters)
    col = _REPORT_SORTS.get(sort, ImpactReport.created_at)
    direction = asc if order == "asc" else desc
    stmt = stmt.order_by(col.is_(None), direction(col), ImpactReport.id.desc()).limit(limit).offset(offset)
    return list((await db.execute(stmt)).scalars())


async def report_facets(
    db: AsyncSession, user_id: int, *, is_admin: bool = False, affiliation: str = "", viewer=None
) -> dict:
    """리포트 검색 facet — 어떤 kind·과제·rev·설계안·방향컨셉·초점·심각도가 있나 + 건수.

    목표지향 접근의 '먼저 뭐가 있나' 화면. distinct 값과 개수를 서버 집계로 준다.
    """
    from sqlalchemy import func as _f
    base = _readable_scope(user_id, affiliation, viewer)

    async def _count_by(expr):
        q = select(expr, _f.count()).group_by(expr)
        if not is_admin:
            q = q.where(base)
        rows = (await db.execute(q)).all()
        return [{"value": v, "count": n} for v, n in rows if v is not None]

    return {
        "kind": await _count_by(ImpactReport.kind),
        "project": await _count_by(_f.coalesce(ImpactReport.eng_meta["project"].astext, ImpactReport.project_name)),
        "dev_rev": await _count_by(ImpactReport.eng_meta[("dev_revision", "code")].astext),
        "design_variation": await _count_by(ImpactReport.eng_meta["design_variation"].astext),
        "doe_strategy": await _count_by(ImpactReport.doe_strategy),
        "scenario_type": await _count_by(ImpactReport.scenario_type),
        "focus": await _count_by(ImpactReport.focus),
        "max_severity": await _count_by(ImpactReport.max_severity),
        "drop_height": await _count_by(ImpactReport.drop_height),
    }


def _category_of(case: ImpactCase, kind: str) -> str:
    """케이스의 방향 범주(analyze 코어에 위임). query_facts 등이 참조."""
    return analyze._category_of(case.identity or {}, kind)


async def directional(db: AsyncSession, report: ImpactReport, part_id: int | None = None) -> dict:
    """방향 취약도(범주별 최악) — DB 케이스 로드 후 analyze 코어에 위임(CLI 공유)."""
    cases = list((await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == report.id)
    )).scalars())
    res = analyze.directional(cases, report.kind, report.parts, part_id)
    return {"report_id": report.id, "stress_unit": headline.stress_unit(report.summary, report.sim_params), **res}


async def report_headline(db: AsyncSession, report: ImpactReport, *, user_id: int, affiliation: str = "", viewer=None) -> dict:
    """리포트의 결론(app/reports/headline.py). 같은 세션 · 같은 종류 · 같은 높이의 앞 리포트가 있고 부른 사람이 읽을 수 있으면 그것과도 견준다."""
    cases = list((await db.execute(select(ImpactCase).where(ImpactCase.report_id == report.id))).scalars())
    prev = None
    if report.session_id and report.drop_height is not None:
        prev = (await db.execute(
            select(ImpactReport.id, ImpactReport.label, ImpactReport.project_name, ImpactReport.n_cases, ImpactReport.worst_stress, ImpactReport.worst_g, ImpactReport.summary)
            .where(_readable_scope(user_id, affiliation, viewer), ImpactReport.session_id == report.session_id, ImpactReport.kind == report.kind,
                   ImpactReport.drop_height == report.drop_height, ImpactReport.created_at < report.created_at)
            .order_by(ImpactReport.created_at.desc(), ImpactReport.id.desc()).limit(1))).first()
    previous = prev and {"id": prev.id, "label": prev.label or prev.project_name or prev.id, "n_cases": prev.n_cases, "peak_stress": prev.worst_stress, "peak_g": prev.worst_g,
                         "unit_system": ((prev.summary or {}).get("unit_system") or {}).get("id")}
    return {"report_id": report.id, **headline.headline(report.kind, report.parts, cases, summary=report.summary, sim_params=report.sim_params, findings=report.findings, previous=previous),
            "previous": previous and {k: previous[k] for k in ("id", "label", "n_cases")}}


async def compare_reports(db: AsyncSession, reports: list[ImpactReport]) -> dict:
    """리포트를 견준 결론과 파트별 값(app/reports/compare.py). reports[0] 이 기준이다. 읽을 수 있는지는 부르는 쪽이 본다."""
    cases: dict[str, list] = {r.id: [] for r in reports}
    for c in (await db.execute(select(ImpactCase).where(ImpactCase.report_id.in_(list(cases))).order_by(ImpactCase.id))).scalars():
        cases[c.report_id].append(c)
    return compare.compare([{"id": r.id, "kind": r.kind, "drop_height": r.drop_height, "parts": r.parts, "summary": r.summary, "sim_params": r.sim_params,
                             "cases": cases[r.id]} for r in reports])


# 분석 프리미티브·각도군 코어는 analyze(DB-free)로 옮겼다 — 서비스·CLI 공유. 이름 하위호환 재노출.
_available_metrics = analyze.available_metrics


async def angle_group_stats(
    db: AsyncSession, report: ImpactReport, *,
    metric: str = "peak_stress", part_id: int | None = None,
    category: str | None = None, angle_name: str | None = None,
    near_lon: float | None = None, near_lat: float | None = None,
    tol_deg: float = 15.0, top_parts: int = 5,
) -> dict:
    """특정 각도군의 표준 통계(분포 + 부품별 분해). DB 케이스를 로드해 analyze 코어에 위임한다
    (같은 로직을 CLI 도 공유). 선택 우선순위·스키마는 analyze.angle_group_stats 참조."""
    cases = list((await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == report.id)
    )).scalars())
    res = analyze.angle_group_stats(
        cases, report.kind, report.parts, metric=metric, part_id=part_id,
        category=category, angle_name=angle_name, near_lon=near_lon, near_lat=near_lat,
        tol_deg=tol_deg, top_parts=top_parts)
    return {"report_id": report.id, **res}


async def _report_source(db: AsyncSession, report: ImpactReport) -> tuple[Path, SessionFile]:
    if report.source_file_id is None:
        raise ValueError("원본 리포트 HTML 이 없어 상세를 복원할 수 없습니다.")
    f = await db.get(SessionFile, report.source_file_id)
    if f is None:
        raise ValueError("원본 리포트 파일 레코드가 없습니다.")
    p = storage.abs_path(f.rel_path)
    if not p.exists():
        raise ValueError("원본 리포트 HTML 실물이 없습니다.")
    return p, f


async def _load_html_data(db: AsyncSession, report: ImpactReport) -> tuple[dict, str]:
    """원본 HTML 을 다시 파싱해 임베드 데이터(dict)와 kind 를 돌려준다."""
    p, _f = await _report_source(db, report)
    text = await asyncio.to_thread(p.read_text, encoding="utf-8", errors="replace")
    data = await asyncio.to_thread(parser.extract_embedded_data, text)
    return data, report.kind


async def _load_detail_data(db: AsyncSession, report: ImpactReport, *,
                            case_key: str | None = None,
                            case_index: int | None = None) -> tuple[dict, str]:
    """상세 질의용 데이터. sphere 는 곁파일의 가벼운 본(+ 고른 각도의 시계열), 나머지는 원본.

    가벼운 본에는 `results[i].parts[pid].*_ts` 가 없다 — 시계열이 필요한 자리는 그 각도를 고르거나
    (case_key · case_index) 원본(`_load_html_data`)을 쓴다. 곁파일이 없거나 원본 sha 와 다르면 한 번
    만들고, 만드는 동안 이미 쥔 전체 데이터를 그대로 돌려준다.
    """
    if report.kind != "sphere":
        return await _load_html_data(db, report)
    p, f = await _report_source(db, report)
    meta = await asyncio.to_thread(blockstore.read_meta, p)
    if not blockstore.is_fresh(meta, f.sha256):
        async with _BLOCK_BUILD_LOCK:
            meta = await asyncio.to_thread(blockstore.read_meta, p)
            if not blockstore.is_fresh(meta, f.sha256):
                data, kind = await _load_html_data(db, report)
                try:
                    await asyncio.to_thread(blockstore.write, p, data, f.sha256)
                except OSError as e:
                    logger.warning("report %s: 곁파일을 못 썼다(%s) — 원본으로 답한다", report.id, e)
                return data, kind
    try:
        slim = await asyncio.to_thread(blockstore.load_slim, p)
        n = int(meta.get("n_cases") or 0)
        idx = (meta.get("case_index") or {}).get(case_key) if case_key is not None else case_index
        if idx is not None and -n <= idx < n:
            idx %= n
            heavy = await asyncio.to_thread(blockstore.load_case, p, idx)
            blockstore.merge_case(slim, idx, heavy)
    except (OSError, ValueError, KeyError, IndexError) as e:
        # 곁파일이 깨졌다 — 지우고 원본으로 답한다(다음 질의가 다시 만든다).
        logger.warning("report %s: 곁파일을 못 읽었다(%s) — 지우고 원본으로 답한다", report.id, e)
        await asyncio.to_thread(blockstore.remove, p)
        return await _load_html_data(db, report)
    return slim, report.kind


async def case_energy(db: AsyncSession, report: ImpactReport, case_key: str | None, keys_offset: int = 0) -> dict:
    """케이스 에너지/접촉 상세. deep=에너지밸런스·접촉, sphere/impact=하중경로(최상위 energy_flows). keys_offset 은 상세가 없는
    케이스를 물었을 때 싣는 케이스 열쇠 목록의 쪽 시작."""
    data, kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(parser.case_energy, data, kind, case_key, keys_offset)


async def part_series(db: AsyncSession, report: ImpactReport, case_key: str, part_id: int) -> dict:
    """케이스·파트 시계열(다운샘플). sphere 는 곁파일에서 그 각도만 합쳐 읽는다."""
    data, kind = await _load_detail_data(db, report, case_key=case_key)
    return await asyncio.to_thread(parser.part_series, data, kind, case_key, part_id)


async def part_energy_series(db: AsyncSession, report: ImpactReport, part_id: int | None = None) -> dict:
    """파트별 에너지(IE/KE) 시계열(원본 재파싱) — deep matsum. part_id 로 한정."""
    data, kind = await _load_html_data(db, report)
    return await asyncio.to_thread(parser.part_energy_series, data, kind, part_id)


async def blocks(db: AsyncSession, report: ImpactReport) -> dict:
    """임베드 블록 전수 목록 — `read_by_parser` 로 해석 여부를 숨기지 않는다.

    sphere 는 곁파일을 만들 때 **전체 기준**으로 센 목록을 쓴다(가벼운 본으로 세면 results 가 작게 보인다).
    """
    data, _kind = await _load_detail_data(db, report)
    if report.kind == "sphere":
        p, f = await _report_source(db, report)
        meta = await asyncio.to_thread(blockstore.read_meta, p)
        if blockstore.is_fresh(meta, f.sha256):
            return meta["blocks"]
    return await asyncio.to_thread(parser.list_blocks, data)


async def block(db: AsyncSession, report: ImpactReport, name: str, *,
                path: str | None = None, limit: int | None = None,
                max_bytes: int = 200_000) -> dict:
    """블록 하나(또는 하위 경로)를 꺼낸다 — 무엇이든 끝까지 되짚을 수 있게.

    sphere 의 `results` 는 가벼운 본에 시계열이 없다. `results.<순번>…` 이면 그 각도를 합쳐 읽고,
    `results` 통째면 원본을 읽는다 — 시계열이 조용히 빠진 값을 내지 않는다.
    """
    first = (path or "").split(".")[0]
    if report.kind == "sphere" and name == "results":
        if first.lstrip("-").isdigit():
            data, _kind = await _load_detail_data(db, report, case_index=int(first))
        else:
            data, _kind = await _load_html_data(db, report)
    else:
        data, _kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(parser.get_block, data, name, path, max_bytes, limit)


async def hotspots(db: AsyncSession, report: ImpactReport, *, criterion: str | None = None,
                   part_id: int | None = None, top: int = 20,
                   order: str = "stress_max", case_key: str | None = None) -> dict:
    """핫스팟 군집(deep · sphere) — 파트·판정기준별 공간 군집. sphere 는 각도 런마다 · 포락(envelope) 포함."""
    data, _kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(
        parser.hotspot_clusters, data, criterion=criterion, part_id=part_id,
        top=top, order=order, case_key=case_key)


# ── 핫스팟 계약 꼴(view="contract" · DF-RL8) ─────────────────────────────────────
# 포털 이월 계약 §9 {deck, pid, elem, xyz_mm, frame, quantity, value, unit, time_ms, run} — pyKooCAE(Runner/StudyKpi.py hotspots)와 같은 셈 ·
# 같은 낱말이다(forks D1 (가) — 사용자 확인 전): 자리는 군집 중심 × 단위계 mm 배수(처음 형상 · 결과 틀 — 덱 틀로 다시 재지 않는다), quantity 는
# 기준 이름(plastic_strain → eff_plastic_strain), 값은 덱 단위 그대로 + unit, 시각은 ms 로. 빈 칸이 있으면 까닭(reason) 한 줄.
# 단위계(sphere summary.unit_system — 생성기가 검출했을 때만) → (mm 배수, ms 배수, 응력 단위). ton-mm-ms 는 일관 단위계가 아니라 모른다.
_CONTRACT_UNITS = {"ton-mm-s": (1.0, 1e3, "MPa"), "mm-t-s": (1.0, 1e3, "MPa"), "g-mm-ms": (1.0, 1.0, "MPa"),
                   "kg-mm-ms": (1.0, 1.0, "GPa"), "SI": (1e3, 1e3, "Pa"), "si": (1e3, 1e3, "Pa")}
_CONTRACT_QUANTITY = {"plastic_strain": "eff_plastic_strain"}
_CONTRACT_DIMENSIONLESS = {"eff_plastic_strain", "plastic_strain", "strain"}


def _contract_units(report: ImpactReport) -> tuple[tuple[float, float, str] | None, str | None]:
    us = (report.summary or {}).get("unit_system")
    if not isinstance(us, dict):
        return None, "리포트에 단위계 기록이 없습니다 — 자리 · 시각을 mm · ms 로 바꾸지 못했습니다(null)"
    if not us.get("detected"):
        return None, "생성기가 단위계를 검출하지 못했습니다 — 자리 · 시각을 mm · ms 로 바꾸지 못했습니다(null)"
    u = _CONTRACT_UNITS.get(str(us.get("id")))
    return (u, None) if u else (None, f"단위계 {us.get('id')!r} 의 mm · ms 배수를 모릅니다 — 자리 · 시각은 null 입니다")


async def hotspots_contract(db: AsyncSession, report: ImpactReport, *, criterion: str | None = None,
                            part_id: int | None = None, top: int = 20, case_key: str | None = None) -> dict:
    """핫스팟 군집을 이월 계약 §9 꼴로 — 양 하나(von_mises 먼저 · 기준을 주면 그 양)의 |값| 큰 차례로 top 개. deck 은 리포트의 원본 K 파일
    ref(허브가 StepForge 덱 등록으로 바꿔 넣는다). 기준은 리포트 낱말(plastic_strain)도 계약 낱말(quantities 의 eff_plastic_strain)도 받는다 —
    군집은 다 읽고 계약 낱말로 견준다(검토 D11 — quantities 값으로 다시 부르면 리포트 낱말로만 걸러 빈 목록이었다)."""
    data, _kind = await _load_detail_data(db, report)
    got = await asyncio.to_thread(parser.hotspot_clusters, data, criterion=None, part_id=part_id, top=0,
                                  order="stress_max", case_key=case_key)
    kf = await db.get(SessionFile, report.source_kfile_id) if report.source_kfile_id else None
    deck = {"session_id": kf.session_id, "file_id": kf.id, "sha256": kf.sha256} if kf is not None else None
    units, unit_why = _contract_units(report)
    base = report.external_job_key or f"report:{report.id}"
    sphere = report.kind == "sphere" or got.get("kind") == "sphere"
    # 양 하나만 — pyKooCAE(StudyKpi.hotspots)처럼 von_mises 먼저, 없으면 첫 양(차례는 이름순). 기준을 주면 그 양(검토 D11 — 실제 sphere 고정본에서
    # x_tension · max_shear 가 |값| 차례로 섞여 단위가 다른 줄이 한 목록이 됐다)
    quantities = sorted({_CONTRACT_QUANTITY.get(c.get("criterion"), c.get("criterion")) for c in got.get("clusters") or []
                         if c.get("criterion") and c.get("stress_max") is not None})
    chosen = (_CONTRACT_QUANTITY.get(criterion, criterion) if criterion
              else "von_mises" if "von_mises" in quantities else (quantities[0] if quantities else None))
    rows = []
    for c in got.get("clusters") or []:
        value = c.get("stress_max")
        if value is None:
            continue
        q = _CONTRACT_QUANTITY.get(c.get("criterion"), c.get("criterion"))
        if q != chosen:
            continue
        why = []
        # 자리는 비운다(사용자 결정 12-22 「좌표를 비운다」) — 군집 중심은 결과 틀이고 덱의 처음 자리와 같은지 확인하지 못했는데 frame initial 로 단언했다.
        # 받는 쪽(StepForge)은 좌표만 온 줄을 PID 상자로만 가려 다른 면에 이을 수 있다. frame 은 계약 기본값 그대로 — initial 이 아니면 요소 번호가 있는 줄도 거절된다
        why.append("자리를 비웠습니다 — 군집 중심은 결과 틀" + ("(각도 런)" if sphere else "")
                   + "이라 덱의 처음 자리와 같은지 확인하지 못했습니다" if c.get("center") else "군집 중심이 없습니다")
        if units is None:
            why.append(unit_why or "단위계를 모릅니다")
        elem = c.get("peak_element_id")
        if elem is None:
            why.append("요소 번호 없음 — sphere 압축 리포트에는 실리지 않습니다(같은 런의 deep 산출에서)" if sphere
                       else "요소 번호 없음 — 이 군집에 피크 요소가 실리지 않았습니다")
        if deck is None:
            why.append("리포트에 묶인 원본 K 파일이 없습니다 — deck 은 허브가 채웁니다")
        t = c.get("peak_time")
        rows.append({"deck": deck, "pid": c.get("part_id"), "elem": elem, "xyz_mm": None, "frame": "initial", "quantity": q,
                     "value": value, "unit": "-" if q in _CONTRACT_DIMENSIONLESS else (units[2] if units else None),
                     "time_ms": float(f"{float(t) * units[1]:.9g}") if (units and t is not None) else None,
                     "run": f"{base}/{c['case_key']}" if sphere and c.get("case_key") else base,
                     "reason": " · ".join(why)})
    # 차례는 군집 읽기가 이미 |값| 큰 차례다(order="stress_max" — 절대값)
    out = {"view": "contract", "kind": report.kind, "available": bool(got.get("available")), "quantity": chosen, "quantities": quantities,
           "hotspots": rows[:top], "total": len(rows), "truncated": len(rows) > top}
    if not got.get("available"):
        out["note"] = got.get("note")
    return out


async def contact_profile(db: AsyncSession, report: ImpactReport, *, metric: str = "pf", top: int = 30,
                          case_key: str | None = None, matrix: bool = False,
                          axis_top: int | None = None) -> dict:
    """파트쌍 × 각도(위치) 접촉 스칼라(sphere · impact)."""
    data, kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(
        parser.contact_profile, data, kind, metric=metric, top=top, case_key=case_key,
        matrix=matrix, axis_top=axis_top)


async def behavior_clusters(db: AsyncSession, report: ImpactReport) -> dict:
    """거동 아키타입 군집(impact)."""
    data, _kind = await _load_html_data(db, report)
    return await asyncio.to_thread(parser.behavior_clusters, data)


async def analytics(db: AsyncSession, report: ImpactReport, block_name: str | None = None) -> dict:
    """큰 분석 블록 요약 — 생성기 `summary` 를 그대로 올린다(다시 계산하지 않는다)."""
    data, _kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(parser.analytics_summary, data, block_name)


def media_list(report: ImpactReport, *, case_key: str | None = None,
               kind: str | None = None, role: str | None = None,
               images_only: bool = False) -> dict:
    """리포트에 붙은 결과 이미지·영상 목록 — DB 칸만 읽는다(재파싱 없음).

    ★`can_llm_view` 를 그대로 낸다. 모델은 png/jpeg/gif/webp 를 보고 **mp4 는 못 본다** —
    그 구분을 숨기면 "영상을 보여 줬는데 못 봤다" 가 된다.
    """
    rows = list(report.media or [])
    total = len(rows)
    if case_key:
        rows = [r for r in rows if r.get("case_key") == case_key]
    if kind:
        rows = [r for r in rows if r.get("kind") == kind]
    if role:
        rows = [r for r in rows if r.get("role") == role]
    if images_only:
        rows = [r for r in rows if r.get("can_llm_view")]
    cases = sorted({r.get("case_key") for r in (report.media or []) if r.get("case_key")})
    out = {
        "report_id": report.id,
        "kind": report.kind,
        "n_total": total,
        "n_returned": len(rows),
        "n_images": sum(1 for r in rows if r.get("can_llm_view")),
        "n_videos": sum(1 for r in rows if not r.get("can_llm_view")),
        "cases_with_media": cases,
        "filter": {"case_key": case_key, "kind": kind, "role": role,
                   "images_only": images_only},
        "media": rows,
    }
    if not total:
        out["note"] = ("이 리포트에는 붙은 그림이 없습니다 — 결과 이미지는 HTML 안에 없고 **옆에 "
                       "딸린 파일**이라, 리포트를 번들(.zip/.tar.gz)로 올려야 함께 들어옵니다")
    return out


async def geometry(db: AsyncSession, report: ImpactReport) -> dict:
    """공간 컨텍스트(부품 위치 시각화용). impact=디바이스 외곽선+파트 footprint."""
    data, kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(parser.extract_geometry, data, kind)


async def scatter(db: AsyncSession, report: ImpactReport, *, metric: str = "peak_stress",
                  part_id: int | None = None) -> dict:
    """방향 섭동 산포 분석(sphere) — 각도와 스칼라만 쓴다."""
    data, kind = await _load_detail_data(db, report)
    return await asyncio.to_thread(parser.scatter_analysis, data, kind, metric=metric, part_id=part_id)


async def delete_report(db: AsyncSession, report: ImpactReport) -> None:
    # 원본 HTML + scenario.json SessionFile 도 함께 정리(있으면). K파일은 모델
    # 자산이라 남긴다(다른 리포트가 참조 가능).
    # 해석 온톨로지 꾸러미 파일(`ontology/<리포트 id>/…`)도 이 리포트의 것이라 함께 지운다 — 예전에는 세션에 남았다(검토 2차 11-11).
    # 리포트 행을 먼저 잠근다 — 커밋 전인 꾸러미 붙이기가 있으면 그것이 굳은 뒤에 파일을 읽어 그 파일까지 지우고, 그 뒤에 온 붙이기는
    # 잠글 행이 없어 404 다(`bridges.lock_report`). 이미 지워졌으면 할 일이 없다.
    try:
        await bridges.lock_report(db, report.id)
    except bridges.ReportGone:
        return
    sources = []
    for fid in (report.source_file_id, report.scenario_file_id):
        if fid is None:
            continue
        f = await db.get(SessionFile, fid)
        if f is not None:
            sources.append(storage.abs_path(f.rel_path))
            await db.delete(f)
    packages = []
    for f in (await db.execute(select(SessionFile).where(
            SessionFile.session_id == report.session_id,
            SessionFile.filename.like(f"ontology/{report.id}/%")))).scalars().all():
        packages.append(storage.abs_path(f.rel_path))
        await db.delete(f)
    session = await db.get(Session, report.session_id)
    place = storage.session_abs_dir(session.user_id, session.id) / "ontology" / report.id if session is not None else None
    await db.delete(report)
    await db.commit()
    # 디스크 파일은 커밋이 굳은 뒤에 지운다 — 커밋이 깨지면 리포트 · 파일 행이 그대로라 파일도 그대로여야 한다(예전에는 먼저 지워 행만
    # 남았고, 같은 바이트를 다시 붙여도 「이미 실은 꾸러미」 라 파일이 돌아오지 않았다 — 검토 3차 11-14 결함 10. 원본 HTML · 시나리오도 같다).
    # 리포트가 지워졌으니 그 자리에 새 꾸러미가 올 일은 없다 — 꾸러미 자리(`ontology/<리포트 id>/`)는 빈 폴더 · 행 없는 남은 것째 지운다.
    for p in sources:
        try:
            blockstore.remove(p)            # 곁파일(sphere 상세 질의용)도 같이
            p.unlink(missing_ok=True)
        except OSError:
            pass
    for p in packages:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    if place is not None:
        shutil.rmtree(place, ignore_errors=True)


def _bump(slot: dict, value, case_key: str) -> None:
    if value is not None and (slot["value"] is None or value > slot["value"]):
        slot["value"] = value
        slot["case_key"] = case_key


def _isint(v) -> bool:
    try:
        int(v)
        return True
    except (TypeError, ValueError):
        return False


async def _link_revision(db, report) -> None:
    """`eng_meta` 로 개발 개정에 잇는다. **실패가 인제스트를 죽이지 않는다.**

    리포트가 들어오는 길은 여럿이고(업로드 · 번들 · MCP) 과제 메타는 **선택**이다. 여기서
    예외를 올리면 메타를 안 채운 리포트가 **아예 안 들어온다** — 그것이 훨씬 비싸다.
    흠은 로그로만 남긴다(화면은 `ontology.services.mismatch` 가 따로 말한다).

    어디에 잇는지는 `ontology.services.link_from_eng_meta` 가 정한다 — 자동 잇기와 **같은 판정**이다(11-12). 허브가 아는 이름이 과제
    하나로 풀리면 그 과제의 판에, 하나로 정해지지 않으면 잇지 않고(`undecided` — 거절로 로그에 남고, 반입 뒤 잇기 · 미리 보기가 그
    이름을 후보 · 못 붙임으로 보인다), 허브가 모르는 이름은 수동 메타 글자 그대로 잇는다. 과제·개정 기능이 꺼져 있으면 판정 없이 어느
    이름이든 글자 그대로 잇는다.
    """
    from app.modules.ontology import services as onto
    # 리포트(인제스트) · 메타 고침(PATCH)은 바깥 트랜잭션에 먼저 굳히고 잇기만 저장점에 넣는다 — 잇기가 깨져도 그 저장점만 되감겨
    # 부르는 쪽의 커밋이 살아 있다(재검토 11-12 rr1 — 예전엔 예외를 삼키고도 세션이 되감김 대기라 커밋이 깨져 리포트째 잃었다).
    await db.flush()
    try:
        async with db.begin_nested():
            got = await onto.link_from_eng_meta(db, report)
    except Exception:                       # noqa: BLE001
        logger.exception("개정 잇기 실패 — report %s", report.id)
        return
    if not got.get("ok") and got.get("error") != "nothing_to_link":
        logger.warning("개정 잇기 거절 — report %s: %s", report.id, got.get("detail"))


# ── 렌더 결과(C-11) — SceneForge 가 그린 mp4 · 정지 화면을 리포트에 더한다 ─────────────────────────
def _render_media_entry(f: SessionFile, o: dict, checked: dict, meta: dict, prefix: str, rid: str) -> dict:
    """렌더 출력 하나 → 리포트 미디어 항목(번들 미디어와 같은 칸 + render_id · render)."""
    return {
        "path": prefix + o["file"], "stored_as": f.filename, "file_id": f.id, "bytes": len(o["data"]),
        "sha256": o["sha256"].lower(),
        "kind": "video" if o["kind"] == "mp4" else "image",
        "can_llm_view": o["kind"] == "still",          # 모델은 영상을 못 본다
        "case_key": checked["case_key"],
        "set_name": (meta.get("template") or {}).get("id") if isinstance(meta.get("template"), dict) else None,
        "set_title": meta.get("deform_label"),
        "role": "render", "face": None, "declared": False, "render_id": rid,
        # 화면이 영상 옆에 글로 보일 것 — 글씨는 영상에도 새겨져 있다(SceneForge)
        "render": {**{k: o.get(k) for k in ("width", "height", "fps", "frames", "time_window_ms", "slowmo", "time_ms")},
                   "mode": meta.get("mode"), "deform_scale": meta.get("deform_scale"),
                   "notice": meta.get("notice"), "frame": meta.get("frame")},
    }


async def attach_render(db: AsyncSession, report: ImpactReport, raw: bytes) -> dict:
    """SceneForge 렌더 결과 zip(`render_result.json` + 출력)을 리포트에 **더한다**.

    번들 반입의 `attach_media` 와 달리 기존 미디어를 지우지 않는다(반입 규칙 10-29 합의).
    - 검사(`render_result.check`)에 걸리면 RenderResultError — 아무것도 저장하지 않는다(전부 아니면 전무).
    - 같은 render_id · 같은 출력(sha)이면 그대로 둔다(멱등). 출력이 다르면 그 렌더의 옛 파일 · 항목만 바꾼다.
    - 같은 render_id 가 성공 · 실패를 바꿔 오면 거절한다(한 렌더는 한 결과다).
    - `ok: false` 는 그림 없이 렌더 기록(`report.renders`)에만 남긴다.
    """
    from datetime import datetime, timezone

    result, files = render_result.unzip(raw)
    case_keys = set((await db.execute(
        select(ImpactCase.case_key).where(ImpactCase.report_id == report.id))).scalars())
    checked = render_result.check(result, files, report_id=report.id, case_keys=case_keys)
    rid = checked["render_id"]
    meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
    prior = next((r for r in (report.renders or []) if r.get("render_id") == rid), None)
    if prior is not None and bool(prior.get("ok")) != checked["ok"]:
        raise render_result.RenderResultError(
            f"같은 render_id({rid})가 다른 결과로 왔습니다(전 {'성공' if prior.get('ok') else '실패'}) — 한 렌더는 한 결과입니다")
    prefix = f"renders/{rid}/"
    new_sig = sorted((prefix + o["file"], o["sha256"].lower()) for o in checked["outputs"])
    old_media = [m for m in (report.media or []) if m.get("render_id") == rid]
    if prior is not None and sorted((m.get("path"), m.get("sha256")) for m in old_media) == new_sig:
        return {"render_id": rid, "ok": checked["ok"], "already": True, "stored": 0,
                "media_total": len(report.media or []), "warnings": prior.get("warnings") or []}

    session = await db.get(Session, report.session_id)
    if session is None:
        raise render_result.RenderResultError("리포트의 세션을 찾지 못했습니다")
    # 그 렌더의 옛 파일을 걷어 낸다 — 남겨 두면 저장 함수가 이름을 `_1` 로 피해 가며 쌓인다
    for f in (await db.execute(select(SessionFile).where(
            SessionFile.session_id == session.id, SessionFile.filename.like(prefix + "%")))).scalars().all():
        await sess_svc.delete_file(db, f)

    added: list[dict] = []
    stored: list[SessionFile] = []
    try:
        for o in checked["outputs"]:
            f = await sess_svc.add_uploaded_file(db, session, filename=prefix + o["file"], raw=o["data"], kind="media")
            stored.append(f)
            added.append(_render_media_entry(f, o, checked, meta, prefix, rid))
        if checked["ok"]:
            # 출처 — 받은 render_result.json 도 그 렌더 자리에 둔다
            stored.append(await sess_svc.add_uploaded_file(
                db, session, filename=prefix + render_result.RESULT_NAME,
                raw=json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8"), kind="generated"))
    except Exception:
        # 저장 도중 깨지면(디스크 등) 이번에 넣은 파일을 걷어 낸다 — 반쯤 붙은 렌더를 남기지 않는다
        for f in stored:
            await sess_svc.delete_file(db, f)
        raise

    warnings = [str(w) for w in (result.get("warnings") or [])]
    inputs = meta.get("inputs") if isinstance(meta.get("inputs"), dict) else {}
    if inputs.get("c3_manifest_sha256"):
        # 지어내지 않는다 — DynaForge 가 C-3 manifest 를 아직 내지 않아 맞춰 볼 정본이 없다
        warnings.append("C-3 manifest 를 DynaForge 가 아직 내지 않아 그 sha256 을 대조하지 못했습니다")
    elif inputs.get("s1_sha256"):
        # 임시 `inputs.s1`(SceneForge 10-30 — manifest 꼴이 정해지기 전)로 S1 을 바로 읽어 그렸다. 대조할 manifest 가 없다는
        # 것은 같으니 같은 규칙(계약 6항)으로 말한다 — 어느 S1 인지는 `inputs.s1_sha256` 에 남는다
        warnings.append("C-3 manifest 없이 S1 을 바로 읽어 그렸습니다(임시 inputs.s1) — manifest 로 대조하지 못했습니다")
    entry = {
        "render_id": rid, "request_id": result.get("request_id"), "ok": checked["ok"],
        "reason": result.get("reason"), "warnings": warnings, "case_key": checked["case_key"],
        "created_at": meta.get("created_at"), "received_at": datetime.now(timezone.utc).isoformat(),
        "mode": meta.get("mode"), "deform_scale": meta.get("deform_scale"),
        "outputs": [{"file": o["file"], "kind": o["kind"], "bytes": len(o["data"]), "sha256": o["sha256"].lower()}
                    for o in checked["outputs"]],
        "renderer": meta.get("renderer"), "inputs": inputs or None,
    }
    report.media = [m for m in (report.media or []) if m.get("render_id") != rid] + added
    report.renders = [r for r in (report.renders or []) if r.get("render_id") != rid] + [entry]
    await db.commit()
    return {"render_id": rid, "ok": checked["ok"], "already": False, "stored": len(added),
            "media_total": len(report.media), "warnings": warnings}


# ── 해석 온톨로지(cae_*) — 후처리 꾸러미를 캠페인 수준 행으로 싣는다(사용자 결정 10-31 (가), 계획 cae-ontology-1031) ──────
class OntoAttachError(RuntimeError):
    """꾸러미는 검사를 통과했는데 싣는 쓰기가 깨졌다(DB · 디스크). 까닭은 짧은 꼴(`bridges.short_error` — 전문은 서버 로그). 꾸러미 탓이
    아니므로 OntoPackageError(422)와 가른다.

    - `unknown` 거짓 — 되감았고 이번 디스크 파일을 지웠다. 옛 행 · 옛 파일 · 요약은 그대로다. ★굳히다 깨진 그 틈에 다른 붙이기가 굳었으면
      이번 디스크 파일을 지우지 않는다(뒤의 붙이기가 같은 자리를 다시 썼을 수 있다) — 그때 실려 있는 것은 그 붙이기의 꾸러미다.
    - `unknown` 참 — 굳히다(COMMIT) 깨졌고 리포트를 다시 읽지도 못해 **실렸는지 모른다**. 이번 디스크 파일을 지우지 않았다(굳었으면 새 파일
      행이 그 파일을 가리킨다). 글 맨 앞에 그 사실을 적는다 — 짧은 꼴(`short_error`)로 잘려도 남는다. 부르는 쪽은 이때 「아무것도 안
      바꿨다」 고 말하면 안 된다."""

    def __init__(self, why: str, *, unknown: bool = False):
        super().__init__(f"실렸는지 모릅니다(굳히다 깨졌고 다시 읽지 못했습니다) — {why}" if unknown else why)
        self.unknown = unknown


def _package_dest(session: Session, filename: str) -> tuple[str, Path, int]:
    """꾸러미 파일 자리를 잡는다 → (세션 안 상대 경로 · 디스크 경로 · 쓰기로 연 fd). 지문별 자리라 보통 비어 있다. 예전 실패가 남긴 디스크
    파일이 있거나 그 이름을 남(올리기)이 잡았으면 옆 이름을 쓴다 — 올리기와 같게 O_EXCL 로 만들어 잡는다(`storage.reserve_name`). 예전엔
    `exists()` 로 고르고 나중에 써서 그 사이 같은 이름을 잡은 올리기의 파일을 덮을 수 있었다(고침 커밋 적대 검토 12-04 RVX5). 잡은 자리의
    파일은 이 붙이기가 만든 것이다 — 비어 있는 채로 깨지면 아래 정리가 지운다."""
    sess_dir = storage.ensure_session_dir(session.user_id, session.id)
    return storage.reserve_name(sess_dir, storage.safe_relpath(filename))


def _drop_package_file(dest: Path, *, folder: bool) -> None:
    """실패한 붙이기가 이번에 쓴 꾸러미 파일을 지운다 — 못 지우면(권한 · 입출력) 경고 로그 한 줄로 두고 올리지 않는다(치우기의 오류가
    원래 까닭을 가리지 않게 — 다음 판 목록 11-15). `folder` 면 비게 된 지문 폴더도 — 리포트 행 잠금을 쥔 동안에만 준다(그 폴더에 쓰는
    붙이기는 모두 그 잠금 아래에서 쓴다. 잠금이 풀린 뒤에 지우면 뒤의 붙이기가 만든 폴더를 쓰기 직전에 걷을 수 있다)."""
    try:
        dest.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("꾸러미 파일을 못 지웠다(%s) — %s", bridges.short_error(exc), dest.name)
        return
    if folder:
        try:
            dest.parent.rmdir()             # 비었을 때만 — 다른 파일이 있으면 그대로
        except OSError:
            pass


def _package_intact(row: SessionFile | None) -> bool:
    return row is not None and storage.abs_path(row.rel_path).is_file()


ROWLESS_PACKAGE_MIN_AGE_S = 3600        # 행 없는 꾸러미 파일을 쓸 나이 — 1시간(사용자 결정 12-03 8b)
REREAD_LOCK_TIMEOUT = "10s"             # 굳히다 깨진 붙이기가 다시 읽기 전에 리포트 행을 다시 잠그며 기다리는 한도(사용자 결정 12-03 8c)


async def _settled_reread(db: AsyncSession, report: ImpactReport, rid: str) -> bool:
    """굳히는 문장(COMMIT)을 보낸 뒤 깨진 붙이기의 다시 읽기 — 리포트 행을 `REREAD_LOCK_TIMEOUT` 한도로 다시 잠그고(되감은 뒤라 새
    트랜잭션이다) 읽는다(사용자 결정 12-03 8c). 그 굳히기가 서버에서 아직 돌면(응답만 잃었다 · 연결이 먼저 끊겼다) 그것이 리포트 행 잠금을
    쥐고 있다 — 끝날 때까지(굳든 되감기든) 기다렸다가 읽는다. 바로 읽으면 굳기 전 요약을 보고 「굳지 않았다」 로 읽어 이번 파일을 지운 뒤
    굳을 수 있었다(굳은 요약이 없는 파일을 가리킨다). 한도 안에 못 잠그거나 리포트가 그사이 지워졌으면 다시 읽지 못한 것이다(거짓 —
    부르는 쪽이 「실렸는지 모른다」 로 답하고 파일을 지우지 않는다). 읽은 뒤 그 트랜잭션을 굳혀 잠금을 바로 놓는다(쓴 것이 없다 — 세션은
    굳혀도 객체를 만료하지 않는다). 쥔 채 돌아가면 부르는 쪽이 끝내기 전까지 그 리포트를 고치는 다른 길이 기다렸다."""
    from sqlalchemy import text
    try:
        await db.execute(text("select set_config('lock_timeout', :v, true)"), {"v": REREAD_LOCK_TIMEOUT})
        await bridges.lock_report(db, rid)
        fresh = await bridges.reread(db, report, rid)
        await db.commit()
    except Exception:                       # noqa: BLE001 — 한도 · 지워짐 · 끊김 — 다시 읽지 못한 것이다(원래 실패를 가리지 않는다)
        logger.warning("리포트 %s 를 다시 잠그지 못했다 — 굳었는지 모른다", rid, exc_info=True)
        try:
            await db.rollback()
        except Exception:                   # noqa: BLE001
            pass
        return False
    return fresh


def _sweep_rowless_packages(place: Path, rows: list[SessionFile]) -> None:
    """리포트의 꾸러미 자리(`ontology/<리포트 id>/`)에서 가리키는 파일 행이 없는 파일을 지운다 — `ROWLESS_PACKAGE_MIN_AGE_S` 넘은 것만.
    부르는 쪽이 리포트 행 잠금을 쥔다(이 자리에 쓰는 붙이기는 모두 그 잠금 아래에서 쓴다).

    행 없는 파일은 굳었는지 모르는 붙이기가 둔 것이다(굳히다 깨졌는데 그 틈에 다른 붙이기가 굳었다 — RF-A-1 · 다시 읽기 전에 굳지 않았다).
    갓 생긴 것은 잠금이 풀린 뒤 제 파일을 치우는 중인 붙이기의 것일 수 있어 나이로 거른다 — 그 붙이기는 제 것만 지운다(사용자 결정 12-03
    8b 「리포트 잠금 아래 1시간 넘은 것만」). 못 지우면 그대로 둔다(다음 붙이기가 다시 본다)."""
    if not place.is_dir():
        return
    import time
    kept = {storage.abs_path(f.rel_path).resolve() for f in rows}
    cutoff = time.time() - ROWLESS_PACKAGE_MIN_AGE_S
    for p in place.rglob("*"):
        try:
            if p.is_file() and p.resolve() not in kept and p.stat().st_mtime < cutoff:
                p.unlink()
        except OSError:
            pass


async def attach_ontology(db: AsyncSession, report: ImpactReport, raw: bytes, *, filename: str = "") -> dict:
    """후처리 온톨로지 꾸러미(`dynaforge.onto_package`)를 리포트에 싣는다. 검사(`onto_package.check`)에 걸리면 OntoPackageError —
    아무것도 바꾸지 않는다(전부 아니면 전무).

    - 짝 — 꾸러미가 적은 HTML 지문이 리포트 원본 HTML 과 같아야 하고, 종류가 같아야 하고, 런 키가 리포트 각도와 맞아야 한다.
    - 캠페인 수준만 행으로(campaign · part · contact · load_path · finding · hotspot). 런 · 파트 응답의 정본은 impact_cases 다.
    - 다시 실으면 그 리포트의 행 · 선을 통째로 바꾼다(정본은 리포트, 꾸러미는 거기서 다시 만든다) — 코어 다리의 **사람 선만 남긴다**.
      같은 바이트면 행은 그대로 둔다(멱등) — 그 꾸러미의 파일 행 · 디스크 파일이 온전할 때만. 없어졌으면 다시 싣는다.
    - 끝에 코어 다리(`bridges` — cae_part → part · cae_finding → failure_mode · cae_campaign → analysis_method, core-link SRC-08)를
      지금 거울로 다시 짓는다(같은 바이트여도). 셈은 요약의 `bridges` 에 — 다리가 깨져도 꾸러미는 실린다(`bridges.error`).
    - 꾸러미 파일은 리포트 세션에 둔다 — 하중 전달(런 × 접촉)은 거기에만 있다. 옛 파일 **행**은 새 행과 한 트랜잭션에서 지우고, 옛 디스크
      파일은 굳힌 뒤에 지운다 — 잠근 때 디스크에 있던 것만. 예전에는 행도 굳힌 뒤(잠금이 풀린 뒤)에 지웠다 — 겹친 붙이기가 아직 보이는 옛
      행을 지난 꾸러미로 읽고, 그 행의 경로에 다시 쓴 새 파일을 정리가 지웠다(둘 다 ok 를 받고 디스크에 파일이 없었다 — 검토 3차 11-14).
    - ★한 리포트의 붙이기는 **리포트 행 잠금 아래 한 트랜잭션**이다 — 꾸러미 파일 행 · 해석 행 · 요약 · 다리(저장점)를 한 번에 굳힌다.
      잠근 뒤 요약을 다시 읽어 「이미 실었다」 를 정한다 — 잠그기 전에 읽은 요약으로 정하면 그사이 다른 꾸러미가 붙은 것을 놓치고 옛
      요약을 `already` 로 돌려줬다(검토 2차 11-11 항목 4). 리포트가 그사이 지워졌으면 `bridges.ReportGone`(→ 404, 아무것도 안 썼다).
      쓰기가 깨지면 되감고 리포트 객체를 다시 읽어 둔 뒤 이번 디스크 파일을 지우고 `OntoAttachError` — 예전에는 깨진 커밋 뒤 만료된
      객체를 읽다 PendingRollbackError 가 나 정리가 돌지 않았고 파일 행 · 디스크 파일이 남았다(검토 2차 항목 2).
    - ★굳히는 문장(COMMIT)에서 깨지면 굳었는지 모른다(서버는 굳혔는데 응답만 잃을 수 있다) — 다시 읽은 요약이 가리키는 파일 행으로
      가른다. 다시 읽기 전에 리포트 행을 짧은 한도로 다시 잠가 서버에서 아직 도는 굳히기가 끝나기를 기다린다(`_settled_reread` — 사용자
      결정 12-03 8c). 이번 파일 행이면 **굳은 것**이라 여느 붙이기처럼 답하고, 붙이기 전 그대로면 굳지 않은 것이라 위와 같다. 다시 읽지도
      못하면(한도를 넘겼다 · 지워졌다 · 끊겼다) 이번 디스크 파일을 지우지 않고 `OntoAttachError(unknown=True)`. 예전에는 굳은 새 행이 가리키는 새 파일을 지우고 「아무것도 바꾸지
      않았다」 로 답했다 — 같은 꾸러미를 다시 붙여도 「이미 실었다」 라 파일이 돌아오지 않았다(검토 3차 11-14 결함 7).
    - ★실패한 붙이기가 지우는 것은 **이번에 쓴 것이 분명한 파일뿐**이다(재검토 11-15 RF-A-1). 되감기 전에 그 자리에 파일이 없었으면(쓰기가
      파일을 만들지 못하고 깨졌다) 지우지 않는다 — 되감은 뒤 그 빈 자리에 선 파일은 뒤의 붙이기 것이다. 굳히다 깨졌는데 다시 읽은 요약이
      이번 것도 붙이기 전 것도 아니면 그 틈에 다른 붙이기가 굳은 것이다 — 답은 같은 `OntoAttachError` 이되 지우지 않는다. 이번 것이 굳었다가
      바뀐 것이면 그 붙이기가 이 파일을 옛 파일로 걷었고 뒤의 붙이기가 같은 자리를 다시 썼을 수 있다(예전에는 지워서 뒤의 붙이기가 굳힌
      꾸러미의 파일이 사라졌고, 같은 꾸러미를 다시 붙여도 「이미 실었다」 라 돌아오지 않았다). 이번 것이 굳지 않았던 것이면 행 없는 파일
      하나가 남는다 — 1시간이 지나면 다음 붙이기가 리포트 잠금 아래에서 쓴다(`_sweep_rowless_packages` · 사용자 결정 12-03 8b). 굳히는 문장을 보내기 전에 깨지거나 끊긴(`CancelledError`) 붙이기는 잠금을 쥔 채
      이번 파일과 비게 된 지문 폴더를 걷고, 파일을 못 지워도(권한 · 입출력) 원래 까닭을 올린다.
    """
    import hashlib
    from datetime import datetime, timezone

    try:
        pkg = json.loads(raw)
    except ValueError as exc:
        raise onto_package.OntoPackageError(f"꾸러미를 JSON 으로 읽지 못했습니다: {exc}")
    sha = hashlib.sha256(raw).hexdigest()
    rid, sid = report.id, report.session_id
    # 잠금 차례 — 세션 행(KEY SHARE) → 리포트 행(FOR UPDATE). 꾸러미 파일 행의 FK 검사가 세션 행을 잡는데, 리포트를 잠근 뒤에 잡으면
    # 세션 지우기(세션 행 → 연쇄로 리포트 행)와 거꾸로 엇갈려 교착한다. 세션 지우기와 같은 차례로 먼저 잡는다.
    # read=True 와 함께여야 FOR KEY SHARE 다 — key_share 만 주면 FOR NO KEY UPDATE(붙이는 동안 세션 고치기가 기다린다 · 최종 검토 12-04)
    await db.execute(select(Session.id).where(Session.id == sid).with_for_update(read=True, key_share=True))
    await bridges.lock_report(db, rid)
    await db.refresh(report, attribute_names=["ontology"])
    prior = report.ontology if isinstance(report.ontology, dict) else None
    if prior and prior.get("sha256") == sha and _package_intact(
            await db.get(SessionFile, prior["file_id"]) if isinstance(prior.get("file_id"), int) else None):
        # 행은 그대로 — 다리만 지금 거울 · 별칭으로 다시 짓는다(거울이 바뀐 뒤 다시 붙이면 규칙 선이 맞춰진다). 잠근 채로 짓고 커밋한다.
        # 그 꾸러미의 파일 행이 없거나 디스크 파일이 없으면 아래로 내려가 다시 싣는다 — 예전엔 `already` 라 파일이 돌아오지 않았다
        # (다음 판 목록 11-15 — 세션 파일 지우기 · 밖에서 지운 파일)
        return {**prior, "bridges": await bridges.rebuild_after_attach(db, report), "already": True}
    src = await db.get(SessionFile, report.source_file_id) if report.source_file_id is not None else None
    case_keys = set((await db.execute(
        select(ImpactCase.case_key).where(ImpactCase.report_id == rid))).scalars())
    checked = onto_package.check(pkg, report_id=rid, report_kind=report.kind,
                                 html_sha256=src.sha256 if src is not None else None, case_keys=case_keys)
    session = await db.get(Session, sid)
    if session is None:
        raise onto_package.OntoPackageError("리포트의 세션을 찾지 못했습니다")
    base = f"ontology/{rid}/"
    # 잠근 뒤에 읽는다 — 이 리포트의 꾸러미 파일 행은 이 잠금 아래에서만 생기고 사라진다(아래에서 새 행과 함께 지운다). 여기 보이는 것은 모두
    # 지난 꾸러미의 것이다
    old_files = list((await db.execute(select(SessionFile).where(
        SessionFile.session_id == sid, SessionFile.filename.like(base + "%")))).scalars().all())
    # 굳힌 뒤 디스크에서 지울 옛 파일 — 지금 디스크에 있는 것만. 있는 자리는 뒤에 오는 붙이기가 다시 쓰지 않으므로(`_package_dest` 가 옆 이름을
    # 쓴다) 늦게 지워도 새 파일을 건드리지 않는다. 행만 있고 파일이 없는 자리는 이번이나 뒤의 붙이기가 다시 쓸 수 있어 지우지 않는다.
    old_paths = [p for f in old_files if (p := storage.abs_path(f.rel_path)).is_file()]
    # 빈 지문 폴더 — 앞 붙이기들이 옛 파일을 지우고 남긴 것(잠금이 풀린 뒤라 거기서는 못 걷는다). 이 잠금 아래에서는 이 리포트의 꾸러미 자리에
    # 쓰는 다른 붙이기가 없어 걷어도 된다. 그 앞에 행 없는 꾸러미 파일 가운데 1시간 넘은 것을 쓴다(사용자 결정 12-03 8b — 비게 된 폴더도
    # 이어서 걷힌다)
    place = storage.session_abs_dir(session.user_id, session.id) / "ontology" / rid
    _sweep_rowless_packages(place, old_files)
    if place.is_dir():
        for d in place.iterdir():
            try:
                if d.is_dir() and not any(d.iterdir()):
                    d.rmdir()
            except OSError:
                pass
    try:
        safe, dest, fd = _package_dest(session, f"{base}{sha[:12]}/{Path(filename).name or 'report.ontology.json'}")
    except OSError as exc:
        # 자리를 못 만들었다(디스크가 찼다 · 폴더 권한) — 싣는 쓰기가 깨진 것이다. 아무것도 쓰지 않았다 — 되감고 짧은 까닭을 올린다(라우트가
        # 500 「싣지 못했습니다 — … 아무것도 바꾸지 않았습니다」). 자리를 O_EXCL 로 잡게 된 뒤 이 줄이 아래 try 밖에 있어 날 OSError 가 올라갔다
        # (적대 검토 RVQ6)
        logger.exception("꾸러미 자리를 못 만들었다 — report %s", rid)
        await db.rollback()
        await bridges.reread(db, report, rid)
        raise OntoAttachError(bridges.short_error(exc)) from exc
    box = {"fd": fd}                        # 쓰기 쓰레드와 아래 정리 가운데 먼저 꺼낸 쪽이 닫는다(`storage.write_reserved`)
    file_id = None                          # 굳히는 문장(COMMIT)을 보내기 직전에 채운다 — 그 뒤에 깨지면 굳었는지는 다시 읽어야 안다
    before = prior.get("file_id") if prior else None        # 잠근 채 읽은, 붙이기 전 요약이 가리키는 파일 행 — 굳히다 깨지면 견준다
    try:
        await asyncio.to_thread(storage.write_reserved, box, raw)
        stored = SessionFile(session_id=sid, filename=safe, rel_path=f"{session.storage_path}/{safe}", kind="generated",
                             size_bytes=len(raw), sha256=sha, meta={"filename": dest.name})
        db.add(stored)
        for f in old_files:                 # 옛 파일 행 — 잠금이 풀릴 때 보이는 꾸러미 파일 행은 새 것 하나다
            await db.delete(f)
        await db.flush()
        # 사람이 이은 다리 선만 남긴다 — 가리키던 해석 객체가 새 꾸러미에 없으면 「끊긴 사람 선」 으로 보인다(지우지 않는다)
        await db.execute(delete(OntoRelation).where(OntoRelation.report_id == rid, ~bridges.keep_on_reattach()))
        await db.execute(delete(OntoObject).where(OntoObject.report_id == rid))
        db.add_all([OntoObject(type_slug=r["type_slug"], key=r["key"], label=r["label"], status="active",
                               properties=r["properties"], source=SOURCE_SELF, report_id=rid)
                    for r in checked["rows"]])
        db.add_all([OntoRelation(relation=e["relation"], src_type=e["src_type"], src_key=e["src_key"],
                                 dst_type=e["dst_type"], dst_key=e["dst_key"], properties=e["properties"],
                                 source=SOURCE_SELF, deleted=False, report_id=rid) for e in checked["edges"]])
        html = (pkg.get("source") or {}).get("html") if isinstance(pkg.get("source"), dict) else None
        report.ontology = {
            "vocabulary": checked["vocabulary"], "sha256": sha, "file_id": stored.id, "file": stored.filename,
            "producer": pkg.get("producer") if isinstance(pkg.get("producer"), dict) else None,
            "source_html": html, "units": (pkg.get("units") or {}).get("system") if isinstance(pkg.get("units"), dict) else None,
            "counts": checked["counts"], "runs": checked["runs"], "warnings": checked["warnings"],
            "loaded_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.flush()                    # 다리 짓기는 잠근 뒤 요약을 DB 에서 다시 읽는다 — 새 요약이 먼저 내려가 있어야 한다
        counts = await bridges.rebuild_quietly(db, report)      # 저장점 — 다리가 깨져도 꾸러미는 실린다(`bridges.error`)
        file_id = stored.id
        await db.commit()
    except asyncio.CancelledError:
        # 끊겼다(재기동) — 굳히는 문장을 보내기 전이면 이 자리의 파일은 이번 붙이기만 쓴 것이 분명하다(잠금을 아직 쥐었다) — 지우고 끊김을
        # 올린다. 트랜잭션은 부르는 쪽이 세션을 닫을 때 되감긴다. 보낸 뒤면 굳었는지 몰라 둔다. 예전엔 `except Exception` 을 지나 파일이 행
        # 없이 남았다(다음 판 목록 11-15). 쓰기가 시작하기 전에 끊겼으면 잡은 자리의 fd 부터 닫는다
        storage.close_unwritten(box)
        if file_id is None and os.path.exists(dest):
            _drop_package_file(dest, folder=True)
        raise
    except Exception as exc:
        logger.exception("꾸러미 싣기 실패 — report %s", rid)
        storage.close_unwritten(box)        # 쓰기가 시작하기 전에 깨졌으면 잡은 자리의 fd 부터 닫는다
        # 되감기 전에 본다 — 이 자리는 이번 붙이기가 O_EXCL 로 만들어 잡았고, 굳히는 문장을 보내기 전에는 이번 붙이기만 쓴다. 없으면(밖에서
        # 지웠다) 지울 것이 없다 — 되감은 뒤 이 자리에 서는 파일은 뒤의 붙이기 것이다
        on_disk = os.path.exists(dest)
        if file_id is None and on_disk:
            # 굳히는 문장을 보내기 전이다 — 되감기 전에(잠금을 쥔 채) 지운다. 비게 된 지문 폴더도 — 실패한 붙이기마다 빈 폴더가 남았다
            # (다음 판 목록 11-15). 아래 「이번 것이 분명한 파일」 갈래의 앞 절반이다
            _drop_package_file(dest, folder=True)
            on_disk = False
        await db.rollback()                 # 굳지 않았으면 파일 행 · 해석 행 · 요약이 함께 되감긴다 — 옛 것이 그대로다
        # 굳히는 문장을 보냈으면 리포트 행을 짧게 다시 잠근 뒤 읽는다 — 서버에서 아직 도는 굳히기가 끝나기를 기다린다(8c)
        fresh = await (_settled_reread(db, report, rid) if file_id is not None else bridges.reread(db, report, rid))
        if file_id is not None and not fresh:
            # 굳히다 깨졌고 다시 읽지도 못했다 — 굳었으면 새 파일 행이 이 파일을 가리키므로 지우지 않는다(굳지 않았으면 행 없는 파일이 남는다)
            raise OntoAttachError(bridges.short_error(exc), unknown=True) from exc
        # 굳히는 문장을 보냈으면 다시 읽은 요약이 가리키는 파일 행으로 가른다 — 이번 것이면 굳었고, 붙이기 전 것(`before`)이면 굳지 않았다
        now = report.ontology.get("file_id") if file_id is not None and isinstance(report.ontology, dict) else None
        if file_id is None or now != file_id:
            if on_disk and now == before:
                # 이번에 쓴 것이 분명한 파일만 — 굳히는 문장을 보냈는데 요약이 붙이기 전 그대로다(그 틈에 굳은 붙이기가 없다). 보내기 전의
                # 것은 위에서 잠근 채 지웠다. 잠금이 풀렸으니 폴더는 두고, 못 지워도 원래 까닭을 올린다
                _drop_package_file(dest, folder=False)
            elif on_disk:
                # 요약이 붙이기 전 것도 이번 것도 아니다 — 그 틈에 다른 붙이기가 굳었다. 이번 것이 굳었다가 바뀐 것이면 그 붙이기가 이 파일을
                # 옛 파일로 걷었고 뒤의 붙이기가 같은 자리를 다시 썼을 수 있다. 지우지 않는다 — 굳지 않았던 것이면 행 없는 파일이 남는다
                # (재검토 11-15 RF-A-1 — 예전에는 지워서 뒤의 붙이기가 굳힌 꾸러미의 파일이 사라졌다)
                logger.warning("꾸러미 %s 의 디스크 파일(%s)을 그대로 둔다 — 굳히다 깨진 틈에 다른 붙이기가 굳었다(report %s)",
                               sha[:12], safe, rid)
            raise OntoAttachError(bridges.short_error(exc)) from exc
        # 서버는 굳혔고 그 응답만 잃었다 — 요약이 이번 파일 행을 가리킨다. 붙은 것이다(검토 3차 11-14 결함 7)
        logger.warning("꾸러미 %s 는 굳었다 — 굳힌 응답만 잃었다(report %s)", sha[:12], rid)
    summary = dict(report.ontology)
    for p in old_paths:                     # DB 는 더 건드리지 않는다 — 굳힌 뒤에 깨질 것이 없다
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    return {**summary, "bridges": counts, "already": False}


# 판정 순위 — 높을수록 위험. 파트 판정(cae_part.severity)과 소견(CRITICAL · WARNING · INFO)을 한 줄로 세운다.
CAE_SEVERITY_RANK = {"CRITICAL": 4, "WARNING": 3, "UNKNOWN": 2, "INFO": 1, "OK": 0}
CAE_PATH_SORTS = ("impulse_max", "engage_ratio", "peak_force_max", "work_max")


def _rel(report_id: str, value):
    """`<리포트 id>/part/3` → `part/3` — 화면 · MCP 에는 꾸러미의 상대 키로 낸다."""
    pre = f"{report_id}/"
    return value[len(pre):] if isinstance(value, str) and value.startswith(pre) else value


def _case_of(report_id: str, value) -> str | None:
    """런 참조(`<리포트 id>/run/<case_key>`) → case_key. 런은 행이 아니라 impact_cases 다(결정 (가))."""
    k = _rel(report_id, value)
    return k[len("run/"):] if isinstance(k, str) and k.startswith("run/") else None


def _cae_props(report_id: str, props: dict | None) -> dict:
    out = {}
    for name, value in (props or {}).items():
        if name == "report":
            continue
        out[name] = _rel(report_id, value)
        case = _case_of(report_id, value)
        if case is not None:
            out[f"{name}_case"] = case
    return out


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


async def ontology_view(db: AsyncSession, report: ImpactReport) -> dict:
    """리포트 하나의 해석 온톨로지 — 캠페인 · 파트 판정(위험한 것부터) · 하중 경로(충격량 큰 것부터) · 접촉 · 소견 · 응력 집중 ·
    코어 다리(`bridges` — 규칙 · 사람 선, 끊긴 사람 선, 후보, 못 붙인 것). 실은 적이 없으면 `loaded: false` 와 까닭(꾸러미를 붙이는 길)을 준다."""
    rid = report.id
    if not isinstance(report.ontology, dict):
        return {"report_id": rid, "loaded": False,
                "why": "이 리포트에 실은 해석 온톨로지가 없습니다 — 후처리 꾸러미(<리포트 이름>.ontology.json)를 번들에 함께 넣거나 "
                       "POST /reports/{id}/cae · MCP attach_cae_package 로 붙이십시오(후처리 예약 반입은 귀환 매니페스트에 "
                       "꾸러미가 있으면 저절로 싣습니다)"}
    rows = (await db.execute(select(OntoObject).where(OntoObject.report_id == rid))).scalars().all()
    edges = (await db.execute(select(OntoRelation).where(OntoRelation.report_id == rid))).scalars().all()
    by: dict[str, list[OntoObject]] = {}
    for o in rows:
        by.setdefault(o.type_slug, []).append(o)
    name_of = {o.key: o.label for o in by.get("cae_part", [])}
    idents = {c.case_key: c.identity for c in (await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == rid))).scalars().all()}

    def item(o: OntoObject) -> dict:
        return {"key": _rel(rid, o.key), "label": o.label, **_cae_props(rid, o.properties)}

    parts = [item(o) for o in by.get("cae_part", [])]
    for p in parts:
        for k in ("worst_von_mises_run_case", "worst_g_run_case"):
            if p.get(k) in idents:
                p[k.replace("_case", "_identity")] = idents[p[k]]
    parts.sort(key=lambda p: (-CAE_SEVERITY_RANK.get(str(p.get("severity")), 2),
                              _num(p.get("min_safety_factor")) if _num(p.get("min_safety_factor")) is not None else 1e18,
                              -(_num(p.get("worst_von_mises")) or 0)))
    paths = [item(o) for o in by.get("cae_load_path", [])]
    for p in paths:
        for side in ("part_a", "part_b"):
            p[f"{side}_name"] = name_of.get(f"{rid}/{p.get(side)}")
    paths.sort(key=lambda p: -(_num(p.get("impulse_max")) or -1))
    sides: dict[str, list] = {}
    about: dict[str, list] = {}
    for e in edges:
        if e.relation == "contact_side":
            sides.setdefault(e.src_key, []).append({"part": _rel(rid, e.dst_key), "name": name_of.get(e.dst_key),
                                                   **(e.properties or {})})
        elif e.relation == "finding_about":
            about.setdefault(e.src_key, []).append(_rel(rid, e.dst_key))
    contacts = [{**item(o), "sides": sides.get(o.key, [])} for o in by.get("cae_contact", [])]
    findings = [{**item(o), "about": about.get(o.key, [])} for o in by.get("cae_finding", [])]
    findings.sort(key=lambda f: -CAE_SEVERITY_RANK.get(str(f.get("severity")), 1))
    camp = by.get("cae_campaign", [])
    try:
        bridge_view = await bridges.view(db, report, rows=rows, edges=edges)
    except Exception as exc:                # noqa: BLE001 — 다리가 깨져도 해석 온톨로지 보기는 선다(붙이기와 같은 자세)
        logger.exception("코어 다리 보기 실패 — report %s", rid)
        bridge_view = {"error": bridges.short_error(exc)}
    return {"report_id": rid, "loaded": True, "summary": report.ontology,
            "campaign": item(camp[0]) if camp else None,
            "parts": parts, "load_paths": paths, "contacts": contacts, "findings": findings,
            "hotspots": [item(o) for o in by.get("cae_hotspot", [])],
            "bridges": bridge_view}


def _cae_query(user_id: int, *, type_slug: str, is_admin: bool = False, affiliation: str = "", viewer=None,
               project: str | None = None, kind: str | None = None, min_severity: str | None = None,
               max_safety_factor: float | None = None, min_engage_ratio: float | None = None):
    """리포트를 건너는 해석 온톨로지 질의의 거름(차례 · 자르기 없이) — find_cae_rows · count_cae_rows 가 같은 것을 쓴다."""
    from sqlalchemy import Float, or_

    stmt = (select(OntoObject, ImpactReport).join(ImpactReport, ImpactReport.id == OntoObject.report_id)
            .where(OntoObject.type_slug == type_slug))
    if not is_admin:
        stmt = stmt.where(_readable_scope(user_id, affiliation, viewer))
    if kind:
        stmt = stmt.where(ImpactReport.kind == kind)
    if project:
        stmt = stmt.where(or_(ImpactReport.eng_meta["project"].astext == project, ImpactReport.project_name == project))
    if min_severity:
        floor = CAE_SEVERITY_RANK.get(min_severity, 0)
        stmt = stmt.where(OntoObject.properties["severity"].astext.in_(
            [k for k, v in CAE_SEVERITY_RANK.items() if v >= floor]))
    if max_safety_factor is not None:
        stmt = stmt.where(OntoObject.properties["min_safety_factor"].astext.cast(Float) <= max_safety_factor)
    if min_engage_ratio is not None:
        stmt = stmt.where(OntoObject.properties["engage_ratio"].astext.cast(Float) >= min_engage_ratio)
    return stmt


async def count_cae_rows(db: AsyncSession, user_id: int, **filters) -> int:
    """find_cae_rows 와 같은 거름에 걸린 전체 수 — 자르기 전(B2 · 응답의 total)."""
    stmt = _cae_query(user_id, **filters).with_only_columns(func.count(OntoObject.id)).order_by(None)
    return (await db.execute(stmt)).scalar_one()


async def find_cae_rows(db: AsyncSession, user_id: int, *, type_slug: str, is_admin: bool = False,
                        affiliation: str = "", viewer=None, project: str | None = None, kind: str | None = None,
                        min_severity: str | None = None, max_safety_factor: float | None = None,
                        min_engage_ratio: float | None = None, sort: str | None = None,
                        limit: int = 100, offset: int = 0) -> list[dict]:
    """리포트를 건너는 해석 온톨로지 질의 — **읽을 수 있는 리포트의 행만**(소유 · 같은 소속, 관리자는 전사 — 리포트 검색과 같은 술어).

    `cae_part` — 판정이 min_severity 이상이거나 최소 안전율이 max_safety_factor 이하인 파트, 위험한 것부터.
    `cae_load_path` — 맞닿은 비율이 min_engage_ratio 이상인 경로, sort(impulse_max · engage_ratio · …) 큰 것부터.
    같은 값의 차례는 객체 id 로 갈라 offset 쪽이 겹치거나 빠지지 않는다. 걸린 전체 수는 count_cae_rows.
    """
    from sqlalchemy import Float, case

    stmt = _cae_query(user_id, type_slug=type_slug, is_admin=is_admin, affiliation=affiliation, viewer=viewer, project=project,
                      kind=kind, min_severity=min_severity, max_safety_factor=max_safety_factor,
                      min_engage_ratio=min_engage_ratio)
    num = lambda name: OntoObject.properties[name].astext.cast(Float)          # noqa: E731 — 칸 하나를 수로
    # ★순위를 SQL 에서 매긴 **뒤** 자른다(KR-16 의 교훈 — 창을 먼저 자르면 위험한 것이 창 밖으로 밀린다).
    if type_slug == "cae_load_path":
        key = sort if sort in CAE_PATH_SORTS else "impulse_max"
        stmt = stmt.order_by(num(key).desc().nulls_last(), OntoObject.id)
    else:
        rank = case(CAE_SEVERITY_RANK, value=OntoObject.properties["severity"].astext, else_=2)
        stmt = stmt.order_by(rank.desc(), num("min_safety_factor").asc().nulls_last(),
                             num("worst_von_mises").desc().nulls_last(), OntoObject.id)
    rows = (await db.execute(stmt.limit(max(limit, 1)).offset(max(offset, 0)))).all()
    return [{"report_id": r.id, "report_label": r.label, "kind": r.kind,
             "project": (r.eng_meta or {}).get("project") or r.project_name,
             "key": _rel(r.id, o.key), "label": o.label, **_cae_props(r.id, o.properties)} for o, r in rows]


# ── CAD 형상 묶음(C-6 · C-7) — StepForge fe_cad 를 리포트의 형상으로 붙인다(뷰어 1단계, 사용자 결정 10-30) ─────────
async def attach_cad(db: AsyncSession, report: ImpactReport, raw: bytes) -> dict:
    """StepForge fe_cad 묶음 zip(manifest.json + 적힌 파일)을 리포트의 형상으로 붙인다.

    - 검사(`cad_bundle.check`)에 걸리면 CadBundleError — 아무것도 저장하지 않는다(전부 아니면 전무).
    - 리포트 하나에 묶음 하나. 같은 열쇠 · 같은 파일(sha)이면 그대로 둔다(멱등), 다른 열쇠면 갈아 끼운다.
      같은 열쇠에 다른 파일은 거절한다(StepForge 는 같은 열쇠면 같은 바이트다).
    - 새 파일을 먼저 저장하고 리포트 칸을 바꾼 뒤 옛 파일을 지운다 — 저장이 깨지면 이번 파일만 걷어 내 옛 묶음이 남는다.
    """
    from datetime import datetime, timezone

    manifest, files = cad_bundle.unzip(raw)
    part_ids = {int(p["part_id"]) for p in (report.parts or []) if isinstance(p, dict) and _isint(p.get("part_id"))}
    checked = cad_bundle.check(manifest, files, report_part_ids=part_ids)
    key = checked["key"]
    prior = report.cad if isinstance(report.cad, dict) else None
    sig = sorted((m["file"], m["sha256"]) for m in checked["files"])
    if prior and prior.get("key") == key and \
            sorted((m.get("file"), m.get("sha256")) for m in prior.get("files") or []) == sig:
        return {"key": key, "already": True, "stored": 0, "n_parts": prior.get("n_parts"),
                "warnings": prior.get("warnings") or []}

    session = await db.get(Session, report.session_id)
    if session is None:
        raise cad_bundle.CadBundleError("리포트의 세션을 찾지 못했습니다")
    base = f"cad/{report.id}/"
    old = (await db.execute(select(SessionFile).where(
        SessionFile.session_id == session.id, SessionFile.filename.like(base + "%")))).scalars().all()
    if prior and prior.get("key") == key:
        # StepForge 는 같은 판 열쇠면 같은 바이트다(D-645) — 다르면 위쪽이 어긋난 것이라 갈아 끼우지 않고 알린다
        raise cad_bundle.CadBundleError(f"같은 열쇠({key[:12]})인데 파일이 이미 붙은 묶음과 다릅니다 — StepForge 는 같은 "
                                        "열쇠면 같은 바이트입니다. 그쪽 산출을 확인해 주십시오")
    prefix = f"{base}{key[:12]}/"
    stored: list[SessionFile] = []
    ids: dict[str, int] = {}
    try:
        for name, data in files.items():
            f = await sess_svc.add_uploaded_file(db, session, filename=prefix + name, raw=data, kind="generated")
            stored.append(f)
            ids[name] = f.id
        view = checked["view"]
        report.cad = {
            "key": key, "attached_at": datetime.now(timezone.utc).isoformat(),
            "deck": checked["deck"], "cad_project": checked["cad_project"], "step_revision": checked["step_revision"],
            "units": checked["units"], "render_variant": checked["render"],
            "view": {"glb": [{"file": n, "file_id": ids[n]} for n in view["glb"]],
                     "weights": {"file": view["weights"], "file_id": ids[view["weights"]]},
                     "bin": {"file": view["bin"], "file_id": ids[view["bin"]]}},
            "manifest_file_id": ids[cad_bundle.MANIFEST_NAME],
            "parts_file_id": ids[cad_bundle.PARTS_NAME], "pairs_file_id": ids[cad_bundle.PAIRS_NAME],
            "parts": checked["parts"], "n_parts": checked["n_parts"], "rows": checked["rows"], "nnz": checked["nnz"],
            "pids_matched": checked["pids_matched"], "pids_bundle_only": checked["pids_bundle_only"],
            "files": checked["files"], "warnings": checked["warnings"],
        }
        await db.commit()
    except Exception:
        # 저장 도중 깨지면(디스크 등) 이번에 넣은 파일을 걷어 낸다 — 반쯤 붙은 묶음을 남기지 않는다
        await db.rollback()
        for f in stored:
            await sess_svc.delete_file(db, f)
        raise
    for f in old:
        await sess_svc.delete_file(db, f)
    return {"key": key, "already": False, "stored": len(stored), "n_parts": checked["n_parts"],
            "replaced": prior.get("key") if prior else None, "warnings": checked["warnings"]}

