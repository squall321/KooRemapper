# 자동 파이프라인 전각도 낙하 해석 — profile · 확인 · 제출(idem_key) · 사슬 나아가기 · 상태 다섯 낱말 · 결과 봉투(KR-AP2)
"""포털 계약 v1.1 §2 · 계획 docs/01-plan/features/auto-pipeline-1127.plan.md · 사용자 결정 11-27(맥락 1 · 3절).

사슬 — 원천 세션의 덱 → 실행 세션(제출 계정 소유)에 복사 → op `stcx_fullangle_drop` 잡 → 그 잡이 Slurm 잡 번호를 얻으면 op
`postprocess` 예약(job_key `stcx:<번호>`) → 예약이 sphere 리포트를 반입하면 done. 사슬은 `auto_status` · `auto_result` 를 부를 때와
워커가 스캔마다 쓸 때(`advance_due` — 안의 잡이 끝났거나 Slurm 번호를 얻은 실행) 앞으로 민다 — 아무도 묻지 않아도 끝나고
`dynaforge.auto_run.finished` 가 난다. 제출 잡 · 예약 잡은 워커가 평소처럼 돌린다.

판정 — 요청에 campaign_id(선택)를 주면 그 캠페인의 기준값 묶음(set_campaign_criteria)으로 리포트의 각도별 파트 값을 재어 pass · fail 을
낸다(사용자 결정 12-03 D3 — 기준 출처는 criteria_source · limit_source 에 캠페인으로). 주지 않으면 예전처럼 기준이 없다(11-27 「기준
없이 수치만」) — verdict 는 unknown 이고 metrics 에 limit 이 없다. 수치의 단위는 sphere
리포트의 단위계에서 읽는다 — KooD3plotReader `koo_deep_report/ontology/package.py` 의 환산표와 같다(ton-mm-s · g-mm-ms 는 MPa,
SI 는 Pa 를 MPa 로, ton-mm-ms 는 일관 단위계가 아니라 모름). 단위계를 모르거나 검출되지 않았으면 응력 · G 는 싣지 않고 notes 에 까닭.
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil

import ulid
from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.orm import aliased
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import SessionLocal
from app.models import AutoRun, ImpactReport, Job, Session, SessionFile, User
from app.modules.auto import services as src
from app.modules.auto.services import AutoError
from app.modules.sessions import attachment
from app.runner import catalog
from app.shared import storage, visibility
from app.shared.errors import short_error

logger = logging.getLogger(__name__)
STCX_OP = "stcx_fullangle_drop"
POSTPROCESS_OP = "postprocess"
NCPU_DEFAULT = 2                       # stcx 는 각도마다 Slurm 잡 하나 — ncpu 기본 2(SmartTwinMCP)
PROFILES = {
    "fullangle_162": {"num_directions": 162, "title": "전각도 낙하 — Fibonacci 162 방향"},
    "fullangle_26": {"num_directions": 26, "title": "전각도 낙하 — Fibonacci 26 방향"},
}
_IDEM = re.compile(r"[0-9a-f]{64}")
_JOB_FAILED = {"failed", "error", "timeout"}
_JOB_CANCELLED = {"canceled", "cancelled"}
TERMINAL = {"done", "failed", "cancelled"}
# 쓸기(advance_due)가 사슬을 밀다 깨진 실행 → 이 프로세스 안에서 잇달아 깨진 수(밀면 지운다). _CRASH_LIMIT 번 잇달아 깨지면 그 실행을 까닭과
# 함께 failed 로 닫는다 — 실행 하나의 결함이 스캔마다 다시 골라져 쓸기의 자리(50)를 막고 끝없이 되풀이되지 않게(검토 2차). 잠깐의 DB 탈
# (교착 · 끊김)은 대개 다음 스캔에 지나가므로 한 번에 닫지 않는다. 다시 띄우면 처음부터 센다.
_CRASH_LIMIT = 3
_CRASHES: dict[str, int] = {}
# 단위계(sphere summary.unit_system.id) → 응력 단위 · 배수(MPa 로) — KooD3plotReader ontology/package.py 의 환산표
_STRESS = {"ton-mm-s": ("MPa", 1.0), "g-mm-ms": ("MPa", 1.0), "SI": ("MPa", 1e-6), "si": ("MPa", 1e-6)}
CRITERIA_SOURCE = ("요청의 campaign_id — DynaForge 캠페인 기준값 묶음(set_campaign_criteria). 주지 않으면 기준이 없습니다(verdict unknown)")
# 캠페인 기준의 지표 축 → 결과 봉투의 글(축 · 단위 · 값 읽기는 campaigns.angles.MARGIN_AXES 가 정본)
_AXIS_LABEL = {"tension_principal_stress": "최대 주응력(인장)", "von_mises": "von Mises 응력", "compressive_strain": "압축 변형률",
               "board_strain_ue": "보드 변형률", "effective_plastic_strain": "유효 소성 변형률"}
_STRESS_AXES = {"tension_principal_stress", "von_mises"}


def app_version() -> str:
    """앱 판 — 비지 않는 글이다(계약 v1.1 §2 · 포털 13c3ac3e — 비거나 null 이면 포털이 결과 봉투를 버린다). 배포된 빌드의 커밋
    (bin/BUILD_INFO.txt — health 의 revision 과 같다) 앞 8자리, 모르면 "unknown". 런타임에 git 이 없어 그 밖의 빌드 커밋은 없다."""
    from app.shared.buildinfo import build_info
    try:
        commit = (build_info(settings.kooremapper_bin) or {}).get("revision")
    except Exception:  # noqa: BLE001 — 판을 못 읽어도 결과를 잃지 않는다
        commit = None
    return str(commit).strip()[:8] if commit and str(commit).strip() else "unknown"


async def submit_user(db) -> User | None:
    email = (settings.auto_submit_email or "").strip().lower()
    if not email:
        return None
    return (await db.execute(select(User).where(User.email.ilike(email), User.is_active.is_(True)))).scalar_one_or_none()


async def profiles(db) -> dict:
    return {
        "app_version": app_version(),
        "service_identity": await submit_user(db) is not None,
        "profiles": [{"id": pid, "title": p["title"], "inputs": [{"kind": "deck", "required": True}],
                      "cost": {"cores": p["num_directions"] * NCPU_DEFAULT, "minutes": None, "cluster": "stcx"},
                      "sync": False, "criteria_source": CRITERIA_SOURCE, "outputs": ["verdict", "metrics", "artifacts"]}
                     for pid, p in PROFILES.items()],
    }


def _profile(profile: str) -> dict:
    if profile not in PROFILES:
        raise AutoError("bad_profile", f"모르는 profile 입니다: {profile!r} — {', '.join(PROFILES)} 가운데 하나")
    return PROFILES[profile]


async def _source_session(db, user: User, subject: dict) -> Session | None:
    sid = ((subject or {}).get("refs") or {}).get("dynaforge")
    if not sid:
        return None
    s = await db.get(Session, str(sid))
    if s is None:
        return None
    if src.is_service(user) or s.user_id == user.id:
        return s
    owner = await db.get(User, s.user_id)
    return s if visibility.can_view(user, s, owner) else None


def _has_include(path) -> bool:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return any(line.lstrip().upper().startswith("*INCLUDE") for line in fh)
    except OSError:
        return False


async def _stcx_off() -> list[str]:
    from app.worker.runner_loop import _stcx_disabled
    return _stcx_disabled()


async def _campaign(db, user: User, campaign_id: str | None):
    """판정에 쓸 캠페인 — 만든 사람 또는 서비스 계정(auto_* 는 모두 읽는다)만. 없거나 못 보면 None."""
    from app.models import Campaign
    if not campaign_id:
        return None
    c = await db.get(Campaign, str(campaign_id))
    return c if c is not None and (src.is_service(user) or c.created_by == user.id) else None


def _missing_campaign(campaign_id: str) -> dict:
    return {"kind": "campaign", "why": f"판정에 쓸 캠페인 {campaign_id!r} 를 찾을 수 없거나 볼 수 없습니다(list_campaigns 의 id)"}


async def check(db, user: User, subject: dict, profile: str, campaign_id: str | None = None) -> dict:
    """제출하지 않는다 — 읽기만(계약 §2 · §4-2). 빠진 것을 모두 모아 한 번에 말한다."""
    _profile(profile)
    missing: list[dict] = []
    subject = subject or {}
    if campaign_id and await _campaign(db, user, campaign_id) is None:
        missing.append(_missing_campaign(campaign_id))
    if not subject.get("project"):
        missing.append({"kind": "project_key", "why": "이 세션의 허브 과제가 비었습니다 — update_session 의 task_key 로 넣으십시오"})
    if not subject.get("revision"):
        missing.append({"kind": "revision", "why": "이 세션의 개발 단계가 비었습니다 — update_session 의 dev_rev 로 넣으십시오"})
    s = await _source_session(db, user, subject)
    deck = None
    if s is None:
        missing.append({"kind": "input", "name": "session", "why": "subject.refs.dynaforge 의 세션을 찾을 수 없거나 볼 수 없습니다"})
    elif await db.scalar(select(src.run_copy(s.id))):
        missing.append({"kind": "input", "name": "run_session", "why": "자동 실행이 만든 사본 세션입니다 — 덱을 올린 원천 세션을 지정하십시오"})
    else:
        decks = [f for f in await src.session_inputs(db, s) if src.is_deck(f.filename)]
        if len(decks) != 1:
            names = ", ".join(f.filename for f in decks) or "없음"
            missing.append({"kind": "input", "name": "deck",
                            "why": f"낼 덱이 하나여야 합니다(지금 {len(decks)}개 — {names})"})
        else:
            deck = decks[0]
            if held := await attachment.hold(db, s):
                missing.append(held)
            if _has_include(storage.abs_path(deck.rel_path)):
                missing.append({"kind": "input", "name": "deck_include",
                                "why": f"{deck.filename} 에 *INCLUDE 가 있습니다 — stcx 는 덱 파일 하나만 받습니다(extract-parts 로 펼친 덱을 올리십시오)"})
    off = await _stcx_off()
    if off:
        missing.append({"kind": "infra", "why": "stcx 제출이 꺼져 있습니다 — " + " · ".join(off) + " 가 비었습니다"})
    if not settings.auto_drop_infra_ready:
        missing.append({"kind": "infra", "why": "클러스터 공유 폴더(KooSlurm SH-01 · 02) 전입니다 — 업로드한 덱을 계산 노드가 못 읽습니다"
                                               "(풀리면 KOORM_AUTO_DROP_INFRA_READY 를 켜십시오)"})
    if await submit_user(db) is None:
        missing.append({"kind": "permission", "why": "제출 계정이 정해지지 않았습니다(KOORM_AUTO_SUBMIT_EMAIL — 운영이 정합니다)"})
    # 빈 sha 는 재서 답에 싣되 남기지 않는다 — 확인은 아무것도 바꾸지 않는다(계약 §4-2 · 커밋하지 않으면 세션이 닫힐 때 버린다)
    inputs = [src.input_item(deck)] if deck is not None else []
    return {"ready": not missing, "missing": missing, "inputs": inputs}


async def _run(db, user: User, run_ref: str) -> AutoRun:
    run = await db.get(AutoRun, str(run_ref))
    if run is None or not (src.is_service(user) or run.created_by == user.id):
        raise AutoError("not_found", f"실행을 찾을 수 없습니다: {run_ref!r}")
    return run


def _copy_deck(origin, dest) -> str | None:
    """덱을 복사하고 복사본의 sha256 을 잰다 — 원본이 없으면 None."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copy2(origin, dest)
    except FileNotFoundError:
        return None
    return storage.sha256_of(dest)


