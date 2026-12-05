# 콘솔 e2e 의 백엔드 쪽 손 — 백엔드 venv 에서 돈다: 꼬리표 사용자 · 토큰 심기, 꼬리표 사용자의 queued 잡만 돌리는 작은 워커, 자동 파이프라인 잡 상태 흉내, 뒷정리
"""harness.py 가 부른다(백엔드 venv 의 python · 작업 트리 백엔드 · 시험 DB · 임시 저장소 — 환경은 harness 가 준다). 접속 주소는 찍지 않는다.

꼬리표 — 사용자 이메일 `e2e_<역할>_<tag>@kooremapper.test`. 뒷정리는 그 꼬리표의 사용자와 그들이 만든 것만 지운다.

  seed <tag> <out.json>             사용자 넷(me · peer 같은 그룹 · submit 제출 계정 · admin 시스템 관리자)과 짧은 토큰 → out.json(0600)
  worker <tag>                      꼬리표 사용자의 queued 로컬 잡을 한 번씩 돌린다(외부 · 후처리 예약은 손대지 않는다) — SIGTERM 까지
  set-subject <session_id> <task> <rev>   세션의 허브 과제 · 개발 단계를 바로 적는다(과제 풀이 없이 — 시험 DB 에 과제 목록이 없다)
  auto stcx <run_ref> <slurm>       자동 실행의 stcx 잡을 running + Slurm 번호로(워커가 낸 것처럼)
  auto pp <run_ref>                 후처리 예약 잡이 생기기를 기다려 running 으로
  auto done <run_ref> <report.html> 실행 세션에 리포트를 반입하고 후처리 예약을 성공으로
  seed-cae <session_id> <project>   꼬리표 사용자의 세션에 해석 온톨로지 꾸러미(백엔드 시험 픽스처 cae_package_v14_min)를 실은 리포트 하나를
                                    심는다(꾸러미의 원본 HTML sha256 · 각도에 맞춘 행 — 화면 반입으로는 짝이 안 맞는다) → 리포트 id
  seed-recipes                      리포 씨앗 레시피(platform/recipes — origin git · 주인 없음)를 시험 DB 에 넣는다(API 기동이 하는 일 — 임시 API 는
                                    --lifespan off 라 넣지 않는다 · 있으면 그대로 · 플랫폼 것이라 뒷정리가 지우지 않는다) → 넣은 수
  cleanup <tag>                     지운다(꼬리표가 `*` 면 e2e_ 사용자 전부 — 멈춘 앞 실행의 찌꺼기)
  count <tag>                       남은 것을 센다
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import signal
import sys
from pathlib import Path

BACKEND = Path(os.environ["KOORM_E2E_BACKEND"])
sys.path.insert(0, str(BACKEND))
sys.dont_write_bytecode = True

from sqlalchemy import delete, func, or_, select, text, update  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import (AutoRun, Campaign, ImpactCase, ImpactReport, Job, OntoAlias, PartMap, PersonalAccessToken,  # noqa: E402
                        Recipe, RecipeRun, RecipeVersion, ReportBundle, Session, SessionFile, User)
from app.shared import security  # noqa: E402

DOMAIN = "@kooremapper.test"
ROLES = (("me", "E2E 나", "e2e-{tag}"), ("peer", "E2E 같은 그룹 동료", "e2e-{tag}"), ("submit", "E2E 자동 제출 계정", "e2e-svc-{tag}"),
         ("admin", "E2E 시스템 관리자", "e2e-admin-{tag}"))     # 관리자만 여는 화면(별칭 · 받기 관리)을 잰다 — 시험 DB 에만 있고 꼬리표로 지운다


def _like(tag: str) -> str:
    return "e2e\\_%" + DOMAIN if tag == "*" else f"e2e\\_%\\_{tag}{DOMAIN}"


async def _users(db, tag: str) -> list[User]:
    users = list((await db.execute(select(User).where(User.email.like(_like(tag))))).scalars())
    for u in users:      # 지우기 전에 꼴을 한 번 더 본다 — 남의 사용자를 지우지 않는다
        assert u.email.startswith("e2e_") and u.email.endswith(DOMAIN), u.email
    return users


async def seed(tag: str, out: str) -> None:
    assert re.fullmatch(r"[a-z0-9]{6,16}", tag), tag
    res = {"tag": tag, "users": {}}
    async with SessionLocal() as db:
        for role, name, dept in ROLES:
            u = User(email=f"e2e_{role}_{tag}{DOMAIN}", password_hash=security.hash_password(secrets.token_urlsafe(24)),
                     is_active=True, display_name=f"{name} {tag}", department=dept.format(tag=tag), is_system_admin=role == "admin")
            db.add(u)
            await db.flush()
            res["users"][role] = {"id": u.id, "email": u.email, "name": u.display_name,
                                  "token": security.create_access_token(u.id, u.token_version or 0)}
        await db.commit()
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)


async def worker(tag: str) -> None:
    """꼬리표 사용자의 queued 잡만 — 집어 running 으로 바꾼 뒤 runner_loop._execute 를 한 번(dev 워커 고리는 붙이지 않는다)."""
    from app.worker import runner_loop
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    print("worker ready", flush=True)
    while not stop.is_set():
        async with SessionLocal() as db:
            rows = (await db.execute(
                select(Job.id, Job.operation).join(User, User.id == Job.user_id)
                .where(Job.status == "queued", User.email.like(_like(tag))).order_by(Job.created_at))).all()
        for jid, op in rows:
            if runner_loop._is_external(op) or op == "postprocess":
                continue          # 외부 · 후처리 예약은 시험이 상태를 바꾼다(auto). 레시피 잡은 돌린다(격리 샌드박스 — 백엔드 venv python)
            async with SessionLocal() as db:
                got = (await db.execute(text("UPDATE jobs SET status='running', started_at=clock_timestamp() "
                                             "WHERE id=:i AND status='queued' RETURNING id"), {"i": jid})).first()
                await db.commit()
            if got:
                await runner_loop._execute(jid)
                print("ran", op, jid, flush=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.4)
        except asyncio.TimeoutError:
            pass


async def set_subject(session_id: str, task: str, rev: str) -> None:
    async with SessionLocal() as db:
        s = await db.get(Session, session_id)
        owner = await db.get(User, s.user_id) if s else None
        assert owner is not None and owner.email.startswith("e2e_"), "꼬리표 사용자의 세션만"
        await db.execute(update(Session).where(Session.id == session_id).values(task_key=task, dev_rev=rev))
        await db.commit()


async def auto(cmd: str, ref: str, *rest: str) -> None:
    async with SessionLocal() as db:
        run = await db.get(AutoRun, ref)
        assert run is not None, ref
        if cmd == "stcx":
            await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(
                status="running", started_at=func.clock_timestamp(), external_ref={"slurm_job_id": rest[0]}))
        elif cmd == "pp":
            for _ in range(240):                     # 화면의 상태 부르기가 사슬을 밀어 후처리 예약을 만든다
                await db.refresh(run)
                if run.postprocess_job_id:
                    break
                await db.rollback()
                await asyncio.sleep(0.25)
            assert run.postprocess_job_id, "후처리 예약이 생기지 않았다 — 화면이 상태를 부르지 않았다"
            await db.execute(update(Job).where(Job.id == run.postprocess_job_id).values(status="running", started_at=func.clock_timestamp()))
        elif cmd == "done":
            from app.modules.reports import services as rsvc
            s = await db.get(Session, run.run_session_id)
            rep = await rsvc.ingest_report(db, s, filename=Path(rest[0]).name, raw=Path(rest[0]).read_bytes())
            await db.execute(update(Job).where(Job.id == run.postprocess_job_id).values(
                status="succeeded", external_ref={"report_ids": [rep.id]}, finished_at=func.clock_timestamp()))
        else:
            raise SystemExit(f"모르는 auto 명령 {cmd}")
        await db.commit()


async def seed_recipes() -> None:
    from app.modules.recipes import services as recipe_svc
    async with SessionLocal() as db:
        print(json.dumps({"added": await recipe_svc.load_exported(db)}))


async def seed_cae(session_id: str, project: str) -> None:
    """백엔드 시험(test_cae_attach)과 같은 꼴 — 원본 HTML 파일 행(꾸러미의 sha256) · 리포트 · 각도 행을 심고 꾸러미를 싣는다."""
    import ulid
    from app.modules.reports import services as rsvc
    from app.shared import storage
    fix = BACKEND / "tests" / "fixtures" / "cae_package_v14_min.json"
    pkg = json.loads(fix.read_text(encoding="utf-8"))
    async with SessionLocal() as db:
        s = await db.get(Session, session_id)
        owner = await db.get(User, s.user_id) if s else None
        assert owner is not None and owner.email.startswith("e2e_"), "꼬리표 사용자의 세션만"
        storage.ensure_session_dir(s.user_id, s.id)
        html = SessionFile(session_id=s.id, filename="cae_report.html", rel_path=f"{s.storage_path}/cae_report.html", kind="input",
                           size_bytes=1, sha256=pkg["source"]["html"]["sha256"])
        db.add(html)
        await db.flush()
        rep = ImpactReport(id=ulid.new().str, session_id=s.id, user_id=s.user_id, kind="sphere", n_cases=2, source_file_id=html.id,
                           label=f"E2E 해석 온톨로지 {s.name}", project_name=project)
        db.add(rep)
        await db.flush()
        for o in pkg["objects"]:
            if o["type"] == "cae_run":
                db.add(ImpactCase(report_id=rep.id, case_key=o["properties"]["case_key"], identity={"angle": {"name": o["label"]}}))
        await db.commit()
        await rsvc.attach_ontology(db, rep, fix.read_bytes(), filename="cae_report.ontology.json")
        print(json.dumps({"report_id": rep.id}))


async def _owned(db, ids: list[int]) -> dict[str, list]:
    sids = list((await db.execute(select(Session.id).where(Session.user_id.in_(ids)))).scalars())
    emails = list((await db.execute(select(User.email).where(User.id.in_(ids)))).scalars())
    return {
        "users": ids,
        # 레시피는 이름이 전사 하나라 사용자 · 세션 밖에 산다 — 올린 레시피(판 · 실행은 따라 지워진다)와 남의 레시피를 돌린 실행
        "recipes": list((await db.execute(select(Recipe.id).where(Recipe.created_by.in_(ids)))).scalars()),
        "recipe_runs": list((await db.execute(select(RecipeRun.id).where(RecipeRun.user_id.in_(ids)))).scalars()),
        # 남의(씨앗 따위 — 주인 없음) 레시피에 올린 판 — 레시피째 지워지지 않으니 따로(지운 사용자의 판은 created_by 가 비어 남는다)
        "recipe_versions": list((await db.execute(select(RecipeVersion.id).where(RecipeVersion.created_by.in_(ids)))).scalars()),
        # 별칭은 붙인 사람의 이메일만 적힌다(관리자 화면이 붙인 것)
        "aliases": list((await db.execute(select(OntoAlias.alias).where(OntoAlias.confirmed_by.in_(emails or [""])))).scalars()),
        "sessions": sids,
        "runs": list((await db.execute(select(AutoRun.run_ref).where(or_(AutoRun.created_by.in_(ids),
                                                                         AutoRun.run_session_id.in_(sids))))).scalars()),
        "campaigns": list((await db.execute(select(Campaign.id).where(Campaign.created_by.in_(ids)))).scalars()),
        "part_maps": list((await db.execute(select(PartMap.id).where(PartMap.created_by.in_(ids)))).scalars()),
        "bundles": list((await db.execute(select(ReportBundle.id).where(ReportBundle.created_by.in_(ids)))).scalars()),
        "reports": list((await db.execute(select(ImpactReport.id).where(or_(ImpactReport.user_id.in_(ids),
                                                                            ImpactReport.session_id.in_(sids))))).scalars()),
        "jobs": list((await db.execute(select(Job.id).where(or_(Job.user_id.in_(ids), Job.session_id.in_(sids))))).scalars()),
    }


async def count(tag: str) -> dict:
    async with SessionLocal() as db:
        got = await _owned(db, [u.id for u in await _users(db, tag)])
        queued = (await db.execute(select(func.count()).select_from(Job).where(Job.id.in_(got["jobs"]), Job.status == "queued"))).scalar_one()
    out = {k: len(v) for k, v in got.items()} | {"queued_jobs": queued}
    print(json.dumps(out))
    return out


async def cleanup(tag: str) -> None:
    async with SessionLocal() as db:
        got = await _owned(db, [u.id for u in await _users(db, tag)])
        await db.execute(delete(RecipeRun).where(RecipeRun.id.in_(got["recipe_runs"])))
        await db.execute(delete(RecipeVersion).where(RecipeVersion.id.in_(got["recipe_versions"])))
        await db.execute(delete(Recipe).where(Recipe.id.in_(got["recipes"])))
        if got["aliases"]:
            emails = list((await db.execute(select(User.email).where(User.id.in_(got["users"])))).scalars())
            await db.execute(delete(OntoAlias).where(OntoAlias.alias.in_(got["aliases"]), OntoAlias.confirmed_by.in_(emails)))
        await db.execute(delete(AutoRun).where(AutoRun.run_ref.in_(got["runs"])))
        await db.execute(delete(ReportBundle).where(ReportBundle.id.in_(got["bundles"])))
        await db.execute(delete(PartMap).where(PartMap.id.in_(got["part_maps"])))
        await db.execute(delete(Campaign).where(Campaign.id.in_(got["campaigns"])))
        await db.execute(delete(Job).where(Job.id.in_(got["jobs"])))
        await db.execute(delete(ImpactReport).where(ImpactReport.id.in_(got["reports"])))
        await db.execute(delete(SessionFile).where(SessionFile.session_id.in_(got["sessions"])))
        await db.execute(delete(Session).where(Session.id.in_(got["sessions"])))
        await db.execute(delete(PersonalAccessToken).where(PersonalAccessToken.user_id.in_(got["users"])))
        await db.execute(delete(User).where(User.id.in_(got["users"])))
        await db.commit()
    print(json.dumps({k: len(v) for k, v in got.items()}))


def main(argv: list[str]) -> None:
    cmd, *args = argv
    fn = {"seed": seed, "worker": worker, "set-subject": set_subject, "auto": auto, "seed-cae": seed_cae, "seed-recipes": seed_recipes, "cleanup": cleanup,
          "count": count}[cmd]
    asyncio.run(fn(*args))


if __name__ == "__main__":
    main(sys.argv[1:])
