# 레시피 서비스 — 제안(정적 검사·자기 시험·호환 관문) · 검색 · 실행 잡 · 평가 · 등록 관문 · 내리기.
"""Service layer for recipes. See docs/01-plan/features/recipes-1026.plan.md.

A recipe accumulates without rebuilds: an LLM proposes a Python function, the
sandbox self-tests it, a real run gathers evidence, and if a positive evaluation
lands, the automatic gate registers it and exports it to the data root (git is a
human step — copy into platform/recipes/ and commit).
"""
from __future__ import annotations

import ast
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Optional

import ulid
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import ImpactCase, ImpactReport, Recipe, RecipeRun, RecipeVersion, Session
from app.recipes import registry
from app.recipes.check import RecipeCheckError, check_recipe
from app.recipes.sandbox import run_in_sandbox
from app.modules.reports import services as report_svc

logger = logging.getLogger("koorm.recipes")

_KINDS = {"deep", "sphere", "impact"}
_NEEDS = {"data"}
_MIN_NOTE = 20   # 등록 근거가 되는 평가 글의 최소 길이


class RecipeServiceError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 까닭(라우트가 400 으로 바꾼다)."""


# ── 메타 정규화 ───────────────────────────────────────────────────────
def normalize_meta(meta: dict | None) -> dict:
    meta = dict(meta or {})
    kinds = meta.get("kinds") or sorted(_KINDS)
    if not isinstance(kinds, list) or any(k not in _KINDS for k in kinds):
        raise RecipeServiceError(f"kinds 는 {sorted(_KINDS)} 의 부분집합이어야 합니다")
    needs = meta.get("needs") or []
    if not isinstance(needs, list) or any(n not in _NEEDS for n in needs):
        raise RecipeServiceError(f"needs 는 {sorted(_NEEDS)} 안에서만(지금은 data 뿐)")
    inputs = meta.get("inputs") or {}
    mn = int(inputs.get("min_reports", 1))
    mx = int(inputs.get("max_reports", 8))
    if mn < 0 or mx < mn:
        raise RecipeServiceError("inputs.min_reports·max_reports 가 올바르지 않습니다")
    return {
        "title": str(meta.get("title", ""))[:200],
        "question": str(meta.get("question", ""))[:1000],
        "when_to_use": str(meta.get("when_to_use", ""))[:1000],
        "kinds": sorted(set(kinds)),
        "needs": sorted(set(needs)),
        "inputs": {"min_reports": mn, "max_reports": mx},
        "params": meta.get("params") or {},
        "tags": [str(t)[:40] for t in (meta.get("tags") or [])][:12],
    }


# ── 조회 ──────────────────────────────────────────────────────────────
async def get_recipe(db: AsyncSession, name: str) -> Optional[Recipe]:
    return (await db.execute(select(Recipe).where(Recipe.name == name))).scalars().first()


async def get_version(db: AsyncSession, recipe_id: int, version: int) -> Optional[RecipeVersion]:
    return (await db.execute(
        select(RecipeVersion).where(
            RecipeVersion.recipe_id == recipe_id, RecipeVersion.version == version
        )
    )).scalars().first()


async def _versions(db: AsyncSession, recipe_id: int) -> list[RecipeVersion]:
    return list((await db.execute(
        select(RecipeVersion).where(RecipeVersion.recipe_id == recipe_id)
        .order_by(RecipeVersion.version.desc())
    )).scalars())


_SHOWN = ("registered", "superseded")      # 등록 · 물러난 판 — 누구나 보고 돌린다


def can_use_version(r: Recipe, v: RecipeVersion, user) -> bool:
    """판을 보고(코드) 돌릴 수 있나 — 등록 · 물러난 판은 누구나, 등록 전 판(초안 · 후보)은 그 판을 올린 사람 · 레시피 주인(처음 만든 사람) ·
    시스템 관리자(사용자 결정 12-04 「보기 · 돌리기는 둘, 등록은 주인」 — 예전엔 레시피 주인만이라 남의 레시피에 올린 내 후보를 나는 못 돌렸다)."""
    if v.status in _SHOWN or getattr(user, "is_system_admin", False):
        return True
    return (r.created_by is not None and r.created_by == user.id) or (v.created_by is not None and v.created_by == user.id)


def can_register(r: Recipe, user) -> bool:
    """등록 판을 바꿀 수 있나 — 레시피 주인 · 시스템 관리자만. 남이 내 레시피의 등록 판을 바꾸지 못한다(사용자 결정 12-04)."""
    return bool(getattr(user, "is_system_admin", False)) or (r.created_by is not None and r.created_by == user.id)


async def search(db: AsyncSession, user, *, q: str = "", kind: str = "",
                 tag: str = "", limit: int | None = None) -> list[dict]:
    """등록된 레시피와 볼 수 있는 등록 전 판(초안 · 후보 — can_use_version)이 있는 레시피 — 검색어·종류·태그로 좁힌다. limit 이 없으면
    걸린 것 모두(라우트가 쪽을 자른다).

    순위: 등록 판 가운데 '쓸모 있었다' 평가가 많은 것부터(경험이 쌓이는 길 · 같으면 이름). 내려진 것은 뺀다.
    """
    rows = list((await db.execute(
        select(Recipe).where(Recipe.deprecated_at.is_(None))
    )).scalars())
    # 볼 수 있는 등록 전 판 — 한 번에(레시피마다 묻지 않는다). 새 판부터
    drafts_q = (select(RecipeVersion).join(Recipe, Recipe.id == RecipeVersion.recipe_id)
                .where(RecipeVersion.status.in_(("draft", "candidate"))).order_by(RecipeVersion.version.desc()))
    if not getattr(user, "is_system_admin", False):
        drafts_q = drafts_q.where(or_(RecipeVersion.created_by == user.id, Recipe.created_by == user.id))
    drafts: dict[int, list[RecipeVersion]] = {}
    for v in (await db.execute(drafts_q)).scalars():
        drafts.setdefault(v.recipe_id, []).append(v)
    out = []
    for r in rows:
        cur = None
        if r.current_version is not None:
            cur = await get_version(db, r.id, r.current_version)
        visible = cur is not None
        mine_vers = drafts.get(r.id, [])
        if not visible and not mine_vers:
            continue
        meta = (cur.meta if cur else (mine_vers[0].meta if mine_vers else {})) or {}
        hay = " ".join([r.name, meta.get("title", ""), meta.get("question", ""),
                        meta.get("when_to_use", ""), " ".join(meta.get("tags", []))]).lower()
        if q and q.lower() not in hay:
            continue
        if kind and kind not in (meta.get("kinds") or []):
            continue
        if tag and tag not in (meta.get("tags") or []):
            continue
        useful_n = 0
        if cur is not None:
            useful_n = (await db.execute(
                select(func.count()).select_from(RecipeRun).where(
                    RecipeRun.version_id == cur.id, RecipeRun.useful.is_(True))
            )).scalar() or 0
        out.append({
            "name": r.name, "domain": r.domain,
            "registered": visible, "current_version": r.current_version,
            "meta": meta, "useful_count": int(useful_n),
            "has_draft": bool(mine_vers),
        })
    out.sort(key=lambda d: (not d["registered"], -d["useful_count"], d["name"]))
    return out if limit is None else out[:limit]


async def get_detail(db: AsyncSession, name: str, user) -> dict:
    r = await get_recipe(db, name)
    if r is None:
        raise RecipeServiceError(f"레시피를 찾을 수 없습니다: {name}")
    vers = await _versions(db, r.id)
    return {
        "name": r.name, "domain": r.domain, "origin": r.origin,
        # 내가 올린 레시피인가 — 화면이 내리기 단추를 주인 · 관리자에게만 그린다(서버 검사는 deprecate 가 그대로 한다)
        "mine": r.created_by is not None and r.created_by == user.id,
        # 등록할 수 있나(레시피 주인 · 시스템 관리자) — 화면이 등록 단추를 그때만 그린다(서버 검사는 register 가 그대로 한다)
        "can_register": can_register(r, user),
        "current_version": r.current_version,
        "deprecated_at": r.deprecated_at.isoformat() if r.deprecated_at else None,
        "deprecated_reason": r.deprecated_reason,
        **deprecation_note(r),
        "versions": [{
            "version": v.version, "status": v.status, "meta": v.meta,
            "checks": v.checks, "gate": v.gate,
            "code": v.code if can_use_version(r, v, user) else None,
            "mine": v.created_by is not None and v.created_by == user.id,      # 내가 올린 판인가
            "created_at": v.created_at.isoformat(),
            "registered_at": v.registered_at.isoformat() if v.registered_at else None,
        } for v in vers],
    }


async def list_runs(db: AsyncSession, name: str, user, *, limit: int = 50, offset: int = 0) -> dict:
    """이 레시피의 실행 — 새 것부터 한 쪽. 평가 · 등록 관문의 근거(성공 실행 · 「쓸모 있었다」 평가)를 화면이 보인다.

    시야는 실행 하나 읽기(`GET /recipes/runs/{id}`) · 평가와 같다 — 내가 돌린 실행, 시스템 관리자는 모든 실행(사용자 결정 12-04 「관리자는
    모두」). {items(줄마다 mine · user_email), total(자르기 전), truncated, limit, offset, scope(mine | all)}. 없는 이름이면
    RecipeServiceError."""
    from app.models import User
    r = await get_recipe(db, name)
    if r is None:
        raise RecipeServiceError(f"레시피를 찾을 수 없습니다: {name}")
    admin = bool(getattr(user, "is_system_admin", False))
    conds = [RecipeRun.recipe_id == r.id, *([] if admin else [RecipeRun.user_id == user.id])]
    total = (await db.execute(select(func.count()).select_from(RecipeRun).where(*conds))).scalar_one()
    rows = (await db.execute(select(RecipeRun, User.email).outerjoin(User, User.id == RecipeRun.user_id).where(*conds)
                             .order_by(RecipeRun.created_at.desc(), RecipeRun.id.desc()).limit(limit).offset(offset))).all()
    items = [{"run_id": x.id, "version": x.version, "job_id": x.job_id, "session_id": x.session_id, "status": x.status,
              "report_ids": x.report_ids, "elapsed_ms": x.elapsed_ms, "useful": x.useful, "note": x.note,
              "mine": x.user_id == user.id, "user_email": email,
              "created_at": x.created_at.isoformat() if x.created_at else None,
              "finished_at": x.finished_at.isoformat() if x.finished_at else None} for x, email in rows]
    return {"items": items, "total": total, "truncated": offset + len(items) < total, "limit": limit, "offset": offset,
            "scope": "all" if admin else "mine"}


async def get_version_code(db: AsyncSession, name: str, version: int | None, user) -> tuple[Recipe, RecipeVersion]:
    """실행·등록이 쓸 판을 고른다. version 미지정이면 등록된 current_version.

    등록 판은 누구나, 초안·후보는 그 판을 올린 사람 · 레시피 주인 · 시스템 관리자(can_use_version). 없으면 RecipeServiceError.
    """
    r = await get_recipe(db, name)
    if r is None:
        raise RecipeServiceError(f"레시피를 찾을 수 없습니다: {name}")
    if version is None:
        if r.current_version is None:
            raise RecipeServiceError(f"{name} 에 등록된 판이 없습니다 — version 을 지정하십시오")
        version = r.current_version
    v = await get_version(db, r.id, version)
    if v is None:
        raise RecipeServiceError(f"{name} v{version} 를 찾을 수 없습니다")
    if not can_use_version(r, v, user):
        raise RecipeServiceError(f"{name} v{version} 는 아직 등록 전이라 그 판을 올린 사람 · 레시피 주인 · 시스템 관리자만 쓸 수 있습니다")
    return r, v


# ── 제안 ──────────────────────────────────────────────────────────────
def _rename_tests(code: str, prefix: str) -> str:
    """최상위 test_ 함수 이름 앞에 prefix 를 붙인다(호환 관문에서 앞 판 시험을 섞어 돌리려고)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return ""
    out = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
            seg = ast.get_source_segment(code, n)
            if seg:
                out.append(re.sub(r"^def\s+test_", f"def {prefix}", seg, count=1))
    return "\n\n".join(out)