def _deck_changed() -> AutoError:
    why = "확인하는 사이에 원천 덱이 바뀌었습니다 — 다시 확인한 뒤 내십시오"
    return AutoError("not_ready", why, missing=[{"kind": "input", "name": "deck", "why": why}])


async def _rolled_back(xid: str) -> bool:
    """그 트랜잭션이 되감겼나 — 커밋의 답을 잃었을 때 다른 연결로 묻는다. 아직 도는 중이거나 모르면 False."""
    async with SessionLocal() as probe:
        return await probe.scalar(text("SELECT pg_xact_status(CAST(CAST(:xid AS text) AS xid8))"), {"xid": xid}) == "aborted"


async def submit(db, user: User, subject: dict, profile: str, idem_key: str, campaign_id: str | None = None) -> dict:
    p = _profile(profile)
    if not isinstance(idem_key, str) or not _IDEM.fullmatch(idem_key):
        raise AutoError("bad_idem_key", "idem_key 는 64자 소문자 16진수입니다(계약 §2)")
    # 부른 사람이 그 실행을 볼 수 있나 — 차례대로 온 중복과 커밋에서 부딪힌 중복이 같은 규칙을 쓴다. 되감으면 user 가 만료되므로 먼저 읽어 둔다
    uid, service = user.id, src.is_service(user)
    old = (await db.execute(select(AutoRun).where(AutoRun.idem_key == idem_key))).scalar_one_or_none()
    if old is not None:
        # 같은 idem_key 는 처음 낸 실행 그대로 — subject · profile · campaign_id 가 달라도 견주지 않는다(계약 §2 · MCP auto_submit · TOOLS.md)
        if not (service or old.created_by == uid):
            raise AutoError("not_found", "이 idem_key 의 실행을 볼 수 없습니다")
        await advance(db, old)
        return {"run_ref": old.run_ref, "state": state_of(old, await _jobs(db, old))["state"], "created": False}
    got = await check(db, user, subject, profile, campaign_id)
    if not got["ready"]:
        raise AutoError("not_ready", "입력이 갖춰지지 않았습니다 — missing 을 보십시오", missing=got["missing"])
    owner = await submit_user(db)
    source = await _source_session(db, user, subject)
    want = got["inputs"][0]                      # 확인한 그 덱만 낸다 — 그사이 갈린 덱은 이름이 같아도 내지 않는다
    deck = next((f for f in await src.session_inputs(db, source) if str(f.id) == want["ref"]), None) if source is not None else None
    if deck is None:
        raise _deck_changed()
    run_ref = ulid.new().str
    sid = ulid.new().str
    run_session = Session(id=sid, user_id=owner.id, name=f"자동 실행 {run_ref}", visibility="private",
                          storage_path=storage.session_rel_dir(owner.id, sid),
                          description=f"자동 파이프라인 — 원천 세션 {source.id} · profile {profile}",
                          task_key=subject.get("project"), dev_rev=subject.get("revision"))
    rel = f"{run_session.storage_path}/{deck.filename}"
    dest = storage.abs_path(rel)
    copied = await asyncio.to_thread(_copy_deck, storage.abs_path(deck.rel_path), dest)
    if copied is None or copied != want["sha256"]:
        dest.unlink(missing_ok=True)
        raise _deck_changed()
    xid = None                                   # 이 제출의 트랜잭션 — 커밋의 답을 잃었을 때 결과를 묻는다
    try:
        db.add(run_session)
        await db.flush()
        xid = await db.scalar(text("SELECT pg_current_xact_id()::text"))
        db.add(SessionFile(session_id=sid, filename=deck.filename, rel_path=rel, kind="input",
                           size_bytes=deck.size_bytes, sha256=copied))
        args = {"model": deck.filename, "num_directions": p["num_directions"], "job_name": f"auto-{run_ref}",
                "postprocess_enabled": True, "auto_sphere": True}
        errs = catalog.validate_args(STCX_OP, args)
        if errs:
            raise AutoError("bad_args", "; ".join(errs))
        job = Job(id=ulid.new().str, session_id=sid, user_id=owner.id, operation=STCX_OP, args=args, status="queued")
        db.add(job)
        run = AutoRun(run_ref=run_ref, idem_key=idem_key, profile=profile, subject=subject, inputs=got["inputs"],
                      source_session_id=source.id, run_session_id=sid, stcx_job_id=job.id, stage="stcx", created_by=user.id,
                      campaign_id=campaign_id or None)
        db.add(run)
        await db.commit()
    except IntegrityError:
        # 무엇이 어긋났는지는 다시 읽어 가린다 — 되감으면 읽은 객체(user …)가 만료돼 속성을 읽지 못한다(비동기 세션). 받은 글자만 쓴다.
        await db.rollback()
        dest.unlink(missing_ok=True)
        old = (await db.execute(select(AutoRun).where(AutoRun.idem_key == idem_key))).scalar_one_or_none()
        if old is not None:                      # 같은 idem_key 를 그사이 다른 호출이 냈다 — 볼 수 있으면 그 실행을 돌려준다
            if not (service or old.created_by == uid):      # 남이 냈다 — 차례대로 온 중복과 같은 답(예전엔 남의 실행을 돌려줬다)
                raise AutoError("not_found", "이 idem_key 의 실행을 볼 수 없습니다")
            return {"run_ref": old.run_ref, "state": state_of(old, await _jobs(db, old))["state"], "created": False}
        from app.models import Campaign
        if campaign_id and await db.get(Campaign, str(campaign_id)) is None:
            # 확인 뒤 · 커밋 전에 캠페인이 지워졌다(FK) — 중복으로 읽어 없는 실행을 찾다 500 이던 것(검토 3차). 확인과 같은 답을 준다.
            raise AutoError("not_ready", "입력이 갖춰지지 않았습니다 — missing 을 보십시오", missing=[_missing_campaign(campaign_id)])
        raise
    except BaseException:
        # 커밋의 답만 잃었을 수 있다 — 되감긴 것이 확인된 사본만 지운다. 실행이 섰는데 덱을 지우면 그 실행은 영영 덱이 없다
        try:
            await db.rollback()
            if xid is None or await _rolled_back(xid):
                dest.unlink(missing_ok=True)
            else:
                logger.warning("자동 실행 %s 의 커밋이 확인되지 않아 덱 사본을 남긴다", run_ref)
        except Exception:  # noqa: BLE001 — 정리가 깨져도 처음 실패를 말한다
            logger.exception("자동 실행 %s 의 커밋 결과를 묻지 못했다 — 덱 사본을 남긴다", run_ref)
        raise
    return {"run_ref": run_ref, "state": "queued", "created": True}


