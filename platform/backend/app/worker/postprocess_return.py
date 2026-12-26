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
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from itertools import islice
from pathlib import PurePosixPath

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import SessionLocal
from app.models import ImpactCase, ImpactReport, Job, Session, User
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

# 런마다 실제로 쓴 SIF(D20 「읽어서 싣는다」). 위 이미지 출처는 노드에 깔린 판(관측)이고, 런이 쓴 판은 런 폴더의 `provenance.json`
# (pyKooCAE RunProvenance `kcr.provenance/1` — `sif{kmm, lsdyna, post}`)이 정본이다(KooSlurm 11-24). 런 폴더는 리포트 케이스 키로
# 안다 — sphere 는 `results[].folder`(KooChainRun `Run_<id>`)가 키이고, 그 폴더는 리포트 곁(`<output_dir>/Run_*` — pyKooCAE
# `build_manifest` 가 훑는 자리)이다. 한 파일로 모은 `return_manifest.jsonl` 은 7-1 흐름이 만들지 않는다(`KooChainRun manifest` 를
# 손으로 부를 때만) — 그래서 런 파일을 상한 안에서 받는다. SIF 의 절대 경로(`path`)는 싣지 않는다(사용자 홈 경로가 샌다).
PROV_SCHEMA = "kcr.provenance/1"
PROV_ROLES = ("kmm", "lsdyna", "post")
PROV_FILES_MAX = 400          # 받는 provenance.json 수 — 런이 더 많으면 고르게 고른다
PROV_FILE_MAX = 64 * 1024     # 한 파일 상한(바이트)
PROV_BUDGET_S = 60.0          # 이 단계 전체 시간 — 스캔은 잡을 차례로 보므로 다음 잡이 이만큼 늦을 수 있다
PROV_PARALLEL = 4             # 한 번에 받는 수
PROV_ROWS_MAX = 10            # 역할마다 서로 다른 SIF 줄 수
_RUN_FOLDER = re.compile(r"Run_[A-Za-z0-9._-]{1,120}")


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


def _close(job: Job, *, status: str, why: str | None = None, **extra) -> None:
    """잡을 끝낸다. 끝난 시각은 이 잡을 적는 트랜잭션 안의 DB 시각이다 — 스캔이 처음에 잰 시각을 쓰면 잡마다 따로 커밋하는 뒤 잡의
    시각이 그 트랜잭션보다 앞서 바뀐 것 목록의 울타리 밖에 놓인다(changes/services.py 머리글)."""
    if extra:
        job.external_ref = {**(job.external_ref or {}), **extra}
    job.status = status
    job.finished_at = func.clock_timestamp()
    job.external_poll_at = None
    if why:
        job.error_summary = why[:2000]


async def cancel(db, job_id: str) -> bool:
    """사용자 취소 — 이 종류는 클러스터에 손대지 않으므로 기다림만 멈춘다. 그사이 반입이 끝난 잡은 건드리지 않고 False 다."""
    got = await db.execute(update(Job).where(Job.id == job_id, Job.status.in_(("queued", "running")))
                           .values(status="canceled", finished_at=func.clock_timestamp(), external_poll_at=None)
                           .execution_options(synchronize_session=False))
    await db.commit()
    return got.rowcount == 1