async def propose(db: AsyncSession, user, *, name: str, code: str, meta: dict | None) -> dict:
    """레시피 판을 올린다 — 정적 검사 → 자기 시험 + 앞 판 호환 시험(샌드박스) → 저장(candidate/draft).

    이름이 처음이면 레시피를 만들고, 있으면 다음 판 번호로 올린다(누구나 새 판을 올릴 수 있다). 샌드박스가 도는 동안 트랜잭션을 열어 두지
    않는다 — 앞 판을 읽고 커밋한 뒤 시험하고, 레시피 행(처음 이름) · 판 번호 · 판은 시험 뒤 한 트랜잭션에서 넣는다. 시험이 깨지거나(예외)
    넣다 부딪히면 아무것도 남지 않는다(예전에는 처음 이름의 레시피 행을 넣은 채 시험 내내 트랜잭션을 열어 두었다 — 검토 3차).
    """
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,63}", name):
        raise RecipeServiceError("이름은 소문자·숫자·밑줄 3~64자, 첫 글자는 소문자여야 합니다")
    try:
        info = check_recipe(code)
    except RecipeCheckError as exc:
        raise RecipeServiceError(f"정적 검사 실패: {exc}") from exc
    nmeta = normalize_meta(meta)

    r = await get_recipe(db, name)
    # 앞 등록 판(호환 관문의 기준)
    prev = None
    if r is not None and r.current_version is not None:
        prev = await get_version(db, r.id, r.current_version)

    combined = code
    if prev is not None:
        prev_tests = _rename_tests(prev.code, "test_prev_")
        if prev_tests:
            combined = code + "\n\n# ── 앞 판 호환 시험 ──\n" + prev_tests

    # 읽기는 여기까지 — 자기 시험(샌드박스)이 도는 동안 트랜잭션을 열어 두지 않는다(바뀐 것 목록의 울타리). 쓰기는 시험 뒤에.
    await db.commit()
    sb = await run_in_sandbox(code=combined, mode="selftest")
    checks = {
        "static_ok": True, "tests": info["tests"],
        "selftest_ok": sb.ok, "tests_passed": sb.tests_passed,
        "compat_base": (prev.version if prev else None),
        "compat_ok": sb.ok if prev is not None else None,
        "layers": sb.layers, "error": sb.error, "stdout_tail": sb.stdout_tail,
    }
    status = "candidate" if sb.ok else "draft"
    # 쓰기 — 한 트랜잭션. 그사이 같은 이름을 다른 제안이 만들었을 수 있어 다시 읽고, 판 번호도 넣기 직전에 잰다.
    r = await get_recipe(db, name)
    if r is None:
        r = Recipe(name=name, domain="report", created_by=user.id, origin="platform")
        db.add(r)
        await db.flush()
    next_v = ((await db.execute(
        select(func.max(RecipeVersion.version)).where(RecipeVersion.recipe_id == r.id)
    )).scalar() or 0) + 1
    v = RecipeVersion(
        recipe_id=r.id, version=next_v, code=code,
        code_sha256=registry.sha256_text(code), meta=nmeta,
        status=status, checks=checks, created_by=user.id,
    )
    db.add(v)
    await db.commit()
    await db.refresh(v)
    similar = await search(db, user, q=(nmeta.get("tags") or [""])[0], limit=5)
    return {
        "name": name, "version": next_v, "status": status,
        "checks": checks,
        "message": ("자기 시험 통과 — 후보가 되었습니다. 실데이터로 recipe_run 한 뒤 평가를 붙이면 등록 관문에 걸 수 있습니다."
                    if sb.ok else f"자기 시험 실패 — 초안으로 둡니다: {sb.error}"),
        "similar": [s["name"] for s in similar if s["name"] != name][:5],
    }