async def _jobs(db, run: AutoRun) -> tuple[Job | None, Job | None]:
    a = await db.get(Job, run.stcx_job_id) if run.stcx_job_id else None
    b = await db.get(Job, run.postprocess_job_id) if run.postprocess_job_id else None
    return a, b


def _close(run: AutoRun, stage: str, detail: str | None = None) -> None:
    """끝낸다 — 끝난 시각은 이 실행을 적는 트랜잭션 안의 DB 시각(바뀐 것 목록의 울타리 · changes/services.py 머리글). 커밋 뒤
    refresh 로 값을 다시 받는다(advance). 끝나는 길이 무엇이든(쓸기 · auto_status · auto_result · 취소) 쓸기가 센 깨짐 수를 지운다 — 끝난
    실행은 쓸기가 다시 고르지 않아 남은 수가 프로세스 내내 쌓였다(검토 3차)."""
    run.stage, run.detail, run.finished_at = stage, detail, func.clock_timestamp()
    _CRASHES.pop(run.run_ref, None)


async def advance(db, run: AutoRun) -> None:
    """사슬을 한 걸음씩 민다 — 여러 번 불러도 같다. 끝난 실행은 그대로.

    실행 행을 잠그고 새로 읽은 뒤 판단한다 — 워커의 쓸기와 auto_status 가 같은 실행을 함께 밀면 후처리 예약이 둘 생겼다.
    잠금 차례는 실행 세션 행(FOR KEY SHARE) → 실행 행(FOR UPDATE)이다. 세션 지우기는 세션 행을 잠근 뒤 SET NULL 로 실행 행에 오고, 후처리
    예약 잡을 넣으면 FK 가 세션 행에 KEY SHARE 를 건다 — 실행 행부터 잠그면 둘이 서로를 기다려 교착이었다(검토 2차). 세션 행의 KEY SHARE
    는 세션 고치기(이름 · 공개 범위 — 열쇠가 아닌 칸)와는 부딪히지 않는다. 세션이 이미 지워졌으면 잠글 행이 없고 안의 잡도 함께 지워져
    아래에서 「잡이 없다」 로 닫는다."""
    if run.stage in TERMINAL:
        return
    run_session = select(AutoRun.run_session_id).where(AutoRun.run_ref == run.run_ref).scalar_subquery()
    # read=True 와 함께여야 FOR KEY SHARE 다 — key_share 만 주면 FOR NO KEY UPDATE(세션 고치기와 부딪힌다 · 검토 3차)
    await db.execute(select(Session.id).where(Session.id == run_session).with_for_update(read=True, key_share=True))
    await db.execute(select(AutoRun).where(AutoRun.run_ref == run.run_ref).with_for_update()
                     .execution_options(populate_existing=True))
    stcx, pp = await _jobs(db, run)
    if run.stage == "stcx":
        if stcx is None:
            _close(run, "failed", "stcx 잡이 없습니다")
        elif stcx.status in _JOB_FAILED:
            _close(run, "failed", f"stcx 제출 · 해석 실패 — {stcx.error_summary or stcx.status}")
        elif stcx.status in _JOB_CANCELLED:
            _close(run, "cancelled", "stcx 잡이 취소됐습니다")
        else:
            slurm = (stcx.external_ref or {}).get("slurm_job_id")
            if slurm:
                # 잡 만들기 라우트와 같은 검사 — 인자 · 과제 메타(dev_rev 는 parse_stage). 소속은 서비스 계정이라 비운다.
                from app.modules.reports.services import build_eng_meta
                args = {k: v for k, v in {"job_key": f"stcx:{slurm}", "sim_type": "fullangle_drop",
                                          "job_name": f"auto-{run.run_ref}", "project": run.subject.get("project"),
                                          "dev_rev": run.subject.get("revision")}.items() if v}
                errs = catalog.validate_args(POSTPROCESS_OP, args)
                try:
                    build_eng_meta(args.get("project"), args.get("dev_rev"))
                except ValueError as exc:
                    errs.append(f"과제 메타 — {exc}")
                if errs:
                    _close(run, "failed", "후처리 예약 인자가 틀렸습니다 — " + "; ".join(errs))
                else:
                    pp = Job(id=ulid.new().str, session_id=stcx.session_id, user_id=stcx.user_id, operation=POSTPROCESS_OP,
                             status="queued", external_ref={"affiliation": ""}, args=args)
                    db.add(pp)
                    run.postprocess_job_id, run.stage = pp.id, "postprocess"
            elif stcx.status == "succeeded":
                _close(run, "failed", "stcx 잡은 끝났는데 Slurm 잡 번호가 없습니다 — 후처리 예약을 걸 수 없습니다")
    if run.stage == "postprocess":
        if pp is None:
            pp = await db.get(Job, run.postprocess_job_id)
        if pp is None:
            _close(run, "failed", "후처리 예약 잡이 없습니다")
        elif pp.status == "succeeded":
            ids = (pp.external_ref or {}).get("report_ids") or (pp.resolved_cmd or {}).get("report_ids") or []
            if ids:
                run.report_id = str(ids[0])
                _close(run, "done")
            else:
                _close(run, "failed", "후처리 예약은 끝났는데 반입한 리포트가 없습니다")
        elif pp.status in _JOB_FAILED:
            _close(run, "failed", f"후처리 반입 실패 — {pp.error_summary or pp.status}")
        elif pp.status in _JOB_CANCELLED:
            _close(run, "cancelled", "후처리 예약이 취소됐습니다")
    await db.commit()
    await db.refresh(run)               # updated_at 은 DB 가 고친다(onupdate) — 읽기 전에 다시 받는다