def _succeed(job: Job, report: ImpactReport, *, already: bool = False) -> None:
    _close(job, status="succeeded", report_ids=[report.id], already_ingested=already)
    job.progress = 100
    job.resolved_cmd = {**(job.resolved_cmd or {}), "report_ids": [report.id]}
    if already:
        job.warnings = [*(job.warnings or []),
                        f"같은 잡 키({report.external_job_key})의 리포트가 이미 있어 새로 반입하지 않았습니다 — 리포트 {report.id}"]
        # 꾸러미 단계를 타지 않는다 — 그 리포트에 실린 꾸러미의 상태를 적는다(사용자 결정 12-03 2f · 예전엔 칸이 없었다). 걸기 전에 닫는
        # 길(`start`)은 외부 종류가 아직 비어 get_job 의 `external` 이 null 이었다 — 같은 종류를 적어 그 칸이 보이게 한다
        job.external_kind = KIND
        _set_package_state(job, _existing_package_state(report))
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
        return no(f"모르는 매니페스트 꼴입니다(schema={manifest.get('schema')!r}, version={manifest.get('version')!r})"
                  f" — {MANIFEST_SCHEMA} v{MANIFEST_VERSION} 만 읽습니다")
    job = manifest.get("job") if isinstance(manifest.get("job"), dict) else {}
    if job.get("sim_type") and job["sim_type"] != sim_type:
        return no(f"예약한 종류({sim_type})와 클러스터 잡의 종류({job['sim_type']})가 다릅니다 — job_key 를 확인하십시오")
    kind = REPORT_KIND[sim_type]
    entries = [r for r in manifest.get("reports") or [] if isinstance(r, dict)]
    entry = next((r for r in entries if r.get("kind") == kind), None)
    if manifest.get("stage") == "early_exit":
        why = f"드라이버가 일찍 끝났습니다(stage=early_exit, driver_rc={manifest.get('driver_rc')})"
        if entry and entry.get("reason"):
            why += f" — {entry['reason']}"
        return no(why)
    if entry is None:
        by = (manifest.get("postprocess") or {}).get("by")
        return no(f"매니페스트에 {kind} 리포트 항목이 없습니다(postprocess.by={by!r})")
    if not entry.get("present"):
        why = f"{kind} 리포트가 없습니다 — {entry.get('reason') or '까닭이 적혀 있지 않습니다'}"
        tail = _tail_text(entry.get("log_tail"))
        return no(why + (f"\n{tail}" if tail else ""))
    path = str(entry.get("path") or "")
    parts = PurePosixPath(path).parts
    if not path or path.startswith("/") or ".." in parts:
        return no(f"리포트가 결과 폴더 밖에 있습니다(path={path!r}) — 파일 REST 로 받을 수 없습니다")
    if not isinstance(entry.get("size"), int) or not entry.get("sha256"):
        return no("매니페스트의 리포트 항목에 크기 · sha256 이 없습니다")
    warnings = [f"{r.get('kind')} 리포트는 없습니다 — {r.get('reason') or '까닭 없음'}"
                for r in entries if r is not entry and not r.get("present")]
    # 리포트는 있는데 후처리가 0 이 아니게 끝났다 — unified_analyzer 의 rc 3 은 「분석 성공 · 렌더 실패」 다
    # (KooD3plotReader K-4). 실패로 접지 않고 반입하되, 그림이 빠졌을 수 있다고 남긴다.
    pp = manifest.get("postprocess") if isinstance(manifest.get("postprocess"), dict) else {}
    if pp.get("rc") not in (None, 0):
        warnings.append(f"후처리가 rc={pp['rc']} 로 끝났지만 {kind} 리포트는 있습니다 — 그림(렌더)만 빠졌을 수 있습니다"
                        "(rc 3 = 분석 성공 · 렌더 실패)")
    rj = pp.get("report_job") if isinstance(pp.get("report_job"), dict) else {}
    if rj.get("state") and not str(rj["state"]).startswith("COMPLETED"):
        warnings.append(f"리포트 잡 {rj.get('id')} 가 {rj['state']}({rj.get('exit_code')}) 로 끝났지만 {kind} 리포트는 있습니다"
                        " — 그림(렌더)만 빠졌을 수 있습니다")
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


def _run_folders(case_keys) -> list[str]:
    """리포트 케이스 키 중 런 폴더 이름인 것(정렬 · 겹침 없이). impact 의 키는 위치 id(`F1_Run_…`)라 걸리지 않는다 — 부분충격(DWI)
    런은 provenance.json 을 쓰지도 않는다(pyKooCAE DropWeightImpactWorkflow)."""
    return sorted({k for k in case_keys if isinstance(k, str) and _RUN_FOLDER.fullmatch(k)})