# ── 리포트 번들 ───────────────────────────────────────────────────────
def _report_meta(r: ImpactReport) -> dict:
    return {
        "id": r.id, "kind": r.kind, "label": r.label,
        "project_name": r.project_name, "drop_height": r.drop_height,
        "scenario_type": r.scenario_type, "doe_strategy": r.doe_strategy,
        "generator": r.generator, "generator_version": r.generator_version,
        "worst_stress": r.worst_stress, "worst_g": r.worst_g,
        "max_severity": r.max_severity, "n_cases": r.n_cases,
        "sim_params": r.sim_params, "scenario": r.scenario, "eng_meta": r.eng_meta,
        "parts": r.parts, "summary": r.summary, "findings": r.findings,
    }


async def build_report_bundle(db: AsyncSession, report: ImpactReport, dst: Path, *, with_data: bool) -> str:
    """리포트 하나를 번들 디렉터리로 쓴다(meta.json · cases.json · 필요 시 data.json). kind 반환."""
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "meta.json").write_text(json.dumps(_report_meta(report), ensure_ascii=False), encoding="utf-8")
    cases = list((await db.execute(
        select(ImpactCase).where(ImpactCase.report_id == report.id)
    )).scalars())
    case_rows = [{
        "case_key": c.case_key, "identity": c.identity, "num_states": c.num_states,
        "success": c.success, "parts_metrics": c.parts_metrics,
        "max_stress": c.max_stress, "max_g": c.max_g, "max_disp": c.max_disp,
        "min_safety_factor": c.min_safety_factor,
    } for c in cases]
    (dst / "cases.json").write_text(json.dumps(case_rows, ensure_ascii=False), encoding="utf-8")
    if with_data:
        data, _kind = await report_svc._load_html_data(db, report)
        (dst / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return report.kind


# ── 실행 잡 생성 ──────────────────────────────────────────────────────
async def create_run(db: AsyncSession, user, session: Session, *, recipe_name: str,
                     version: int | None, report_ids: list[str], params: dict | None):
    """레시피 실행 잡을 만든다 — 판을 고르고, 리포트 접근을 확인하고, Job + RecipeRun(queued)을 남긴다.

    실제 실행은 워커가 한다(operation="recipe"). 돌려주는 것은 (job, run).
    """
    from app.models import Job   # 지연 import — 순환 피함

    r, v = await get_version_code(db, recipe_name, version, user)
    meta = v.meta or {}
    mn = (meta.get("inputs") or {}).get("min_reports", 1)
    mx = (meta.get("inputs") or {}).get("max_reports", 8)
    if not (mn <= len(report_ids) <= mx):
        raise RecipeServiceError(f"리포트 수가 {mn}~{mx} 여야 합니다(받은 것 {len(report_ids)})")
    kinds_ok = set(meta.get("kinds") or _KINDS)

    report_kinds = []
    for rid in report_ids:
        rep = await report_svc.get_readable_report(db, user.id, rid, viewer=user)   # 보이는 세션의 리포트도(12-02)
        if rep is None:
            raise RecipeServiceError(f"리포트를 찾을 수 없거나 권한이 없습니다: {rid}")
        if rep.kind not in kinds_ok:
            raise RecipeServiceError(f"이 레시피는 {sorted(kinds_ok)} 만 받습니다 — {rid} 는 {rep.kind}")
        report_kinds.append(rep.kind)

    run_id = ulid.new().str
    job = Job(
        id=ulid.new().str, session_id=session.id, user_id=user.id,
        operation="recipe",
        args={"recipe": recipe_name, "version": v.version, "recipe_id": r.id,
              "version_id": v.id, "run_id": run_id, "report_ids": report_ids,
              "params": params or {}, "with_data": ("data" in (meta.get("needs") or []))},
        status="queued",
    )
    db.add(job)
    run = RecipeRun(
        id=run_id, recipe_id=r.id, version_id=v.id, version=v.version,
        job_id=job.id, session_id=session.id, user_id=user.id,
        report_ids=report_ids, report_kinds=report_kinds, params=params or {},
        status="queued",
    )
    db.add(run)
    await db.commit()
    await db.refresh(job)
    await db.refresh(run)
    return job, run


# ── 워커가 부르는 실행 ────────────────────────────────────────────────
async def execute_run(db: AsyncSession, job) -> None:
    """워커(_run_recipe)가 부른다 — 번들을 만들고 샌드박스에서 돌려 RecipeRun·Job 을 적는다."""
    from app.models import SessionFile
    from app.shared import storage

    args = job.args or {}
    run = await db.get(RecipeRun, args.get("run_id"))
    v = await db.get(RecipeVersion, args.get("version_id"))
    if run is None or v is None:
        job.status = "failed"
        job.error_summary = "recipe run/version row missing"
        job.finished_at = func.clock_timestamp()
        await db.commit()
        return
    run.status = "running"
    await db.commit()

    work_dir = storage.ensure_session_dir(job.user_id, job.session_id)
    tmp = Path(tempfile.mkdtemp(prefix="recipe_bundles_"))
    report_dirs: list[str] = []
    try:
        for i, rid in enumerate(args.get("report_ids") or []):
            rep = await db.get(ImpactReport, rid)
            if rep is None:
                raise RecipeServiceError(f"리포트가 사라졌습니다: {rid}")
            d = tmp / f"r{i}"
            await build_report_bundle(db, rep, d, with_data=bool(args.get("with_data")))
            report_dirs.append(str(d))

        # 읽기(리포트 묶음)는 끝났다 — 샌드박스가 도는 동안 트랜잭션을 열어 두지 않는다(바뀐 것 목록의 울타리 · 검토 3차). 결과(산출 파일
        # 행 · 실행 · 잡)는 아래 새 트랜잭션에서 예전처럼 한 번에 적는다 — 읽은 객체는 만료되지 않는다.
        await db.commit()
        sb = await run_in_sandbox(
            code=v.code, mode="run", report_dirs=report_dirs, params=args.get("params") or {},
        )

        # 결과를 세션 산출 파일로 — 다운로드되고, 큰 결과의 정본이다.
        out_name = f"recipe_{args['recipe']}_v{v.version}_{run.id}.json"
        out_path = work_dir / out_name
        full = {"ok": sb.ok, "error": sb.error, "result": sb.result,
                "layers": sb.layers, "elapsed_ms": sb.elapsed_ms}
        out_path.write_text(json.dumps(full, ensure_ascii=False, indent=2), encoding="utf-8")
        sha = storage.sha256_of(out_path)
        rel = f"{storage.session_rel_dir(job.user_id, job.session_id)}/{out_name}"
        existing = (await db.execute(
            select(SessionFile).where(SessionFile.session_id == job.session_id,
                                      SessionFile.filename == out_name)
        )).scalar_one_or_none()
        if existing is not None:
            existing.kind = "output"; existing.origin_job_id = job.id
            existing.size_bytes = out_path.stat().st_size; existing.sha256 = sha
            await db.flush()
            fid = existing.id
        else:
            sf = SessionFile(session_id=job.session_id, filename=out_name, rel_path=rel,
                             kind="output", origin_job_id=job.id,
                             size_bytes=out_path.stat().st_size, sha256=sha)
            db.add(sf)
            await db.flush()
            fid = sf.id

        # DB 에 담는 결과는 상한 — 넘으면 앞부분만, 전체는 산출 파일에.
        cap = settings.recipe_result_cap_kb * 1024
        result = sb.result
        truncated = False
        if result is not None and len(json.dumps(result, ensure_ascii=False)) > cap:
            result = {"note": "결과가 커서 DB 에는 담지 않았습니다 — 산출 파일을 보십시오", "output_file_id": fid}
            truncated = True

        run.status = "succeeded" if sb.ok else "failed"
        run.result = result
        run.result_truncated = truncated
        run.output_file_id = fid
        run.error = sb.error
        run.stdout_tail = sb.stdout_tail
        run.elapsed_ms = sb.elapsed_ms
        run.sandbox = sb.layers
        run.finished_at = func.clock_timestamp()

        job.status = "succeeded" if sb.ok else "failed"
        job.output_file_ids = [fid]
        job.error_summary = None if sb.ok else (sb.error or "recipe run failed")[:2000]
        job.finished_at = func.clock_timestamp()
        await db.commit()
    except Exception as exc:   # noqa: BLE001 — 실패도 기록으로 남긴다
        logger.exception("recipe run %s failed", run.id if run else "?")
        run.status = "failed"
        run.error = f"{type(exc).__name__}: {exc}"[:2000]
        run.finished_at = func.clock_timestamp()
        job.status = "failed"
        job.error_summary = run.error
        job.finished_at = func.clock_timestamp()
        await db.commit()
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


# ── 평가 ──────────────────────────────────────────────────────────────
async def evaluate(db: AsyncSession, user, *, run_id: str, useful: bool, note: str) -> dict:
    from datetime import datetime, timezone
    run = await db.get(RecipeRun, run_id)
    if run is None:
        raise RecipeServiceError(f"실행 기록을 찾을 수 없습니다: {run_id}")
    if run.user_id != user.id and not user.is_system_admin:
        raise RecipeServiceError("자기 실행만 평가할 수 있습니다")
    run.useful = bool(useful)
    run.note = (note or "")[:2000]
    run.evaluated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"run_id": run_id, "useful": run.useful, "note": run.note}