async def advance_due(limit: int = 50) -> int:
    """워커가 스캔마다 부른다 — 안의 잡이 움직인 실행(stcx 잡이 끝났거나 Slurm 번호를 얻었다 · 후처리 예약이 끝났다 · 잡이 없다)을
    민다. 포털이 auto_status 를 묻지 않아도 실행이 끝나고 끝난 시각은 그 트랜잭션 안에서 적힌다. 실행마다 따로 커밋하고, 하나가 깨져도
    다음 실행을 본다 — 같은 실행이 _CRASH_LIMIT 번 잇달아 깨지면 failed 로 닫아 다음 쓸기가 고르지 않는다. 민 실행 수를 돌려준다."""
    stcx, pp = aliased(Job), aliased(Job)
    ended = sorted(_JOB_FAILED | _JOB_CANCELLED | {"succeeded"})
    moved = or_(
        and_(AutoRun.stage == "stcx", or_(stcx.id.is_(None), stcx.status.in_(ended),
                                          stcx.external_ref["slurm_job_id"].astext.is_not(None))),
        and_(AutoRun.stage == "postprocess", or_(pp.id.is_(None), pp.status.in_(ended))),
    )
    async with SessionLocal() as db:
        refs = list((await db.execute(
            select(AutoRun.run_ref).outerjoin(stcx, stcx.id == AutoRun.stcx_job_id)
            .outerjoin(pp, pp.id == AutoRun.postprocess_job_id)
            .where(AutoRun.stage.not_in(TERMINAL), moved).order_by(AutoRun.created_at).limit(limit)
        )).scalars())
        await db.commit()
        for ref in refs:
            try:
                run = await db.get(AutoRun, ref)
                if run is not None:
                    await advance(db, run)
                _CRASHES.pop(ref, None)
            except Exception as exc:  # noqa: BLE001 — 실행 하나가 깨져도 다음 실행을 민다
                logger.exception("auto run %s advance crashed", ref)
                await db.rollback()
                n = _CRASHES[ref] = _CRASHES.get(ref, 0) + 1
                if n >= _CRASH_LIMIT:
                    await _fail_crashed(db, ref, n, exc)
    return len(refs)


