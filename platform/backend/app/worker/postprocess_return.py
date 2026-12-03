# 후처리 예약(7-1) — KooSlurm 귀환 매니페스트를 기다려 리포트를 예약자 명의로 반입하는 외부 잡
"""흐름 (계획 docs/01-plan/features/postprocess-reservation-1028.plan.md)

1. 잡 생성(`app.modules.jobs.routes.create_job`) — 소속을 검증해 `external_ref.affiliation` 에 얼린다(반입 때는
   요청이 없다). **토큰은 받지 않는다** — 도구 인자로 나르면 포털 절차 원장 · 챗 문맥에 평문으로 남는다(포털 확인,
   사용자 결정 10-29). 확인할 때마다 KooSlurm 위임 창구에서 잡 소유자의 kst_ 를 받는다(`_owner_token`).
2. 시작(`start`, 워커가 잡을 집은 직후) — 주소 · 위임 창구가 없으면 「구성 안 됨」. 같은 잡 키의 리포트가 이미 있으면
   그것으로 끝낸다(7-2). 아니면 외부 잡으로 걸어 두고 다음 스캔(≤15초)에 첫 확인을 한다.
3. 확인(`poll_due`) — 매니페스트 404 는 아직이다. 200 이면 판정(`judge`) → 받기 → 반입.
   404 가 이어지는데 클러스터 잡이 끝나 있으면 매니페스트가 영영 안 올 수 있다 — 드라이버가 EXIT trap
   전에 죽었거나(SIGKILL · 시간 초과), 매니페스트를 쓰기 전 판의 드라이버다(KooSlurm 10-28). 처음 보고 2분이
   지나도 그대로면 닫는다(NFS 지연). C(후처리 잡)가 도는 중이면(.prev 가 있다) 기다린다.

지키는 것 — **지어내지 않는다.** 성공 · 실패는 매니페스트가 말하는 대로이고, 까닭은 원문 그대로 옮긴다.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from itertools import islice
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import SessionLocal
from app.models import ImpactReport, Job, Session, User
from app.modules.reports import services as report_svc
from app.modules.reports.bridges import short_error
from app.reports.onto_package import OntoPackageError
from app.runner.kooslurm_client import MANIFEST_PATH, SSO_PATH, KooSlurmClient, mint_user_token
from app.runner.stcx_client import STATES_BAD, STATES_OK
from app.shared.text import one_line
from app.worker.runner_loop import _POLL_BATCH, _next_poll_delay

logger = logging.getLogger("koorm.worker")

OPERATION = "postprocess"
KIND = "kooslurm_return"
# sim_type → 받을 리포트 종류. 매니페스트 `reports[].kind` 와 같은 낱말이다.
REPORT_KIND = {"fullangle_drop": "sphere", "partial_impact": "impact"}
MANIFEST_SCHEMA = "smarttwin.return_manifest"
MANIFEST_VERSION = 1
JOB_KEY = re.compile(r"^stcx:([0-9]+)$")
# 예약 원장에 옮겨 적는 해석 조건(7-5). 리포트 자신의 값을 덮지 않고 `reservation.conditions` 에 둔다.
CONDITION_KEYS = ("height", "floor", "preset", "position_doe")
# 매니페스트 없이 잡이 끝난 것을 처음 보고 얼마 뒤에 닫나. 결과 폴더가 NFS 라 끝난 직후의 파일이 늦게 보일 수 있다 —
# 다시 볼 때 1분 이상 띄우라는 것이 KooSlurm 의 답이다(10-29). 횟수가 아니라 시각으로 잰다(첫 두 확인은 30초 간격이다).
_ENDED_GRACE = timedelta(minutes=2)
# 클러스터가 잡을 모른다(`/info` 404)를 몇 번 연달아 보면 닫나. 대시보드는 sacct 가 5초 상한에 걸려도 404 다.
_UNKNOWN_LIMIT = 3
_TERMINAL = STATES_OK | STATES_BAD
# 위임 창구에서 받은 토큰을 사람별로 잠깐 들고 있는다. 발급은 같은 사람 · 같은 이름의 직전 토큰을 회수하므로 확인마다
# 받으면 KooSlurm 에 회수된 토큰이 쌓인다. **프로세스 안에만** 있다(DB · 로그 · 번들에 없다) — 게이트웨이와 같은 까닭 ·
# 같은 꼴이다(만료 2분 전까지, 만료를 안 주면 10분).
_TOKEN_TTL_S = 600
_TOKENS: dict[str, tuple[str, float, str | None]] = {}

# 귀환 매니페스트의 이미지 출처(⑥, 계획 docs/01-plan/features/dropline-images-1124.plan.md). 남이 쓴 칸이고 리포트 노드의
# 곁 파일은 아무 사전이라(KooSlurm `_report_images` — 64 KB 이하) 아는 칸만 꼴을 보고 옮긴다. 판정 · `ok` 에는 닿지 않는다.
_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{7,40}")
_IMAGE_KIND = re.compile(r"[a-z][a-z0-9_]{0,31}")
IMAGE_TEXT_MAX = 80        # 노드 · 판 글자
IMAGE_LONG_MAX = 160       # SIF 경로 · 수집 실패 글
IMAGE_KINDS_MAX = 4        # 곁 파일 종류(sphere · impact …)
NO_REPORT_NODE = "리포트 노드 출처 없음"


def _missing_config() -> list[str]:
    return [name for name, value in (
        ("KOORM_STCX_BACKEND_URL", settings.stcx_backend_url),
        ("KOORM_KOOSLURM_SSO_SECRET", settings.kooslurm_sso_secret),
    ) if not str(value or "").strip()]


async def _owner_token(email: str) -> dict:
    """잡 소유자의 kst_ — 들고 있는 것이 살아 있으면 그것(`fresh: False`), 아니면 위임 창구에서 새로(`fresh: True`)."""
    hit = _TOKENS.get(email)
    if hit and hit[1] > time.monotonic():
        return {"ok": True, "token": hit[0], "fresh": False, "username": hit[2]}
    got = await mint_user_token(str(settings.stcx_backend_url).rstrip("/") + SSO_PATH,
                                settings.kooslurm_sso_secret, email, timeout=settings.kooslurm_timeout_sec)
    if not got.get("ok"):
        return got
    ttl = _TOKEN_TTL_S
    if got.get("expires_in"):
        ttl = max(0, min(ttl, int(got["expires_in"]) - 120))
    _TOKENS[email] = (got["token"], time.monotonic() + ttl, got.get("username"))
    return {"ok": True, "token": got["token"], "fresh": True, "username": got.get("username")}


def _close(job: Job, *, status: str, now: datetime, why: str | None = None, **extra) -> None:
    """잡을 끝낸다."""
    if extra:
        job.external_ref = {**(job.external_ref or {}), **extra}
    job.status = status
    job.finished_at = now
    job.external_poll_at = None
    if why:
        job.error_summary = why[:2000]


def cancel(job: Job) -> None:
    """사용자 취소 — 이 종류는 클러스터에 손대지 않으므로 기다림만 멈춘다."""
    _close(job, status="canceled", now=datetime.now(timezone.utc))


def _succeed(job: Job, report: ImpactReport, now: datetime, *, already: bool = False) -> None:
    _close(job, status="succeeded", now=now, report_ids=[report.id], already_ingested=already)
    job.progress = 100
    job.resolved_cmd = {**(job.resolved_cmd or {}), "report_ids": [report.id]}
    if already:
        job.warnings = [*(job.warnings or []),
                        f"같은 잡 키({report.external_job_key})의 리포트가 이미 있어 새로 반입하지 않았다 — 리포트 {report.id}"]
    elif report.source_file_id:
        job.output_file_ids = [report.source_file_id]


async def _report_by_key(db, job_key: str) -> ImpactReport | None:
    return (await db.execute(
        select(ImpactReport).where(ImpactReport.external_job_key == job_key)
    )).scalar_one_or_none()


def _tail_text(log_tail) -> str:
    """`log_tail{파일: [끝 20줄]}` → 사람이 읽는 글."""
    if not isinstance(log_tail, dict):
        return ""
    out = []
    for name, lines in log_tail.items():
        text = "\n".join(map(str, lines)) if isinstance(lines, list) else str(lines or "")
        if text.strip():
            out.append(f"[{name}]\n{text.strip()}")
    return "\n".join(out)


def judge(manifest: dict, *, sim_type: str) -> dict:
    """매니페스트 → `{"ok": True, "entry": …, "kind": …, "warnings": […]}` 또는 `{"ok": False, "why": …}`.

    ⚠ `ok` 보다 **`present` 를 먼저** 본다 — 후처리가 꺼진 잡은 `ok: true` 인데 리포트가 없다(작성기 `build`).
    """
    def no(why: str) -> dict:
        return {"ok": False, "why": why}

    if manifest.get("schema") != MANIFEST_SCHEMA or manifest.get("version") != MANIFEST_VERSION:
        return no(f"모르는 매니페스트 꼴이다(schema={manifest.get('schema')!r}, version={manifest.get('version')!r})"
                  f" — {MANIFEST_SCHEMA} v{MANIFEST_VERSION} 만 읽는다")
    job = manifest.get("job") if isinstance(manifest.get("job"), dict) else {}
    if job.get("sim_type") and job["sim_type"] != sim_type:
        return no(f"예약한 종류({sim_type})와 클러스터 잡의 종류({job['sim_type']})가 다르다 — job_key 를 확인하라")
    kind = REPORT_KIND[sim_type]
    entries = [r for r in manifest.get("reports") or [] if isinstance(r, dict)]
    entry = next((r for r in entries if r.get("kind") == kind), None)
    if manifest.get("stage") == "early_exit":
        why = f"드라이버가 일찍 끝났다(stage=early_exit, driver_rc={manifest.get('driver_rc')})"
        if entry and entry.get("reason"):
            why += f" — {entry['reason']}"
        return no(why)
    if entry is None:
        by = (manifest.get("postprocess") or {}).get("by")
        return no(f"매니페스트에 {kind} 리포트 항목이 없다(postprocess.by={by!r})")
    if not entry.get("present"):
        why = f"{kind} 리포트가 없다 — {entry.get('reason') or '까닭이 적혀 있지 않다'}"
        tail = _tail_text(entry.get("log_tail"))
        return no(why + (f"\n{tail}" if tail else ""))
    path = str(entry.get("path") or "")
    parts = PurePosixPath(path).parts
    if not path or path.startswith("/") or ".." in parts:
        return no(f"리포트가 결과 폴더 밖에 있다(path={path!r}) — 파일 REST 로 받을 수 없다")
    if not isinstance(entry.get("size"), int) or not entry.get("sha256"):
        return no("매니페스트의 리포트 항목에 크기 · sha256 이 없다")
    warnings = [f"{r.get('kind')} 리포트는 없다 — {r.get('reason') or '까닭 없음'}"
                for r in entries if r is not entry and not r.get("present")]
    # 리포트는 있는데 후처리가 0 이 아니게 끝났다 — unified_analyzer 의 rc 3 은 「분석 성공 · 렌더 실패」 다
    # (KooD3plotReader K-4). 실패로 접지 않고 반입하되, 그림이 빠졌을 수 있다고 남긴다.
    pp = manifest.get("postprocess") if isinstance(manifest.get("postprocess"), dict) else {}
    if pp.get("rc") not in (None, 0):
        warnings.append(f"후처리가 rc={pp['rc']} 로 끝났지만 {kind} 리포트는 있다 — 그림(렌더)만 빠졌을 수 있다"
                        "(rc 3 = 분석 성공 · 렌더 실패)")
    rj = pp.get("report_job") if isinstance(pp.get("report_job"), dict) else {}
    if rj.get("state") and not str(rj["state"]).startswith("COMPLETED"):
        warnings.append(f"리포트 잡 {rj.get('id')} 가 {rj['state']}({rj.get('exit_code')}) 로 끝났지만 {kind} 리포트는 있다"
                        " — 그림(렌더)만 빠졌을 수 있다")
    return {"ok": True, "entry": entry, "kind": kind, "warnings": warnings}


def _match(v, pattern: re.Pattern) -> str | None:
    return v if isinstance(v, str) and pattern.fullmatch(v) else None   # `$` 는 끝 줄바꿈 앞에서도 맞는다


def _sif(v, *, pre: bool) -> dict | None:
    """SIF 한 개의 출처 — 아는 칸만 꼴을 보고 옮긴다. 꼴이 틀린 값은 null(지어내지 않는다)."""
    if not isinstance(v, dict):
        return None
    out = {"path": one_line(v.get("path"), IMAGE_LONG_MAX),
           "present": v["present"] if isinstance(v.get("present"), bool) else None,
           "size": v["size"] if type(v.get("size")) is int and v["size"] >= 0 else None,
           "sha256": _match(v.get("sha256"), _SHA256),
           "version": one_line(v.get("version"), IMAGE_TEXT_MAX)}
    if pre:
        out["kooremapper_commit"] = _match(v.get("kooremapper_commit"), _COMMIT)
    return out


def _node_images(v) -> dict | None:
    """한 노드의 이미지 출처 `{node, pre?, post?, error?}` — 받은 칸만 둔다(곁 파일은 post 만 실을 수 있다)."""
    if not isinstance(v, dict):
        return None
    out = {"node": one_line(v.get("node"), IMAGE_TEXT_MAX)}
    for role in ("pre", "post"):
        if role in v:
            out[role] = _sif(v[role], pre=role == "pre")
    if "error" in v:
        out["error"] = one_line(v.get("error"), IMAGE_LONG_MAX)
    return out


def _images(raw) -> dict | None:
    """매니페스트 `images` 를 상한 안의 원장 꼴로. 사전이 아니면 None — 칸째 뺀다(모르는 것을 없다고 하지 않는다)."""
    if not isinstance(raw, dict):
        return None
    side = raw.get("report_images")
    kinds = {}
    if isinstance(side, dict):
        picked = ((k, v) for k, v in side.items()
                  if isinstance(k, str) and _IMAGE_KIND.fullmatch(k) and isinstance(v, dict))
        kinds = {k: _node_images(v) for k, v in islice(picked, IMAGE_KINDS_MAX)}
    return {"manifest_node": _node_images(raw.get("manifest_node")),
            "report_node": one_line(raw.get("report_node"), IMAGE_TEXT_MAX),
            "report_images": kinds or None}


def _observed(images: dict, kind: str) -> dict:
    """리포트에 대해 관측된 이미지 — `post` 는 리포트를 만든 노드의 후처리 SIF 를 KooSlurm 의 순서로 고른다
    (① `report_images.<kind>` ② 없고 `report_node` 가 매니페스트 노드면 그 노드 ③ 아니면 「리포트 노드 출처 없음」).

    `manifest_node_pre` 는 매니페스트를 쓴 노드(드라이버 노드, C 면 후처리 잡 노드)에 그 시각 깔려 있던 전처리 SIF —
    **배포 상태**다. 전처리는 KooChainRun 의 자식 런 잡들이 여러 노드에서 매니페스트보다 먼저 돌렸으므로 그것이 실제로
    쓴 판의 증거가 아니다(런마다 쓴 판은 런별 provenance.json 이 정본 — KooSlurm 11-24). 그래서 `pre` 라 부르지 않는다."""
    node = images.get("manifest_node") or {}
    side = (images.get("report_images") or {}).get(kind)
    if side is not None:
        source, block = "report_images", side
    elif images.get("report_node") and images["report_node"] == node.get("node"):
        source, block = "manifest_node", node
    else:
        source, block = None, None
    out: dict = {}
    if block is None:
        out["post"] = {"from": None, "node": images.get("report_node"), "why": NO_REPORT_NODE}
    else:
        out["post"] = _observed_role(block, "post", source)
    if node:
        out["manifest_node_pre"] = _observed_role(node, "pre", None)
    return out


def _observed_role(block: dict, role: str, source: str | None) -> dict:
    out = {"from": source} if role == "post" else {}
    out["node"] = block.get("node")
    out.update({k: v for k, v in (block.get(role) or {}).items() if k != "path"})
    if block.get("error"):
        out["error"] = block["error"]
    return out


def _digest(manifest: dict, kind: str) -> dict:
    """매니페스트에서 원장에 남길 것만 — 판정을 다시 짚을 때 필요한 칸. 이미지 출처는 실려 왔을 때만(⑥)."""
    job = manifest.get("job") if isinstance(manifest.get("job"), dict) else {}
    pp = manifest.get("postprocess") if isinstance(manifest.get("postprocess"), dict) else {}
    out = {"written_at": manifest.get("written_at"), "stage": manifest.get("stage"),
           "driver_rc": manifest.get("driver_rc"), "ok": manifest.get("ok"),
           "slurm_job_id": job.get("slurm_job_id"), "job_name": job.get("job_name"),
           "web_user": job.get("web_user"), "result_dir": job.get("result_dir"),
           "postprocess_by": pp.get("by"), "postprocess_rc": pp.get("rc"),
           "postprocess_job_id": pp.get("postprocess_job_id")}
    images = _images(manifest.get("images"))
    if images is not None:
        out["images"] = images
        out["images_observed"] = _observed(images, kind)
    return out


async def start(db, job: Job, now: datetime | None = None) -> None:
    """워커가 잡을 집은 직후 — 걸어 두기만 한다. 첫 확인은 다음 스캔이 한다."""
    now = now or datetime.now(timezone.utc)
    if job.status != "running":       # 집는 사이에 취소됐다
        return
    args = dict(job.args or {})
    ref = dict(job.external_ref or {})
    missing = _missing_config()
    if missing:
        _close(job, status="failed", now=now,
               why="구성 안 됨 — " + " · ".join(missing) + " 이(가) 비었다. 후처리 예약은 KooSlurm 대시보드 주소와 "
                   "위임 창구가 있어야 귀환 매니페스트를 본다(값을 지어내지 않는다)")
        await db.commit()
        return
    key = str(args.get("job_key") or "")
    m = JOB_KEY.match(key)
    sim_type = str(args.get("sim_type") or "")
    if not m or sim_type not in REPORT_KIND:
        _close(job, status="failed", now=now, why=f"인자가 맞지 않다(job_key={key!r}, sim_type={sim_type!r})")
        await db.commit()
        return
    existing = await _report_by_key(db, key)
    if existing is not None:
        _succeed(job, existing, now, already=True)
        await db.commit()
        return
    deadline = (job.created_at or now) + timedelta(days=settings.postprocess_wait_days)
    ref.update({"job_key": key, "slurm_job_id": m.group(1), "sim_type": sim_type,
                "report_kind": REPORT_KIND[sim_type], "deadline": deadline.isoformat(), "polls": 0})
    job.external_kind = KIND
    job.external_ref = ref
    job.external_poll_at = now
    job.progress = 5
    job.resolved_cmd = {"external": KIND, "job_key": key, "manifest": MANIFEST_PATH}
    await db.commit()
    logger.info("postprocess job %s reserved → %s (%s)", job.id, key, sim_type)


async def poll_due(now: datetime | None = None) -> int:
    """기한이 된 예약을 하나씩 본다. 잡마다 따로 커밋한다 — 하나가 깨져도 나머지는 간다."""
    now = now or datetime.now(timezone.utc)
    async with SessionLocal() as db:
        ids = list((await db.execute(
            select(Job.id).where(Job.status == "running", Job.external_kind == KIND,
                                 Job.external_poll_at.is_not(None), Job.external_poll_at <= now)
            .order_by(Job.external_poll_at).limit(_POLL_BATCH)
        )).scalars())
        await _poll_jobs(db, ids, now)
        return len(ids)


async def _poll_jobs(db, ids: list[str], now: datetime) -> None:
    """잡마다 따로 커밋한다 — 잡 하나가 깨지거나 세션을 되감아도 다음 잡을 본다.

    ★스캔 때 읽은 잡 객체를 들고 돌지 않는다 — 앞 잡이 세션을 되감으면(반입의 유일 제약 · 꾸러미 싣기 깨짐 등) 그 객체가 모두
    만료되고, async 에서 만료된 칸을 읽으면 다음 잡에서 스캔이 통째로 멈췄다(검토 11-11 P8). 그래서 **id 로 그때그때 다시 읽고**,
    깨질 수 있는 일은 실패를 적는 일까지 모두 잡마다의 try 안에 둔다.
    """
    for jid in ids:
        try:
            job = await db.get(Job, jid)
            if job is None:
                continue
            await poll_one(db, job, now)
            await db.commit()
        except Exception as exc:  # noqa: BLE001 — 잡 하나의 실패가 스캔을 멈추면 나머지가 선다
            logger.exception("postprocess job %s poll crashed", jid)
            try:
                await db.rollback()
                j = await db.get(Job, jid)
                if j is not None and j.status == "running":
                    _close(j, status="failed", now=now,
                           why=f"worker exception: {short_error(exc)}")     # 짧은 꼴 — 전문은 위 로그(재검토 11-12)
                    await db.commit()
            except Exception:  # noqa: BLE001 — 실패를 적다 깨져도 다음 잡은 본다
                logger.exception("postprocess job %s: 실패를 잡에 적지 못했다", jid)


async def poll_one(db, job: Job, now: datetime) -> None:
    ref = dict(job.external_ref or {})
    existing = await _report_by_key(db, str(ref.get("job_key") or ""))
    if existing is not None:          # 같은 키를 다른 예약이 먼저 반입했다(7-2)
        _succeed(job, existing, now, already=True)
        return
    owner = await db.get(User, job.user_id)
    if owner is None or not owner.email:
        _close(job, status="failed", now=now, why="잡 소유자를 찾을 수 없다")
        return
    tok = await _owner_token(owner.email)
    if not tok.get("ok"):
        err = str(tok.get("error") or "")
        if err.startswith("sso_") and not err.startswith("sso_5"):
            # 4xx · 토큰 없는 응답 — 비밀 · 허용 클라이언트 · 사용자 매핑 문제다. 기다려도 안 바뀐다.
            _close(job, status="failed", now=now,
                   why=f"KooSlurm 위임 창구가 잡 소유자의 토큰을 내주지 않았다({err}): {tok.get('detail') or ''}"
                       .rstrip(": "))
            return
        ref["last_error"] = f"sso {err}: {tok.get('detail') or ''}"[:500]
        _wait(job, ref, now)
        return
    ref["cluster_user"] = tok.get("username")     # KooSlurm 이 이메일에서 푼 이름 — 403 이면 이 사람의 잡이 아니다
    client = KooSlurmClient(settings.stcx_backend_url, tok["token"], timeout=settings.kooslurm_timeout_sec)
    try:
        await _step(db, job, ref, client, now, fresh=tok["fresh"], email=owner.email)
    finally:
        await client.close()


def _wait(job: Job, ref: dict, now: datetime) -> None:
    """다시 볼 시각을 잡는다 — 기한이 지났으면 닫는다."""
    deadline = datetime.fromisoformat(ref["deadline"])
    if now >= deadline:
        last = f" — 마지막 오류: {ref['last_error']}" if ref.get("last_error") else ""
        job.external_ref = ref
        _close(job, status="failed", now=now,
               why=f"기한({settings.postprocess_wait_days}일) 안에 귀환 매니페스트가 오지 않았다{last}")
        return
    delay = _next_poll_delay(ref.get("poll_interval"))
    ref["poll_interval"] = delay
    job.external_ref = ref
    job.external_poll_at = now + timedelta(seconds=delay)


async def _step(db, job: Job, ref: dict, client: KooSlurmClient, now: datetime, *,
                fresh: bool, email: str) -> None:
    sid = str(ref["slurm_job_id"])
    ref["polls"] = int(ref.get("polls") or 0) + 1
    ref["last_poll_at"] = now.isoformat()
    got = await client.manifest(sid)
    if not got.get("ok"):
        err = got.get("error")
        if err == "http_401" and not fresh:
            # 들고 있던 토큰이 회수됐을 수 있다(같은 이름으로 다시 받은 곳이 있다) — 버리고 다음 확인에 새로 받는다.
            _TOKENS.pop(email, None)
            ref["last_error"] = "http_401: 들고 있던 위임 토큰이 거절됐다 — 다음 확인에 새로 받는다"
            _wait(job, ref, now)
            return
        if err in ("http_401", "http_403"):
            why = ("KooSlurm 이 위임받은 잡 소유자의 토큰을 거절했다(401)"
                   if err == "http_401" else
                   f"이 잡은 잡 소유자의 것이 아니다(403 — KooSlurm 소유 검사, {ref['job_key']}, "
                   f"KooSlurm 사용자 {ref.get('cluster_user') or '?'})")
            job.external_ref = ref
            _close(job, status="failed", now=now, why=f"{why}: {got.get('detail') or ''}".rstrip(": "))
            return
        # 시간 초과 · 연결 · 5xx · 깨진 매니페스트는 다시 본다 — 기한이 상한이다.
        ref["last_error"] = f"{err}: {got.get('detail') or ''}"[:500]
        _wait(job, ref, now)
        return
    if not got.get("found"):
        ended = await _ended_without_manifest(client, sid, ref, now)
        if ended:
            job.external_ref = ref
            _close(job, status="failed", now=now, why=ended)
            return
        _wait(job, ref, now)
        return

    manifest = got["manifest"]
    ref["manifest"] = _digest(manifest, REPORT_KIND[ref["sim_type"]])
    verdict = judge(manifest, sim_type=ref["sim_type"])
    if not verdict["ok"]:
        job.external_ref = ref
        _close(job, status="failed", now=now, why=verdict["why"])
        return
    await _fetch_and_ingest(db, job, ref, client, verdict, manifest, now)


async def _ended_without_manifest(client: KooSlurmClient, sid: str, ref: dict,
                                  now: datetime) -> str | None:
    """매니페스트가 404 일 때 — 영영 안 올 잡이면 까닭을, 아니면 None. **모르면 접지 않는다.**"""
    info = await client.job_info(sid)
    if not info.get("ok"):
        ref["last_error"] = f"info {info.get('error')}: {info.get('detail') or ''}"[:500]
        return None
    if info.get("found") and info.get("state") not in _TERMINAL:
        ref["cluster_state"] = info.get("state")
        ref["unknown_seen"] = 0
        ref.pop("ended_since", None)
        return None
    prev = await client.has_prev_manifest(sid)
    if not prev.get("ok"):
        ref["last_error"] = f"prev {prev.get('error')}: {prev.get('detail') or ''}"[:500]
        return None
    if prev.get("found"):             # C 가 도는 중 — 끝나면 매니페스트가 다시 생긴다
        ref["cluster_state"] = info.get("state") if info.get("found") else None
        ref["postprocess_running"] = True
        ref["unknown_seen"] = 0
        ref.pop("ended_since", None)
        return None
    ref.pop("postprocess_running", None)
    if not info.get("found"):
        ref.pop("ended_since", None)
        n = ref["unknown_seen"] = int(ref.get("unknown_seen") or 0) + 1
        if n < _UNKNOWN_LIMIT:
            return None
        return (f"클러스터가 이 잡을 모른다(`/info` 404 를 {n}번 연달아 받았다) — job_key({ref['job_key']}) 를"
                " 확인하라")
    state = info.get("state")
    ref["cluster_state"] = state
    ref["unknown_seen"] = 0
    since = ref.setdefault("ended_since", now.isoformat())
    if now - datetime.fromisoformat(since) < _ENDED_GRACE:
        return None
    return (f"클러스터 잡이 {state}(exit {info.get('exit_code') or '?'}) 로 끝났는데 귀환 매니페스트가 없다 — "
            "드라이버가 매니페스트를 쓰기 전에 죽었거나(SIGKILL · 시간 초과) 매니페스트를 쓰기 전 판의 드라이버다. "
            "KooSlurm 후처리 잡(C, POST /api/jobs/<id>/postprocess)으로 다시 걸면 매니페스트가 생긴다 — 그 뒤 다시 예약하라")


async def _fetch_and_ingest(db, job: Job, ref: dict, client: KooSlurmClient, verdict: dict,
                            manifest: dict, now: datetime) -> None:
    entry = verdict["entry"]
    size = int(entry["size"])
    cap = settings.max_upload_mb * 1024 * 1024
    if size > cap:
        job.external_ref = ref
        _close(job, status="failed", now=now,
               why=f"리포트가 반입 상한({settings.max_upload_mb} MB)보다 크다({size} 바이트) — 손으로 올릴 때와 같은 상한이다")
        return
    session = await db.get(Session, job.session_id)
    if session is None:
        job.external_ref = ref
        _close(job, status="failed", now=now, why="세션을 찾을 수 없다")
        return

    # 세션 폴더 밖에 받는다 — 안에 두면 같은 세션의 로컬 잡이 이 파일을 자기 산출물로 잘못 등록할 수 있다.
    incoming = settings.storage_dir / ".incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    part = incoming / f"{job.id}.part"
    try:
        got = await client.download(str(ref["slurm_job_id"]), str(entry["path"]), part, max_bytes=cap)
        if not got.get("ok"):
            # 매니페스트는 있으니 다음 확인에서 다시 받는다 — 기한이 상한이다.
            ref["last_error"] = f"download {got.get('error')}: {got.get('detail') or ''}"[:500]
            _wait(job, ref, now)
            return
        if got["bytes"] != size or got["sha256"] != entry["sha256"]:
            job.external_ref = ref
            _close(job, status="failed", now=now,
                   why=(f"내려받은 리포트가 매니페스트와 다르다(크기 {got['bytes']}/{size} · sha256 "
                        f"{got['sha256'][:12]}/{str(entry['sha256'])[:12]}) — 그사이 C 가 리포트를 다시 썼을 수 있다."
                        " 다시 예약하라"))
            return
        raw = await asyncio.to_thread(part.read_bytes)
    finally:
        part.unlink(missing_ok=True)

    args = dict(job.args or {})
    reservation = {
        "job_key": ref["job_key"], "job_id": job.id, "job_name": args.get("job_name"),
        "sim_type": ref["sim_type"],
        "reserved_at": (job.created_at or now).isoformat(),
        "conditions": {k: args[k] for k in CONDITION_KEYS if args.get(k) not in (None, "")},
        "manifest": {**ref["manifest"], "report_path": entry["path"], "sha256": entry["sha256"]},
    }
    job.external_ref = ref
    try:
        report = await report_svc.ingest_report(
            db, session, filename=PurePosixPath(str(entry["path"])).name, raw=raw,
            kind_hint=verdict["kind"], label=args.get("label") or args.get("job_name") or None,
            project=args.get("project"), dev_rev=args.get("dev_rev"),
            variation=args.get("variation"), doe=args.get("doe"),
            # 소속은 예약 때 검증해 얼린 값이다 — 반입 때는 요청(헤더)이 없다.
            shared_affiliation=str(ref.get("affiliation") or ""),
            reservation=reservation,
            keep_transaction=True,   # 잡 원장(external_ref)과 리포트가 한 커밋이다 — 줄 앞에서 커밋하지 않는다
        )
    except ValueError as exc:
        _close(job, status="failed", now=now, why=f"리포트 반입 실패: {exc}")
        return
    except IntegrityError:
        # 같은 키를 다른 예약이 그사이 반입했다 — 유일 제약(7-2)이 막은 것이다.
        await db.rollback()
        j = await db.get(Job, job.id)
        existing = await _report_by_key(db, ref["job_key"])
        if j is None:
            return
        if existing is None:
            _close(j, status="failed", now=now, why="리포트 반입이 유일 제약에 걸렸는데 기존 리포트를 못 찾았다")
            return
        logger.warning("postprocess job %s: %s 는 이미 반입됐다 — 이번에 쓴 HTML 은 세션 폴더에 남았을 수 있다",
                       job.id, ref["job_key"])
        _succeed(j, existing, now, already=True)
        return
    finally:
        del raw
    _succeed(job, report, now)
    if verdict["warnings"]:
        job.warnings = [*(job.warnings or []), *verdict["warnings"]]
    # 반입 뒤 과제 잇기(SRC-09 — `ingest_report` 가 굳힌 뒤에 돌았다). 원장에 남기고, 깨졌으면 경고로만 — 잡은 성공 그대로다.
    links = getattr(report, "auto_task_links", None)
    if links is not None:
        job.external_ref = {**(job.external_ref or {}), "task_links": links}
        if links.get("error"):
            job.warnings = [*(job.warnings or []), f"과제 잇기를 못 했다 — {links['error']} (리포트는 반입됐다)"]
    logger.info("postprocess job %s ingested %s → report %s", job.id, ref["job_key"], report.id)

    # 리포트 곁의 해석 온톨로지 꾸러미 — 반입 · 잡 성공을 **먼저 굳힌 뒤** 싣는다. 싣기가 깨지면 attach_ontology 가 세션을
    # 되감는데, 그때 굳히지 않은 반입까지 함께 되감기면 안 된다(리포트가 정본이고 꾸러미는 덧붙이는 산출물이다).
    # ★이 단계의 여느 예외는 원장(`external_ref.ontology`)에 남기고 경고로 올린다 — 잡은 이미 성공으로 굳었으니 여기서 예외가 새면
    # 스캔이 되감아 원장도 경고도 없이 빠졌다(검토 2차 11-11 항목 6). 다리만 깨진 것(`bridges.error`)도 경고로 — 꾸러미는 실렸다.
    # 「늘 남는다」 는 아니다(검토 3차 11-14 결함 2 — main 에도 있는 틈). 이 단계에서 스캔이 취소되거나(재기동 — `CancelledError` 는
    # 잡지 않는다) 원장을 적어 굳히기 전에 연결이 끊기면(아래 `db.get` · `_poll_jobs` 의 커밋) 잡은 성공인데 `ontology` 칸도 경고도
    # 없다. 같은 잡 키의 리포트가 이미 있어 닫는 길(`already_ingested`)은 이 단계를 타지 않는다 — 반입과 잡 성공 사이에 끊겨 다음
    # 스캔이 닫은 잡도 그렇다.
    jid, rid = job.id, report.id
    await db.commit()
    try:
        onto = await _attach_package(db, client, str(ref["slurm_job_id"]), rid, entry, cap)
    except Exception as exc:  # noqa: BLE001 — 반입한 리포트 · 잡 성공은 그대로다
        logger.exception("postprocess report %s: ontology package step crashed", rid)
        await db.rollback()
        onto = {"state": "failed", "why": f"꾸러미 단계가 깨졌다 — {short_error(exc)}"}
    j = await db.get(Job, jid)
    j.external_ref = {**(j.external_ref or {}), "ontology": onto}
    if onto["state"] == "failed":
        j.warnings = [*(j.warnings or []), f"해석 온톨로지 꾸러미를 싣지 못했다 — {onto['why']} (리포트는 반입됐다)"]
    elif onto["state"] == "unknown":
        j.warnings = [*(j.warnings or []), f"해석 온톨로지 꾸러미가 실렸는지 모른다 — {onto['why']} (리포트는 반입됐다 — GET "
                                           "/reports/{id}/cae · report_cae 로 실렸는지 보고, 안 실렸으면 꾸러미만 다시 붙인다)"]
    elif isinstance(onto.get("bridges"), dict) and onto["bridges"].get("error"):
        j.warnings = [*(j.warnings or []), f"코어 다리를 못 지었다 — {onto['bridges']['error']} (꾸러미는 실렸다 — 같은 꾸러미를 "
                                           "다시 붙이면 다시 짓는다)"]


async def _attach_package(db, client: KooSlurmClient, sid: str, rid: str, entry: dict, cap: int) -> dict:
    """매니페스트 리포트 항목의 `ontology`(KooSlurm `b6a3d75c` — 짝 HTML 곁 `<kind>_report.ontology.json` 의 경로 · 크기 · sha256)를
    받아 그 리포트에 싣는다(`attach_ontology` — 어휘 판 · 짝 HTML 지문 · 종류 · 런 키를 검사한다).

    → 원장(`external_ref.ontology`)에 남길 `{"state": …}` — 다섯 가지 — `loaded` · `absent`(이번 잡에 꾸러미가 없다) · `no_field`(칸을
    모르는 옛 작성기) · `failed`(+ `why` — 안 실렸다) · `unknown`(+ `why` — 싣는 커밋이 깨졌고 다시 읽지도 못해 **실렸는지 모른다**,
    사용자 결정 D10 ③. 예전엔 failed 였다). **무엇이 깨져도 잡을 실패로 만들지 않는다** — 부르는 쪽이 `failed` · `unknown` 을 경고로
    올린다.
    """
    pkg = entry.get("ontology")
    if not isinstance(pkg, dict):
        return {"state": "no_field"}
    if not pkg.get("present"):
        return {"state": "absent"}
    path = str(pkg.get("path") or "")
    if not path or path.startswith("/") or ".." in PurePosixPath(path).parts:
        return {"state": "failed", "why": f"꾸러미가 결과 폴더 밖에 있다(path={path!r}) — 파일 REST 로 받을 수 없다"}
    size, sha = pkg.get("size"), str(pkg.get("sha256") or "")
    if not isinstance(size, int) or not sha:
        return {"state": "failed", "why": "매니페스트의 꾸러미 칸에 크기 · sha256 이 없다"}
    if size > cap:
        return {"state": "failed", "why": f"꾸러미가 반입 상한({settings.max_upload_mb} MB)보다 크다({size} 바이트)"}
    incoming = settings.storage_dir / ".incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    part = incoming / f"{rid}.ontology.part"
    try:
        got = await client.download(sid, path, part, max_bytes=cap)
        if not got.get("ok"):
            return {"state": "failed", "why": f"꾸러미를 받지 못했다 — {got.get('error')}: {got.get('detail') or ''}".rstrip(": ")}
        if got["bytes"] != size or got["sha256"] != sha:
            return {"state": "failed", "why": f"내려받은 꾸러미가 매니페스트와 다르다(크기 {got['bytes']}/{size} · sha256 "
                                              f"{got['sha256'][:12]}/{sha[:12]})"}
        raw = await asyncio.to_thread(part.read_bytes)
    finally:
        part.unlink(missing_ok=True)
    report = await db.get(ImpactReport, rid)
    if report is None:
        return {"state": "failed", "why": "반입한 리포트를 찾지 못했다"}
    try:
        summary = await report_svc.attach_ontology(db, report, raw, filename=PurePosixPath(path).name)
    except OntoPackageError as exc:
        return {"state": "failed", "why": f"꾸러미를 받지 않았다 — {exc}"}
    except Exception as exc:  # noqa: BLE001 — 꾸러미 하나가 반입한 리포트 · 잡 성공을 무르게 하면 안 된다(리포트가 지워짐 · 쓰기 깨짐)
        logger.exception("postprocess report %s: ontology package attach crashed", rid)
        await db.rollback()
        # 굳히다 깨졌고 다시 읽지도 못했다 — 실렸을 수 있다(`OntoAttachError.unknown`). failed 로 적으면 「안 실렸다」 로 읽힌다(D10 ③)
        unknown = isinstance(exc, report_svc.OntoAttachError) and exc.unknown
        return {"state": "unknown" if unknown else "failed", "why": f"꾸러미를 싣다 깨졌다 — {short_error(exc)}"}
    return {"state": "loaded", "sha256": summary["sha256"], "rows": summary["counts"]["loaded"],
            "warnings": summary.get("warnings") or [], "bridges": summary.get("bridges")}