# ── 등록 관문 ─────────────────────────────────────────────────────────
async def register(db: AsyncSession, user, *, name: str, version: int | None) -> dict:
    """자동 관문 — 통과하면 LLM 이 바로 등록한다(사용자 선택: LLM 자동 + 자동 관문).

    관문: 정적 검사 · 자기 시험 · (있으면)앞 판 호환 시험 통과 + 이 판으로 실데이터 실행 성공 ≥1 +
    useful=true 평가(글 20자↑) ≥1. 통과하면 등록 · 앞 판은 물러나고(superseded) · 파일로 내보낸다.
    """
    from datetime import datetime, timezone

    r, v = await get_version_code(db, name, version, user)
    if not can_register(r, user):
        raise RecipeServiceError("등록은 레시피 주인(처음 만든 사람) · 시스템 관리자만 합니다 — 남의 레시피에 올린 후보는 그 주인이 등록합니다")
    reasons = []
    ck = v.checks or {}
    if not ck.get("static_ok"):
        reasons.append("정적 검사 미통과")
    if not ck.get("selftest_ok"):
        reasons.append("자기 시험 미통과")
    if ck.get("compat_ok") is False:
        reasons.append(f"앞 판(v{ck.get('compat_base')}) 호환 시험 미통과")

    runs = list((await db.execute(
        select(RecipeRun).where(RecipeRun.version_id == v.id)
    )).scalars())
    ok_runs = [x for x in runs if x.status == "succeeded"]
    good_evals = [x for x in ok_runs if x.useful is True and len((x.note or "").strip()) >= _MIN_NOTE]
    if not ok_runs:
        reasons.append("이 판으로 성공한 실데이터 실행이 없습니다")
    if not good_evals:
        reasons.append(f"'쓸모 있었습니다' 평가(글 {_MIN_NOTE}자↑)가 없습니다")

    if reasons:
        raise RecipeServiceError("등록 관문 미통과: " + " · ".join(reasons))

    prev_v = r.current_version
    gate = {
        "registered_by": user.id,
        "evidence_runs": [x.id for x in ok_runs][:20],
        "evidence_evals": [{"run_id": x.id, "note": x.note} for x in good_evals][:10],
        "superseded": prev_v,
        "checks": {k: ck.get(k) for k in ("selftest_ok", "compat_ok", "compat_base")},
    }
    if prev_v is not None and prev_v != v.version:
        old = await get_version(db, r.id, prev_v)
        if old is not None and old.status == "registered":
            old.status = "superseded"
    v.status = "registered"
    v.gate = gate
    v.registered_at = datetime.now(timezone.utc)
    r.current_version = v.version
    await db.commit()

    try:
        p = registry.export_version(name, v.version, v.code, v.meta, gate)
        exported = str(p)
    except OSError as exc:
        logger.warning("recipe %s v%s 파일 내보내기 실패: %s", name, v.version, exc)
        exported = None
    return {
        "name": name, "version": v.version, "status": "registered",
        "superseded": prev_v, "exported": exported,
        "message": "등록했습니다. 파일은 데이터 뿌리에 내보냈습니다 — git 반영은 사람이 그 폴더를 platform/recipes/ 로 옮겨 커밋합니다"
                   "(서버는 커밋·푸시하지 않습니다).",
    }