async def _fail_crashed(db, ref: str, n: int, exc: Exception) -> None:
    """잇달아 깨진 실행을 까닭과 함께 failed 로 닫는다(끝난 시각은 이 트랜잭션 안 — auto_run.finished 가 난다). 안의 잡(stcx · 후처리
    예약)은 건드리지 않는다 — 클러스터 잡은 여기서 멈추지 않는다. 실행 행만 잠근다(세션 지우기와 교착하지 않는다 — 넣는 행이 없다)."""
    try:
        run = (await db.execute(select(AutoRun).where(AutoRun.run_ref == ref).with_for_update()
                                .execution_options(populate_existing=True))).scalar_one_or_none()
        if run is not None and run.stage not in TERMINAL:
            _close(run, "failed", f"사슬을 {n}번 잇달아 밀지 못했습니다 — {short_error(exc)} (안의 잡은 그대로입니다)")
            await db.commit()
            logger.warning("auto run %s failed after %d crashes in a row", ref, n)
        else:
            await db.rollback()
        _CRASHES.pop(ref, None)
    except Exception:  # noqa: BLE001 — 실패를 적다 깨져도 다음 실행은 민다(다음 쓸기가 다시 센다)
        logger.exception("auto run %s: 잇달아 깨진 것을 적지 못했다", ref)
        await db.rollback()


def state_of(run: AutoRun, jobs: tuple[Job | None, Job | None]) -> dict:
    """안의 걸음 → 계약의 다섯 낱말(queued · running · done · failed · cancelled)과 사람 글."""
    stcx, _ = jobs
    if run.stage in TERMINAL:
        return {"state": run.stage, "detail": run.detail or {"done": "끝났습니다", "cancelled": "취소됐습니다"}.get(run.stage, "")}
    slurm = (stcx.external_ref or {}).get("slurm_job_id") if stcx is not None else None
    if run.stage == "stcx":
        if stcx is not None and stcx.status == "queued":
            return {"state": "queued", "detail": "stcx 제출을 기다립니다"}
        return {"state": "running", "detail": f"stcx 해석 중(Slurm {slurm})" if slurm else "stcx 에 제출하는 중"}
    return {"state": "running", "detail": f"sphere 리포트 반입을 기다립니다(Slurm {slurm})"}