def _spread(items: list, n: int) -> list:
    """n 개를 고르게 — 앞 n 개만 받으면 캠페인 도중에 바뀐 판을 놓친다."""
    if len(items) <= n:
        return items
    return [items[i * len(items) // n] for i in range(n)]


def _run_sifs(raw: bytes) -> dict:
    """provenance.json 하나 → `{"ok": True, "sif": {역할: (version, sha256)}}` · `{"ok": False, "why": …}`.

    아는 칸만 꼴을 보고 옮긴다 — 있었던(`exists` 가 true) SIF 의 sha256(hex 64)과 판 글자(한 줄 · 80자). 둘 다 없으면 그 역할은
    모른다(세지 않는다). `path` 는 읽지 않는다."""
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):     # 깨진 UTF-8 도 ValueError 다 · 깊이 쌓은 괄호는 RecursionError
        return {"ok": False, "why": "JSON 이 아닙니다"}
    schema = data.get("schema") if isinstance(data, dict) else None
    if schema != PROV_SCHEMA:
        return {"ok": False, "why": f"모르는 꼴입니다(schema={one_line(schema, IMAGE_TEXT_MAX)!r}) — {PROV_SCHEMA} 만 읽습니다"}
    sif = data.get("sif") if isinstance(data.get("sif"), dict) else {}
    out = {}
    for role in PROV_ROLES:
        v = sif.get(role)
        if not isinstance(v, dict) or v.get("exists") is not True:
            continue
        sha, ver = _match(v.get("sha256"), _SHA256), one_line(v.get("version"), IMAGE_TEXT_MAX)
        if sha or ver:
            out[role] = (ver, sha)
    return {"ok": True, "sif": out}


def _sif_rows(runs: list[dict]) -> dict:
    """런마다의 `{역할: (version, sha256)}` → `{역할: [{version, sha256, n_runs}]}` — 많이 쓴 것부터, 역할마다 PROV_ROWS_MAX 줄."""
    out = {}
    for role in PROV_ROLES:
        n: dict = {}
        for r in runs:
            if role in r:
                n[r[role]] = n.get(r[role], 0) + 1
        rows = sorted(n.items(), key=lambda kv: (-kv[1], kv[0][0] or "", kv[0][1] or ""))
        out[role] = [{"version": v, "sha256": s, "n_runs": c} for (v, s), c in rows[:PROV_ROWS_MAX]]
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
        _close(job, status="failed",
               why="구성 안 됨 — " + " · ".join(missing) + " 이(가) 비었습니다. 후처리 예약은 KooSlurm 대시보드 주소와 "
                   "위임 창구가 있어야 귀환 매니페스트를 봅니다(값을 지어내지 않습니다)")
        await db.commit()
        return
    key = str(args.get("job_key") or "")
    m = JOB_KEY.match(key)
    sim_type = str(args.get("sim_type") or "")
    if not m or sim_type not in REPORT_KIND:
        _close(job, status="failed", why=f"인자가 맞지 않습니다(job_key={key!r}, sim_type={sim_type!r})")
        await db.commit()
        return
    existing = await _report_by_key(db, key)
    if existing is not None:
        _succeed(job, existing, already=True)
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
            if job is None or job.status != "running":     # 앞 잡을 보는 사이 취소됐다
                continue
            await poll_one(db, job, now)
            await db.commit()
        except Exception as exc:  # noqa: BLE001 — 잡 하나의 실패가 스캔을 멈추면 나머지가 선다
            logger.exception("postprocess job %s poll crashed", jid)
            try:
                await db.rollback()
                j = await db.get(Job, jid)
                if j is not None and j.status == "running":
                    _close(j, status="failed",
                           why=f"worker exception: {short_error(exc)}")     # 짧은 꼴 — 전문은 위 로그(재검토 11-12)
                    await db.commit()
            except Exception:  # noqa: BLE001 — 실패를 적다 깨져도 다음 잡은 본다
                logger.exception("postprocess job %s: 실패를 잡에 적지 못했다", jid)


async def poll_one(db, job: Job, now: datetime) -> None:
    ref = dict(job.external_ref or {})
    existing = await _report_by_key(db, str(ref.get("job_key") or ""))
    if existing is not None:          # 같은 키를 다른 예약이 먼저 반입했다(7-2)
        _succeed(job, existing, already=True)
        return
    owner = await db.get(User, job.user_id)
    if owner is None or not owner.email:
        _close(job, status="failed", why="잡 소유자를 찾을 수 없습니다")
        return
    # 읽기는 여기까지 — KooSlurm(위임 창구 · 매니페스트 · 잡 정보 · 리포트 내려받기)을 부르는 동안 트랜잭션을 열어 두지 않는다. 열어 두면
    # 바뀐 것 목록의 울타리가 그 시작에 멈춘다(changes/services.py 머리글 · 검토 2차). 아직 고친 칸이 없어 읽기만 굳는다. 잡 객체는
    # 만료되지 않고(expire_on_commit=False) 고친 칸은 다음 커밋(`_poll_jobs`)이 새 트랜잭션에서 적는다 — 잡 행을 잠그지 않는 것은 예전과 같다.
    await db.commit()
    tok = await _owner_token(owner.email)
    if not tok.get("ok"):
        err = str(tok.get("error") or "")
        if err.startswith("sso_") and not err.startswith("sso_5"):
            # 4xx · 토큰 없는 응답 — 비밀 · 허용 클라이언트 · 사용자 매핑 문제다. 기다려도 안 바뀐다.
            _close(job, status="failed",
                   why=f"KooSlurm 위임 창구가 잡 소유자의 토큰을 내주지 않았습니다({err}): {tok.get('detail') or ''}"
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
        _close(job, status="failed",
               why=f"기한({settings.postprocess_wait_days}일) 안에 귀환 매니페스트가 오지 않았습니다{last}")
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
            ref["last_error"] = "http_401: 들고 있던 위임 토큰이 거절됐습니다 — 다음 확인에 새로 받습니다"
            _wait(job, ref, now)
            return
        if err in ("http_401", "http_403"):
            why = ("KooSlurm 이 위임받은 잡 소유자의 토큰을 거절했습니다(401)"
                   if err == "http_401" else
                   f"이 잡은 잡 소유자의 것이 아닙니다(403 — KooSlurm 소유 검사, {ref['job_key']}, "
                   f"KooSlurm 사용자 {ref.get('cluster_user') or '?'})")
            job.external_ref = ref
            _close(job, status="failed", why=f"{why}: {got.get('detail') or ''}".rstrip(": "))
            return
        # 시간 초과 · 연결 · 5xx · 깨진 매니페스트는 다시 본다 — 기한이 상한이다.
        ref["last_error"] = f"{err}: {got.get('detail') or ''}"[:500]
        _wait(job, ref, now)
        return
    if not got.get("found"):
        ended = await _ended_without_manifest(client, sid, ref, now)
        if ended:
            job.external_ref = ref
            _close(job, status="failed", why=ended)
            return
        _wait(job, ref, now)
        return

    manifest = got["manifest"]
    ref["manifest"] = _digest(manifest, REPORT_KIND[ref["sim_type"]])
    verdict = judge(manifest, sim_type=ref["sim_type"])
    if not verdict["ok"]:
        job.external_ref = ref
        _close(job, status="failed", why=verdict["why"])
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
        return (f"클러스터가 이 잡을 모릅니다(`/info` 404 를 {n}번 연달아 받았습니다) — job_key({ref['job_key']}) 를"
                " 확인하십시오")
    state = info.get("state")
    ref["cluster_state"] = state
    ref["unknown_seen"] = 0
    since = ref.setdefault("ended_since", now.isoformat())
    if now - datetime.fromisoformat(since) < _ENDED_GRACE:
        return None
    return (f"클러스터 잡이 {state}(exit {info.get('exit_code') or '?'}) 로 끝났는데 귀환 매니페스트가 없습니다 — "
            "드라이버가 매니페스트를 쓰기 전에 죽었거나(SIGKILL · 시간 초과) 매니페스트를 쓰기 전 판의 드라이버입니다. "
            "KooSlurm 후처리 잡(C, POST /api/jobs/<id>/postprocess)으로 다시 걸면 매니페스트가 생깁니다 — 그 뒤 다시 예약하십시오")


async def _fetch_and_ingest(db, job: Job, ref: dict, client: KooSlurmClient, verdict: dict,
                            manifest: dict, now: datetime) -> None:
    entry = verdict["entry"]
    size = int(entry["size"])
    cap = settings.max_upload_mb * 1024 * 1024
    if size > cap:
        job.external_ref = ref
        _close(job, status="failed",
               why=f"리포트가 반입 상한({settings.max_upload_mb} MB)보다 큽니다({size} 바이트) — 손으로 올릴 때와 같은 상한입니다")
        return
    session = await db.get(Session, job.session_id)
    if session is None:
        job.external_ref = ref
        _close(job, status="failed", why="세션을 찾을 수 없습니다")
        return
    # 세션을 읽은 트랜잭션을 끝낸다 — 리포트를 내려받는 동안(반입 상한까지) 열어 두지 않는다(울타리 · 검토 2차). 반입과 잡 원장은 받은 뒤
    # 한 트랜잭션이다(아래 keep_transaction).
    await db.commit()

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
            _close(job, status="failed",
                   why=(f"내려받은 리포트가 매니페스트와 다릅니다(크기 {got['bytes']}/{size} · sha256 "
                        f"{got['sha256'][:12]}/{str(entry['sha256'])[:12]}) — 그사이 C 가 리포트를 다시 썼을 수 있습니다."
                        " 다시 예약하십시오"))
            return
        raw = await asyncio.to_thread(part.read_bytes)
    finally:
        part.unlink(missing_ok=True)
    # 내려받는 사이(수백 MB 면 몇 분) 사용자가 취소했으면 반입하지 않는다 — 든 객체는 낡았으니 행을 본다
    if await db.scalar(select(Job.status).where(Job.id == job.id)) == "canceled":
        return

    args = dict(job.args or {})
    reservation = {
        "job_key": ref["job_key"], "job_id": job.id, "job_name": args.get("job_name"),
        "sim_type": ref["sim_type"],
        "reserved_at": (job.created_at or now).isoformat(),
        "conditions": {k: args[k] for k in CONDITION_KEYS if args.get(k) not in (None, "")},
        "manifest": {**ref["manifest"], "report_path": entry["path"], "sha256": entry["sha256"]},
    }
    job.external_ref = ref

    def settle(report: ImpactReport) -> None:
        # 리포트를 굳히는 커밋에 잡 성공과 꾸러미 칸의 첫 상태를 함께 싣는다 — 반입 커밋 뒤 · 잡 성공 커밋 앞에서 끊기면(재기동) 잡이
        # running 으로 남아 다음 스캔이 꾸러미 없이 `already_ingested` 로 닫았다(검토 3차 11-14 결함 2b)
        _succeed(job, report)
        if verdict["warnings"]:
            job.warnings = [*(job.warnings or []), *verdict["warnings"]]
        _set_package_state(job, _package_state_before(entry))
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
            before_commit=settle,    # 잡 성공 · 꾸러미 칸의 첫 상태도 그 커밋에
        )
    except ValueError as exc:
        _close(job, status="failed", why=f"리포트 반입 실패: {exc}")
        return
    except IntegrityError:
        # 같은 키를 다른 예약이 그사이 반입했다 — 유일 제약(7-2)이 막은 것이다.
        await db.rollback()
        j = await db.get(Job, job.id)
        existing = await _report_by_key(db, ref["job_key"])
        if j is None:
            return
        if existing is None:
            _close(j, status="failed", why="리포트 반입이 유일 제약에 걸렸는데 기존 리포트를 못 찾았습니다")
            return
        logger.warning("postprocess job %s: %s 는 이미 반입됐다 — 이번에 쓴 HTML 은 세션 폴더에 남았을 수 있다",
                       job.id, ref["job_key"])
        _succeed(j, existing, already=True)
        return
    finally:
        del raw
    # 반입 뒤 과제 잇기(SRC-09 — `ingest_report` 가 굳힌 뒤에 돌았다). 원장에 남기고, 깨졌으면 경고로만 — 잡은 성공 그대로다.
    links = getattr(report, "auto_task_links", None)
    if links is not None:
        job.external_ref = {**(job.external_ref or {}), "task_links": links}
        if links.get("error"):
            job.warnings = [*(job.warnings or []), f"과제 잇기를 못 했습니다 — {links['error']} (리포트는 반입됐습니다)"]
    logger.info("postprocess job %s ingested %s → report %s", job.id, ref["job_key"], report.id)

    # 리포트 곁의 해석 온톨로지 꾸러미 — 반입 · 잡 성공을 **먼저 굳힌 뒤** 싣는다. 싣기가 깨지면 attach_ontology 가 세션을
    # 되감는데, 그때 굳히지 않은 반입까지 함께 되감기면 안 된다(리포트가 정본이고 꾸러미는 덧붙이는 산출물이다).
    # ★이 단계의 여느 예외는 원장(`external_ref.ontology`)에 남기고 경고로 올린다 — 잡은 이미 성공으로 굳었으니 여기서 예외가 새면
    # 스캔이 되감아 원장도 경고도 없이 빠졌다(검토 2차 11-11 항목 6). 다리만 깨진 것(`bridges.error`)도 경고로 — 꾸러미는 실렸다.
    # ★이 단계에서 스캔이 취소되거나(재기동 — `CancelledError` 는 잡지 않는다) 원장을 적어 굳히기 전에 연결이 끊겨도 칸과 경고는 남는다 —
    # 반입 커밋이 꾸러미 칸의 첫 상태(꾸러미가 있으면 `unknown` 「꾸러미 단계가 끝나지 않았다」 와 그 경고)를 이미 굳혔고(`settle`), 이
    # 단계가 끝나면 그것을 바꾼다(검토 3차 11-14 결함 2a · 2c · 2d — 예전엔 잡은 성공인데 칸도 경고도 없었다). 같은 잡 키의 리포트가 이미
    # 있어 닫는 길(`already_ingested`)은 이 단계를 타지 않고 그 리포트에 실린 꾸러미의 상태를 적는다(`_existing_package_state`).
    jid, rid = job.id, report.id
    await db.commit()
    try:
        onto = await _attach_package(db, client, str(ref["slurm_job_id"]), rid, entry, cap)
    except Exception as exc:  # noqa: BLE001 — 반입한 리포트 · 잡 성공은 그대로다
        logger.exception("postprocess report %s: ontology package step crashed", rid)
        await db.rollback()
        onto = {"state": "failed", "why": f"꾸러미 단계가 깨졌습니다 — {short_error(exc)}"}
    j = await db.get(Job, jid)
    _set_package_state(j, onto)
    if isinstance(onto.get("bridges"), dict) and onto["bridges"].get("error"):
        j.warnings = [*(j.warnings or []), f"코어 다리를 못 지었습니다 — {onto['bridges']['error']} (꾸러미는 실렸습니다 — 같은 꾸러미를 "
                                           "다시 붙이면 다시 짓습니다)"]

    # 런마다 쓴 SIF(D20) — 위 원장 · 경고를 먼저 굳힌다. 이 단계는 KooSlurm 을 여러 번 부르고(PROV_BUDGET_S 초까지) 깨지면 되감는데,
    # 그 되감기가 꾸러미 원장을 지우면 안 된다. 꾸러미 단계와 같은 규율 — 예외도 원장 · 경고로 남기고 잡은 성공 그대로다.
    await db.commit()
    try:
        prov = await _attach_provenance(db, client, str(ref["slurm_job_id"]), rid, entry)
    except Exception as exc:  # noqa: BLE001 — 반입한 리포트 · 잡 성공은 그대로다
        logger.exception("postprocess report %s: provenance step crashed", rid)
        await db.rollback()
        prov = {"state": "failed", "why": f"런 출처 단계가 깨졌습니다 — {short_error(exc)}"}
    j = await db.get(Job, jid)
    j.external_ref = {**(j.external_ref or {}), "provenance": prov}
    if prov["state"] == "failed":
        j.warnings = [*(j.warnings or []), f"런 출처(provenance.json)를 싣지 못했습니다 — {prov['why']} (리포트는 반입됐습니다)"]


PACKAGE_PENDING = "꾸러미 단계가 끝나지 않았습니다 — 반입 · 잡 성공을 굳힌 뒤 싣는 중이거나 그사이 끊겼습니다(재기동 · 연결 끊김)"
PACKAGE_NOT_ON_EXISTING = ("같은 잡 키의 리포트가 이미 있어 반입하지 않았습니다 — 그 리포트에 실린 꾸러미가 없습니다(이 잡은 귀환 매니페스트를 "
                           "받지 않아 꾸러미가 있었는지 모릅니다 · 먼저 반입한 잡이 아직 싣는 중일 수 있습니다)")


def _existing_package_state(report: ImpactReport) -> dict:
    """같은 잡 키의 리포트가 이미 있어 반입하지 않고 닫는 잡(`already_ingested`)의 원장 칸 — 그 리포트에 실린 꾸러미의 상태(사용자 결정
    12-03 2f — 새 상태 없이). 실렸으면 `loaded` 와 그 sha256, 아니면 `unknown` — 이 잡은 매니페스트를 받지 않아 꾸러미가 있었는지
    모른다(`PACKAGE_NOT_ON_EXISTING`)."""
    onto = report.ontology if isinstance(report.ontology, dict) else {}
    if onto.get("sha256"):
        return {"state": "loaded", "sha256": onto["sha256"]}
    return {"state": "unknown", "why": PACKAGE_NOT_ON_EXISTING}


def _package_state_before(entry: dict) -> dict:
    """꾸러미 단계 앞의 원장 칸 — 매니페스트만 보고 아는 것(칸 없음 · 꾸러미 없음)은 그대로, 꾸러미가 있으면 `unknown`
    (`PACKAGE_PENDING`). 반입 커밋에 함께 굳혀 이 단계에서 끊겨도 칸이 남는다(검토 3차 11-14 결함 2)."""
    pkg = entry.get("ontology")
    if not isinstance(pkg, dict):
        return {"state": "no_field"}
    if not pkg.get("present"):
        return {"state": "absent"}
    return {"state": "unknown", "why": PACKAGE_PENDING}


def _package_warning(onto: dict) -> str | None:
    if onto["state"] == "failed":
        return f"해석 온톨로지 꾸러미를 싣지 못했습니다 — {onto['why']} (리포트는 반입됐습니다)"
    if onto["state"] == "unknown":
        return (f"해석 온톨로지 꾸러미가 실렸는지 모릅니다 — {onto['why']} (리포트는 반입됐습니다 — GET "
                "/reports/{id}/cae · report_cae 로 실렸는지 보고, 안 실렸으면 꾸러미만 다시 붙이십시오)")
    return None


def _set_package_state(job: Job, onto: dict) -> None:
    """원장의 꾸러미 칸을 바꾸고 그 경고를 맞춘다 — 앞 상태가 올린 경고는 걷는다(첫 상태 `unknown` 의 경고가 단계가 끝난 뒤 남지
    않게)."""
    old = (job.external_ref or {}).get("ontology")
    stale = _package_warning(old) if isinstance(old, dict) and old.get("state") else None
    warnings = [w for w in job.warnings or [] if w != stale]
    new = _package_warning(onto)
    job.external_ref = {**(job.external_ref or {}), "ontology": onto}
    job.warnings = [*warnings, new] if new else warnings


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
        return {"state": "failed",
                "why": f"꾸러미가 결과 폴더 밖에 있습니다(path={one_line(repr(path), IMAGE_LONG_MAX)}) — 파일 REST 로 받을 수 없습니다"}
    size, sha = pkg.get("size"), str(pkg.get("sha256") or "")
    if not isinstance(size, int) or not sha:
        return {"state": "failed", "why": "매니페스트의 꾸러미 칸에 크기 · sha256 이 없습니다"}
    cap = min(cap, settings.max_onto_package_mb * 1024 * 1024)   # 꾸러미 상한 — 반입 상한보다 작다(사용자 결정 12-03 D9)
    if size > cap:
        return {"state": "failed", "why": f"꾸러미가 상한({cap // (1024 * 1024)} MB)보다 큽니다({size} 바이트)"}
    incoming = settings.storage_dir / ".incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    part = incoming / f"{rid}.ontology.part"
    try:
        got = await client.download(sid, path, part, max_bytes=cap)
        if not got.get("ok"):
            return {"state": "failed", "why": f"꾸러미를 받지 못했습니다 — {got.get('error')}: {got.get('detail') or ''}".rstrip(": ")}
        if got["bytes"] != size or got["sha256"] != sha:
            return {"state": "failed", "why": f"내려받은 꾸러미가 매니페스트와 다릅니다(크기 {got['bytes']}/{size} · sha256 "
                                              f"{got['sha256'][:12]}/{sha[:12]})"}
        raw = await asyncio.to_thread(part.read_bytes)
    finally:
        part.unlink(missing_ok=True)
    report = await db.get(ImpactReport, rid)
    if report is None:
        return {"state": "failed", "why": "반입한 리포트를 찾지 못했습니다"}
    try:
        summary = await report_svc.attach_ontology(db, report, raw, filename=PurePosixPath(path).name)
    except OntoPackageError as exc:
        return {"state": "failed", "why": f"꾸러미를 받지 않았습니다 — {exc}"}
    except Exception as exc:  # noqa: BLE001 — 꾸러미 하나가 반입한 리포트 · 잡 성공을 무르게 하면 안 된다(리포트가 지워짐 · 쓰기 깨짐)
        logger.exception("postprocess report %s: ontology package attach crashed", rid)
        await db.rollback()
        # 굳히다 깨졌고 다시 읽지도 못했다 — 실렸을 수 있다(`OntoAttachError.unknown`). failed 로 적으면 「안 실렸다」 로 읽힌다(D10 ③)
        unknown = isinstance(exc, report_svc.OntoAttachError) and exc.unknown
        return {"state": "unknown" if unknown else "failed", "why": f"꾸러미를 싣다 깨졌습니다 — {short_error(exc)}"}
    return {"state": "loaded", "sha256": summary["sha256"], "rows": summary["counts"]["loaded"],
            "warnings": summary.get("warnings") or [], "bridges": summary.get("bridges")}


async def _read_provenance(client: KooSlurmClient, sid: str, out_dir: str, folders: list[str]) -> dict:
    """런 폴더들의 provenance.json — 상한(PROV_FILES_MAX 개 · 한 개 PROV_FILE_MAX 바이트 · 모두 PROV_BUDGET_S 초) 안에서 받는다.

    → `{"runs": {listed, asked, read, absent, refused, errors}, "sifs": [런마다 {역할: (version, sha256)}], "first": {refused_why?,
    error_why?}, "timed_out": bool}`. 받은 몫은 시간이 다 돼 끊겨도 남는다(런마다 받는 즉시 센다)."""
    picked = _spread(folders, PROV_FILES_MAX)
    runs = {"listed": len(folders), "asked": len(picked), "read": 0, "absent": 0, "refused": 0, "errors": 0}
    sifs: list[dict] = []
    first: dict = {}

    async def one(folder: str) -> None:
        got = await client.read_small(sid, str(PurePosixPath(out_dir, folder, "provenance.json")), max_bytes=PROV_FILE_MAX)
        if got.get("ok") and not got.get("found"):
            runs["absent"] += 1
        elif got.get("error") == "too_large":
            runs["refused"] += 1
            first.setdefault("refused_why", f"{folder} — {PROV_FILE_MAX // 1024} KB 를 넘습니다")
        elif not got.get("ok"):
            runs["errors"] += 1
            first.setdefault("error_why", f"{folder} — {got.get('error')}: {got.get('detail') or ''}".rstrip(": "))
        else:
            parsed = _run_sifs(got["body"])
            if parsed["ok"]:
                runs["read"] += 1
                sifs.append(parsed["sif"])
            else:
                runs["refused"] += 1
                first.setdefault("refused_why", f"{folder} — {parsed['why']}")

    async def every() -> None:
        for i in range(0, len(picked), PROV_PARALLEL):
            await asyncio.gather(*(one(f) for f in picked[i:i + PROV_PARALLEL]))

    timed_out = False
    try:
        await asyncio.wait_for(every(), timeout=PROV_BUDGET_S)
    except asyncio.TimeoutError:
        timed_out = True
    return {"runs": runs, "sifs": sifs, "first": first, "timed_out": timed_out}


async def _attach_provenance(db, client: KooSlurmClient, sid: str, rid: str, entry: dict) -> dict:
    """반입한 리포트의 런마다 쓴 SIF(D20) — 런 폴더의 provenance.json 을 읽어 역할(kmm · lsdyna · post)마다 서로 다른
    {version, sha256} 과 그것을 쓴 런 수를 리포트 예약 원장(`reservation.images_used` — `{sif: {역할: [{version, sha256, n_runs}]},
    runs: {listed, read}}`)에 싣는다.

    → 잡 원장(`external_ref.provenance`)에 남길 `{"state": …}` — `loaded`(한 개라도 읽었다) · `absent`(런 폴더를 모르거나 파일이
    없다 — 리포트 칸은 비운다) · `failed`(+ `why` — 받기 · 꼴이 모두 틀렸거나 시간 안에 하나도 못 받았다). 읽은 몫이 있으면
    `runs`(listed · asked · read · absent · refused · errors)와 첫 까닭(`refused_why` · `error_why`)도. **무엇이 깨져도 잡을 실패로
    만들지 않는다** — 부르는 쪽이 `failed` 만 경고로 올린다. ★케이스 키를 읽은 뒤 이 세션을 커밋한다(KooSlurm 을 읽는 동안 트랜잭션을
    열어 두지 않으려고) — 부르는 쪽은 굳힐 것을 먼저 굳혀 둔다.
    """
    keys = (await db.execute(select(ImpactCase.case_key).where(ImpactCase.report_id == rid))).scalars().all()
    # 읽기를 끝낸다 — 런 폴더를 KooSlurm 에서 읽는 동안(PROV_BUDGET_S 초까지) 트랜잭션을 열어 두지 않는다(울타리 · 검토 2차). 부르는 쪽은
    # 앞 단계(반입 · 꾸러미 원장)를 이미 굳혔다 — 여기서 굳는 것은 이 읽기뿐이다.
    await db.commit()
    folders = _run_folders(keys)
    if not folders:
        return {"state": "absent", "why": "리포트 케이스 키에 런 폴더(Run_*) 이름이 없습니다 — 런 출처를 찾을 자리를 모릅니다"}
    # 런 폴더는 리포트 곁이다 — KooSlurm 작성기는 리포트를 `<output_dir>/<kind>_report.html` 에서 보고(`_report_entry`),
    # KooChainRun 은 런을 `<output_dir>/Run_<id>` 에 둔다. 리포트 경로는 판정(`judge`)이 결과 폴더 안인지 이미 봤다.
    got = await _read_provenance(client, sid, str(PurePosixPath(str(entry["path"])).parent), folders)
    runs = got["runs"]
    ledger: dict = {"runs": runs, **{k: one_line(v, IMAGE_LONG_MAX) for k, v in got["first"].items()}}
    if got["timed_out"]:
        ledger["timed_out"] = True
    if not runs["read"]:
        if runs["errors"]:
            return {"state": "failed", "why": f"provenance.json 을 받지 못했습니다 — {ledger['error_why']}", **ledger}
        if runs["refused"]:
            return {"state": "failed", "why": f"provenance.json 을 받지 않았습니다 — {ledger['refused_why']}", **ledger}
        if got["timed_out"]:
            return {"state": "failed", "why": f"{PROV_BUDGET_S:g}초 안에 provenance.json 을 하나도 받지 못했습니다", **ledger}
        return {"state": "absent", "why": f"런 폴더에 provenance.json 이 없습니다(0/{runs['asked']})", **ledger}
    report = await db.get(ImpactReport, rid)
    if report is None:
        return {"state": "failed", "why": "반입한 리포트를 찾지 못했습니다", **ledger}
    report.reservation = {**(report.reservation or {}),
                          "images_used": {"sif": _sif_rows(got["sifs"]),
                                          "runs": {"listed": runs["listed"], "read": runs["read"]}}}
    return {"state": "loaded", **ledger}