def deprecation_note(r: Recipe) -> dict:
    """이름으로 부른 get · run 이 싣는 내림 표지 — 내린 레시피도 재현성을 위해 그대로 돈다(사용자 결정 12-03 D2).

    안 내렸으면 `{"deprecated": False}`. 내렸으면 까닭 · 대신 쓸 레시피(적었으면) · 경고 한 문장.
    """
    if r.deprecated_at is None:
        return {"deprecated": False}
    warn = f"내린 레시피입니다({r.deprecated_reason or '까닭 없음'})"
    warn += f" — 대신 {r.replaced_by} 를 쓰십시오" if r.replaced_by else " — 재현용으로만 쓰십시오"
    return {"deprecated": True, "replaced_by": r.replaced_by, "warning": warn}


async def deprecate(db: AsyncSession, user, *, name: str, reason: str, replaced_by: str | None = None) -> dict:
    from datetime import datetime, timezone
    r = await get_recipe(db, name)
    if r is None:
        raise RecipeServiceError(f"레시피를 찾을 수 없습니다: {name}")
    if r.created_by != user.id and not user.is_system_admin:
        raise RecipeServiceError("올린 사람 또는 관리자만 내릴 수 있습니다")
    if replaced_by:
        if replaced_by == name:
            raise RecipeServiceError("대신 쓸 레시피가 자기 자신입니다")
        alt = await get_recipe(db, replaced_by)
        if alt is None:
            raise RecipeServiceError(f"대신 쓸 레시피를 찾을 수 없습니다: {replaced_by}")
        if alt.deprecated_at is not None:
            raise RecipeServiceError(f"대신 쓸 레시피도 내린 것입니다: {replaced_by}")
    r.deprecated_at = datetime.now(timezone.utc)
    r.deprecated_reason = (reason or "")[:1000]
    r.replaced_by = replaced_by or None
    await db.commit()
    return {"name": name, "deprecated": True, "reason": r.deprecated_reason, "replaced_by": r.replaced_by}