async def list_runs(db, user: User, *, limit: int, offset: int) -> dict:
    """내가 낸 실행 목록 — 최근 것부터 한 쪽 {items, total, truncated, limit, offset}(콘솔 자동 파이프라인 화면 · 12-03 콘솔 UX U2).

    시야는 실행 하나(_run)와 같다 — 낸 사람, 서비스 계정은 모두. 이 쪽의 끝나지 않은 실행은 status 처럼 사슬을 한 걸음 민 뒤 state 를
    낸다 — 목록과 실행 하나의 상태가 갈리지 않게(안의 잡이 막 끝났는데 목록만 running 이던 것). 민 걸음은 실행마다 가둔다 — 하나가 깨지면
    그 실행만 되돌리고 그 줄에 `advance_error`(짧은 까닭)를 실어 마지막 상태로 낸다(예전엔 목록 전체가 500 — 검토 12-04). 잇달아 깨진 실행을
    닫는 것은 워커의 쓸기(advance_due)가 한다."""
    conds = [] if src.is_service(user) else [AutoRun.created_by == user.id]
    total = (await db.execute(select(func.count()).select_from(AutoRun).where(*conds))).scalar_one()
    runs = list((await db.execute(select(AutoRun).where(*conds).order_by(AutoRun.created_at.desc(), AutoRun.run_ref.desc())
                                  .limit(limit).offset(offset))).scalars())
    refs = [r.run_ref for r in runs]       # 되돌리면 행의 칸이 만료된다 — 열쇠는 미리 적어 둔다
    broke: dict[str, str] = {}
    for ref, r in [(r.run_ref, r) for r in runs if r.stage not in TERMINAL]:
        try:
            if broke:                     # 앞 실행에서 되돌렸다 — 만료된 행을 다시 읽고 민다
                await db.refresh(r)
                if r.stage in TERMINAL:
                    continue
            await advance(db, r)
        except Exception as exc:  # noqa: BLE001 — 실행 하나가 깨져도 목록은 낸다
            logger.exception("auto run %s advance crashed (list)", ref)
            await db.rollback()
            broke[ref] = short_error(exc)
    if broke:   # 되돌리면 읽은 행이 만료된다 — 이 쪽을 다시 읽는다(차례 그대로)
        fresh = {x.run_ref: x for x in (await db.execute(select(AutoRun).where(AutoRun.run_ref.in_(refs))
                                                          .execution_options(populate_existing=True))).scalars()}
        runs = [fresh[x] for x in refs if x in fresh]
    ids = {i for r in runs for i in (r.stcx_job_id, r.postprocess_job_id) if i}
    jobs = {j.id: j for j in (await db.execute(select(Job).where(Job.id.in_(ids)))).scalars()} if ids else {}
    items = []
    for r in runs:
        st = state_of(r, (jobs.get(r.stcx_job_id), jobs.get(r.postprocess_job_id)))
        items.append({"run_ref": r.run_ref, "idem_key": r.idem_key, "profile": r.profile, "subject": r.subject,
                      "campaign_id": r.campaign_id, "report_id": r.report_id, **st,
                      "created_at": src.zulu(r.created_at), "updated_at": src.zulu(r.updated_at),
                      "finished_at": src.zulu(r.finished_at),
                      **({"advance_error": broke[r.run_ref]} if r.run_ref in broke else {})})
    return {"items": items, "total": total, "truncated": offset + len(runs) < total, "limit": limit, "offset": offset}


async def status(db, user: User, run_ref: str) -> dict:
    run = await _run(db, user, run_ref)
    await advance(db, run)
    st = state_of(run, await _jobs(db, run))
    return {**st, "progress": None, "updated_at": src.zulu(run.updated_at)}


def _metrics(report: ImpactReport, *, judged: bool = False, campaign: bool = False) -> tuple[list[dict], list[str]]:
    """수치와 notes — judged 는 캠페인 기준으로 잰 수치가 하나라도 있나, campaign 은 실행에 판정 캠페인이 있나."""
    summ = report.summary or {}
    us = summ.get("unit_system") if isinstance(summ.get("unit_system"), dict) else None
    out, notes = [], []
    if us is None:
        notes.append("이 리포트에 단위계 기록이 없습니다(옛 산출물) — 최대 응력 · 최대 가속도는 단위를 몰라 싣지 않았습니다")
    elif not us.get("detected"):
        notes.append(f"생성기가 단위계를 검출하지 못했습니다({us.get('note') or '사유 없음'}) — 최대 응력 · 최대 가속도는 싣지 않았습니다")
    else:
        stress = (summ.get("worst_stress") or {}).get("value")
        unit = _STRESS.get(str(us.get("id")))
        if stress is not None and unit:
            out.append({"name": "peak_stress", "label": "최대 응력(전 각도)", "unit": unit[0],
                        "value": float(f"{float(stress) * unit[1]:.9g}"), "limit": None, "limit_source": None,
                        "verdict": "unknown"})
        elif stress is not None:
            notes.append(f"단위계 {us.get('id')!r} 의 응력 단위를 정할 수 없습니다 — 최대 응력은 싣지 않았습니다")
        g = (summ.get("worst_g") or {}).get("value")
        if g is not None:
            out.append({"name": "peak_acceleration", "label": "최대 가속도(전 각도)", "unit": "G", "value": float(g),
                        "limit": None, "limit_source": None, "verdict": "unknown"})
    for key, label in (("successful_runs", "끝난 각도"), ("failed_runs", "실패한 각도")):
        v = summ.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append({"name": key, "label": label, "unit": "runs", "value": float(v), "limit": None,
                        "limit_source": None, "verdict": "unknown"})
    if not judged and campaign:
        # 캠페인을 줬는데 잰 기준이 없다 — 「campaign_id 를 주면」 은 틀린 말이다(검토 3차). 까닭은 판정이 앞에 적었다.
        notes.append("판정 캠페인의 기준값을 하나도 재지 못했습니다 — verdict 는 unknown 입니다(까닭은 위 notes)")
    elif not judged:
        notes.append("판정 기준이 정해지지 않았습니다 — verdict 는 unknown 입니다(요청에 campaign_id 를 주면 그 캠페인의 기준값으로 판정합니다)")
    if report.max_severity:
        notes.append(f"리포트 생성기의 최고 심각도 표시: {report.max_severity}(공학 합부가 아닙니다)")
    return out, notes