# ── 기동 때 리포 씨앗 · 데이터 뿌리에서 읽어 들이기 ──────────────────────────
def _load_roots() -> list:
    """씨앗(platform/recipes, git) 먼저, 그다음 내보낸 자리(데이터 뿌리) — 같은 폴더면 한 번(R-09, 2026-11-25)."""
    roots = []
    for p in (settings.recipe_seed_path, settings.recipe_export_path):
        if all(p.resolve() != q.resolve() for q in roots):
            roots.append(p)
    return roots


async def load_exported(db: AsyncSession) -> int:
    """리포 씨앗(platform/recipes/*/)과 데이터 뿌리에 내보낸 등록 판을 DB 에 없으면 넣는다(origin=git). 넣은 수 반환."""
    from datetime import datetime, timezone
    added = 0
    for doc in [d for root in _load_roots() for d in registry.iter_exported(root)]:
        name, version, code = doc["name"], int(doc["version"]), doc["code"]
        sha = registry.sha256_text(code)
        r = await get_recipe(db, name)
        if r is None:
            r = Recipe(name=name, domain="report", created_by=None, origin="git")
            db.add(r)
            await db.flush()
        existing = await get_version(db, r.id, version)
        if existing is not None:
            continue
        v = RecipeVersion(
            recipe_id=r.id, version=version, code=code, code_sha256=sha,
            meta=doc.get("meta") or {}, status="registered",
            checks={"static_ok": True, "selftest_ok": True, "from_git": True},
            gate=doc.get("gate") or {"from_git": True},
            registered_at=datetime.now(timezone.utc),
        )
        db.add(v)
        if r.current_version is None or version > r.current_version:
            r.current_version = version
        added += 1
    if added:
        await db.commit()
    return added