async def result(db, user: User, run_ref: str) -> dict:
    run = await _run(db, user, run_ref)
    await advance(db, run)
    if run.stage != "done":
        st = state_of(run, await _jobs(db, run))
        raise AutoError("not_done", f"실행이 끝나지 않았습니다({st['state']} — {st['detail']})")
    report = await db.get(ImpactReport, run.report_id)
    if report is None:
        raise AutoError("not_found", "반입된 리포트가 이 박스에 없습니다(지워졌을 수 있습니다)")
    verdict, judged, jnotes, source, kpis = "unknown", [], [], None, {}
    if run.campaign_id:
        verdict, judged, jnotes, source, kpis = await _judge(db, run.campaign_id, report)
    metrics, notes = _metrics(report, judged=bool(judged), campaign=bool(run.campaign_id))
    metrics, notes = judged + metrics, jnotes + notes
    manifest = (report.reservation or {}).get("manifest") or {}
    artifacts = [{"kind": "result_dir", "location": manifest["result_dir"]}] if manifest.get("result_dir") else []
    if not metrics:
        notes.append("실을 수 있는 수치가 없습니다 — 값이 없는 것이지 박스에 리포트가 없는 것이 아닙니다(report_summary 로 보십시오)")
    return {"run_ref": run.run_ref, "subject": run.subject, "profile": run.profile, "app_version": app_version(),
            "verdict": verdict, "criteria_source": source, "metrics": metrics, "kpis": kpis, "figures": [], "artifacts": artifacts,
            "inputs": run.inputs or [], "notes": notes, "finished_at": src.zulu(run.finished_at),
            "report_id": run.report_id}


async def _judge(db, campaign_id: str, report: ImpactReport) -> tuple[str, list[dict], list[str], str | None, dict]:
    """캠페인 기준값 묶음으로 리포트를 판정한다 → (verdict, 판정 수치, notes, 기준 출처 글, kpis).

    kpis — 포털 이월 계약 §7 꼴 {이름: {value, unit, criterion{op: "<", value}, verdict, where{pid, run}?, reason?}}(사용자 결정 12-12 DF-RL 5
    「이름 axis_partN · criterion {op: "<", value} — 지금 판정 경계 그대로 · metrics 목록은 그대로」). 이름은 `<축>_part<N>`, 무리 대상은
    `<축>_<무리 키>`(소문자 · [a-z0-9_] 밖 글자는 `_`) — 40 자를 넘거나 겹치면 `<축>_group<무리 차례>`(forks D2 (가) — 사용자 확인 전).
    잴 수 없던 기준도 value null · verdict unknown · reason 으로 싣는다(계약 v1.1 KPI 값 칸). where 는 잰 기준의 최대 자리(파트 · 각도 런).

    기준마다 그 대상(파트 하나 · 무리 — 무리는 campaigns.angles.resolve_group 으로, all 은 늘 모든 파트)의 지표 축 값을 각도마다
    재어(campaigns.angles.axis_value — 캠페인 여유 표와 같은 읽기) 그 최댓값을 기준과 견준다 — 같거나 넘으면 fail(여유 표의 「넘은 각도」 와 같은 경계). 하나라도 fail 이면 fail,
    모든 기준을 잴 수 있었고 모두 넘지 않았으면 pass, 잴 수 없는 기준이 남으면 unknown(지어내지 않는다 — 계약 §4-4). 응력 축은 리포트
    단위계로 MPa 를 정할 수 있을 때만 잰다."""
    from app.models import Campaign, ImpactCase
    from app.modules.campaigns import analysis as A
    from app.modules.campaigns import angles as G
    c = await db.get(Campaign, campaign_id)
    if c is None:
        return "unknown", [], ["판정에 쓸 캠페인이 지워졌습니다 — 기준 없이 unknown"], None, {}
    crit = await A.criteria(db, c.id)
    source = f"DynaForge 캠페인 {c.name}({c.id}) 기준값 {len(crit)}개"
    if not crit:
        return "unknown", [], [f"캠페인 {c.name} 에 기준값이 없습니다(set_campaign_criteria) — verdict 는 unknown"], source, {}
    groups = await A.part_groups(db, c.id)
    cases = [(ck, pm) for ck, pm in (await db.execute(select(ImpactCase.case_key, ImpactCase.parts_metrics)
                                                      .where(ImpactCase.report_id == report.id).order_by(ImpactCase.id))).all()
             if isinstance(pm, dict)]
    us = (report.summary or {}).get("unit_system")
    unit = _STRESS.get(str(us.get("id"))) if isinstance(us, dict) and us.get("detected") else None
    out, notes, states, kpis = [], [], [], {}
    for b in crit:
        axis = b["metric_axis"]
        kname = _kpi_name(axis, b, groups, kpis)
        kunit = G.MARGIN_AXES[axis][2] or "-"
        crit_obj = {"op": "<", "value": float(b["criterion_value"])}
        if b["part_id"] is not None:
            ids, who, tag = [b["part_id"]], f"파트 {b['part_id']}", f"part{b['part_id']}"
        elif (g := G.resolve_group(b["group_key"], groups)) is not None:
            ids, who, tag = g["part_ids"], f"무리 {b['group_key']}", b["group_key"]
        else:
            why = f"기준의 무리 {b['group_key']!r} 가 캠페인에 없습니다 — 그 기준은 재지 못했습니다"
            notes.append(why)
            states.append("unknown")
            kpis[kname] = {"value": None, "unit": kunit, "criterion": crit_obj, "verdict": "unknown", "reason": why}
            continue
        if axis in _STRESS_AXES and unit is None:
            why = f"{_AXIS_LABEL[axis]} 기준({who}) — 리포트 단위계로 MPa 를 정할 수 없어 재지 못했습니다"
            notes.append(why)
            states.append("unknown")
            kpis[kname] = {"value": None, "unit": kunit, "criterion": crit_obj, "verdict": "unknown", "reason": why}
            continue
        scale = unit[1] if axis in _STRESS_AXES else 1.0
        # 자리째 잰다 — 각도 런 · 파트마다(최대 자리가 where 다). 값은 예전 셈(G.axis_value — 무리의 최댓값)과 같다
        best = None
        for ck, pm in cases:
            for pid in (ids if ids is not None else [k for k in pm]):
                v = G.axis_value(pm, [pid], axis)
                if v is not None and (best is None or v * scale > best[0]):
                    best = (v * scale, pid, ck)
        if best is None:
            why = f"{_AXIS_LABEL[axis]} 기준({who}) — 리포트에 그 값이 없어 재지 못했습니다"
            notes.append(why)
            states.append("unknown")
            kpis[kname] = {"value": None, "unit": kunit, "criterion": crit_obj, "verdict": "unknown", "reason": why}
            continue
        value, limit = best[0], float(b["criterion_value"])
        v = "fail" if value >= limit else "pass"
        states.append(v)
        src_txt = " ".join(str(b[k]) for k in ("source_platform", "source_record_id", "version") if b.get(k))
        out.append({"name": f"{axis}:{tag}", "label": f"{_AXIS_LABEL[axis]} — {who}" + (f" · {b['failure_mode']}" if b.get("failure_mode") else ""),
                    "unit": kunit, "value": float(f"{value:.9g}"), "limit": limit,
                    "limit_source": f"캠페인 {c.name}" + (f" · {src_txt}" if src_txt else ""), "verdict": v})
        pid = int(best[1]) if str(best[1]).lstrip("-").isdigit() else best[1]
        kpis[kname] = {"value": float(f"{value:.9g}"), "unit": kunit, "criterion": crit_obj, "verdict": v,
                       "where": {"pid": pid, "run": best[2]}}
    verdict = "fail" if "fail" in states else "pass" if states and all(s == "pass" for s in states) else "unknown"
    notes.insert(0, f"캠페인 {c.name} 의 기준값 {len(crit)}개로 판정했습니다 — 넘은 기준 {states.count('fail')} · 못 잰 기준 "
                    f"{states.count('unknown')} · 판정 {verdict}")
    return verdict, out, notes, source, kpis


_KPI_NAME = re.compile(r"[a-z0-9_]{1,40}")


def _kpi_name(axis: str, b: dict, groups: list[dict], taken: dict) -> str:
    """계약 §7 KPI 이름(`[a-z0-9_]{1,40}`) — 파트는 `<축>_part<N>`, 무리는 `<축>_<무리 키>`(소문자 · 밖 글자 `_`), 길거나 겹치면
    `<축>_group<무리 차례>`. 그래도 겹치면(같은 대상 · 같은 축의 기준 둘) 뒤에 `_2` · `_3`."""
    if b.get("part_id") is not None:
        name = f"{axis}_part{b['part_id']}"
    else:
        key = re.sub(r"[^a-z0-9_]", "_", str(b.get("group_key") or "").strip().lower())
        name = f"{axis}_{key}"
        # 무리 키가 part<N> 꼴이면 파트 기준 이름을 차지하지 않게 group<차례>(검토 D10 — 무리 part1 이 앞이면 파트 1 이 _2 가 됐다)
        if not _KPI_NAME.fullmatch(name) or name in taken or re.fullmatch(r"part\d+", key):
            order = next((i for i, g in enumerate(groups, 1) if g.get("group_key") == b.get("group_key")), 0)
            name = f"{axis}_group{order}"
    base, n = name, 1
    while name in taken:
        n += 1
        name = f"{base[:40 - len(str(n)) - 1]}_{n}"
    return name


async def cancel(db, user: User, run_ref: str) -> dict:
    run = await _run(db, user, run_ref)
    await advance(db, run)
    if run.stage in TERMINAL:
        raise AutoError("not_cancellable", f"이미 끝난 실행입니다({run.stage})")
    stcx, _ = await _jobs(db, run)
    submitted = "이미 stcx 에 냈습니다 — 클러스터 잡은 여기서 취소하지 않습니다(KooSlurm 에서)"
    if run.stage != "stcx" or stcx is None or stcx.status != "queued":
        raise AutoError("not_cancellable", submitted)
    # 읽은 status 는 낡았을 수 있다(세션이 들고 있던 잡 · 그사이 워커가 집어 stcx 에 내는 중) — 아직 큐에 있을 때만 바꾸는 조건부 고침으로
    # 가린다. 못 바꿨으면 이미 낸 것과 같게 답한다(검토 3차 — 예전에는 running 을 canceled 로 덮고 실행을 닫았다).
    # 끝난 시각은 이 트랜잭션 안의 DB 시각 — 없으면 바뀐 것 목록에 job.finished 가 영영 안 났다(검토 2차 · changes/services.py 머리글)
    got = await db.execute(update(Job).where(Job.id == stcx.id, Job.status == "queued")
                           .values(status="canceled", error_summary="자동 파이프라인 취소", finished_at=func.clock_timestamp()))
    if got.rowcount != 1:
        await db.rollback()
        raise AutoError("not_cancellable", submitted)
    _close(run, "cancelled", "내기 전에 취소했습니다")
    await db.commit()
    return {"run_ref": run.run_ref, "state": "cancelled"}
