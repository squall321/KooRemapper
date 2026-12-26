# 리포트를 **개발 개정**에 잇는다 — 기계는 후보를 내고 **사람이 확정**한다
"""왜 사람이 확정하나. 개정 이름은 원천마다 뜻이 다르다 — SP 스스로 `model_revision` 은
"BOM 부품 리비전과 다른 것" 이라고 적었다. 짐작으로 붙이면 **틀려도 그럴듯하고**, 그럴듯한
오류는 몇 달 뒤 결과를 비교할 때 발견된다. 그래서 근거를 함께 보이고 사람이 고른다
(StepForge 와 같은 규율 · 계획서 §3-2).

**과제는 허브 것이다**(`source="hub"`). 우리는 `dev_revision` 만 만들고, 그것이 과제를
가리킨다 — 그 방향만 허용된다(SP `managed.py`: "막지 않는 것은 이 설치의 관계가 그 객체를
가리키는 것").

★**`eng_meta` 를 지우지 않는다.** DataHub 등재 양식과 같은 모양이고 필터·패싯이 거기 물려
있다(계획서 §3-3). 둘이 어긋나면 **관계가 정본**이고, 어긋났다는 사실을 **띄운다** —
조용히 맞추면 사람이 넣은 값과 저장된 값이 달라지고 그 차이는 아무 데도 안 뜬다.
"""
from __future__ import annotations

import logging
import re
import weakref
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, func, inspect, or_, select, text, update
from sqlalchemy.exc import DBAPIError

from app.models import (SOURCE_HUB, SOURCE_SELF, ImpactReport, OntoAlias,
                        OntoObject, OntoPreviousKey, OntoRelation)
from app.reports.datahub import DataHubError, parse_stage
from app.reports.headline import worst_mpa
from app.shared.errors import short_error

logger = logging.getLogger("koorm.ontology")

TYPE_REVISION = "dev_revision"
TYPE_TASK = "plm_task"
TYPE_MODEL = "plm_model"
TYPE_REPORT = "impact_report"       # 우리 1급 표 — `onto_objects` 에 행을 만들지 않는다
REL_OF = "revision_of"
REL_SUPERSEDES = "supersedes"
REL_MEASURED = "measured_at"
UNLINK_MARK = "unlinked_at"        # 사람이 끊은 리포트 선에 다는 칸(+ unlinked_by) — 「끊은 기록」(11-11)

# ★개정 순서를 **데이터로** 만드는 규칙. 코드에 암묵이던 것(정규식 나열 순서)을 꺼낸 값이다.
#   `r` 을 그 단계의 **끝**에 두는 것은 우리가 고른 약속이다 — 재차수가 정규 차수 뒤에 온다고
#   본다. 틀렸으면 `rev_seq` 를 손으로 고칠 수 있다(그래서 데이터로 둔다).
PHASE_ORDER = {"pre": 0, "dv": 1, "pv": 2, "pra": 3, "mp": 4}
ROUND_RANK = {None: 0, "1": 1, "2": 2, "3": 3, "r": 4}


def rev_seq(phase: str, round_: str | None) -> int:
    return PHASE_ORDER[phase] * 10 + ROUND_RANK.get(round_, 0)


def revision_key(task_key: str, code: str) -> str:
    return f"{task_key}@{code}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ReportsBusy(Exception):
    """판 이름을 쥔 트랜잭션이 잠그려던 리포트 행(또는 옮길 판)을 다른 트랜잭션이 쥐고 있다 — 기다리면 교착할 수 있어 기다리지 않았다."""


_NAMES_HELD = "onto_rev_names_tx"     # 판 이름 잠금을 쥔 바깥 트랜잭션(약한 참조) — `db.info` 에 둔다
# 층 2 반영이 옮길 리포트를 한꺼번에 먼저 잠근 바깥 트랜잭션(약한 참조) — `db.info` 에 둔다. ★표시는 그 트랜잭션이 커밋 · 되감기로 끝날 때까지
# 간다(저장점을 되감아도 남는다). 그동안 같은 세션에서 다른 리포트 길(확정 · 잇기 · 메타 고침 …)을 부르지 말 것 — 그 길의 `lock_reports` 가
# 리포트를 기다리지 않고 `ReportsBusy` 를 올린다. 운영 길에는 없다 — 받기는 반영 뒤 곧 커밋하고 그 뒤에 잇는다(고침 커밋 적대 검토 12-04)
_REPORTS_FIRST = "onto_reports_first_tx"


def _marked(db, name: str) -> bool:
    """이 세션의 지금 바깥 트랜잭션에 그 표시가 있나(약한 참조 — 그 트랜잭션이 끝나면 표시도 뜻을 잃는다)."""
    ref, tx = db.info.get(name), db.sync_session.get_transaction()
    return ref is not None and tx is not None and ref() is tx


def _names_held(db) -> bool:
    """이 세션의 지금 바깥 트랜잭션이 판 이름 잠금을 쥐었나(트랜잭션 잠금이라 그 트랜잭션이 끝나면 풀린다)."""
    return _marked(db, _NAMES_HELD)


async def lock_reports(db, ids, *, wait: bool = True) -> set[str]:
    """리포트 행을 id 차례로 잠근다(`SELECT … ORDER BY id FOR UPDATE`, 트랜잭션이 끝날 때 풀린다).

    ★리포트 선(리포트 → 개정)을 고치는 **모든 길**이 다른 행을 건드리기 전에 이것부터 한다 — 사람 확정 · 끊기 · 끊은 기록 지우기 ·
    인제스트 때 잇기 · 자동 잇기 · 관리자 일괄 적용 · 허브 이름 바뀜 옮기기. 잠금 차례가 하나(리포트 행 먼저 id 차례, 그다음 판
    이름 — `lock_revision_names`)라 서로 교착하지 않고, 잠근 뒤에 다시 읽으므로 겹친 쪽이 본 것을 덮지 않는다(검토 R11 · R7 · R2 —
    받기 뒤 자동 잇기는 긴 트랜잭션이다).
    DB 에 없는 리포트(시험의 손 객체)는 잠글 것이 없어 지나간다 — 돌려주는 것은 잠근 리포트 id(DB 에 있는 것)다.
    ★판 이름을 이미 쥔 트랜잭션은 리포트 행을 **기다리지 않는다**(NOWAIT) — 그 리포트를 쥐고 판 이름을 기다리는 길(손 확정 · 인제스트
    때 잇기)과 교착한다(재검토 11-12 rr5 — 이름 바뀜 옮기기가 앞 과제의 판을 쥔 채 뒤 과제에 그새 이어진 리포트를 기다렸다). 못 잠그면
    그 저장점만 되감고 `ReportsBusy` 다(부르는 쪽 — 옮기기 — 가 미룬다). 이미 쥔 행은 NOWAIT 이어도 그대로 잠긴다.
    `wait=False` 면 판 이름을 쥐기 전에도 기다리지 않는다 — 관리자가 누른 합침 옮기기가 쓴다(재검토 11-14 F-08 — 누름이 그 리포트를
    쥔 트랜잭션이 끝날 때까지 답 없이 기다렸다).
    ★층 2 반영이 옮길 리포트를 한꺼번에 먼저 잠근 트랜잭션(`reflect_after_sync` — `_REPORTS_FIRST`)도 그 뒤로는 리포트를 기다리지 않는다.
    그 뒤에 만나는 리포트는 그새 이어진 것이라 id 가 먼저 쥔 것보다 작을 수 있다 — 기다리면 id 차례가 깨져 세션 지우기(세션 → 리포트 id
    차례)와 교착했다(최종 검토 12-04 — 옮기기가 판 이름을 쥐기 전의 첫 잠금이 기다렸다). 못 잠그면 위와 같이 `ReportsBusy`(그 과제를 미룬다).
    """
    keys = sorted({str(i) for i in ids if i})
    if not keys:
        return set()
    stmt = select(ImpactReport.id).where(ImpactReport.id.in_(keys)).order_by(ImpactReport.id)
    if wait and not _names_held(db) and not _marked(db, _REPORTS_FIRST):
        return set((await db.execute(stmt.with_for_update())).scalars().all())
    try:
        async with db.begin_nested():
            return set((await db.execute(stmt.with_for_update(nowait=True))).scalars().all())
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03":          # lock_not_available
            raise ReportsBusy("누가 지금 고치는 중인 리포트가 있습니다") from exc
        raise


async def lock_revision_names(db, keys, *, wait: bool = True) -> None:
    """판 **이름** 잠금 — 아직 없는 판 key 도 잠근다(`pg_advisory_xact_lock`, 트랜잭션이 끝날 때 풀린다).

    리포트 행 잠금은 리포트마다라 **다른 리포트 둘**이 같은 새 판을 같은 순간 처음 만들면 서로 막지 못했다 — 둘째가 유일 제약
    (`uq_onto_objects_type_key`)에 걸려 인제스트는 리포트째 잃고 손 확정은 500 이었다(재검토 11-12 rr1). 판 행을 만들거나 고치거나 판
    key 를 그리로 바꾸는 길(`set_revision` · `move_task_revisions`)은 판 행을 읽기 **전에** 이것을 건다 — 둘째는 첫째가 끝날 때까지
    기다렸다가 그때의 판을 읽어 쓴다. 행이 아직 없을 수 있어 행 잠금(FOR UPDATE)으로는 못 한다(이름 잠금이라야 한다).
    ★잠금 차례 — 리포트 행 먼저(`lock_reports`), 그다음 판 이름(key 차례). 두 정수 꼴(`hashtext('dynaforge.rev')` · `hashtext(key)`)이라
    받기 잠금(정수 하나 꼴 — `plm_sync.try_lock`)과 열쇠 공간이 겹치지 않는다.
    ★판 이름끼리의 차례 — 한 트랜잭션이 이름을 여럿 쥐는 길은 둘이다. 받기 뒤 자동 잇기 회차(`auto_link_tasks` — 리포트 차례로 판을 하나씩
    쥐어 회차 전체로는 key 차례가 아니다)와 받기 반영(`move_task_revisions` — 과제마다 key 차례). 둘이 겹치면 이름끼리 교착할 수 있어 둘 다
    받기 잠금(`plm_sync.LOCK_HOLDERS`) 아래에서만 돈다 — 그 잠금이 가른다. 이름을 여럿 쥐는 새 길도 받기 잠금을 쥐고 돈다(고침 커밋 적대
    검토 12-04).
    `wait=False` 면 남이 쥔 이름을 기다리지 않는다(`pg_try_advisory_xact_lock`) — 하나라도 못 쥐면 이번에 쥔 이름을 다 놓고(저장점을
    되감으면 그 안에서 쥔 이름이 풀린다) `ReportsBusy` 다. 관리자가 누른 합침 옮기기가 쓴다(재검토 11-14 F-08).
    """
    keys = sorted({str(k) for k in keys if k})
    if wait:
        for k in keys:
            await db.execute(text("select pg_advisory_xact_lock(hashtext('dynaforge.rev'), hashtext(:k))"), {"k": k})
    else:
        async with db.begin_nested():
            for k in keys:
                if not (await db.execute(text(
                        "select pg_try_advisory_xact_lock(hashtext('dynaforge.rev'), hashtext(:k))"), {"k": k})).scalar():
                    raise ReportsBusy("누가 지금 고치는 중인 판이 있습니다")
    if keys:
        db.info[_NAMES_HELD] = weakref.ref(db.sync_session.get_transaction())   # 이 트랜잭션은 이제 리포트를 기다리지 않는다


# ── 후보 ───────────────────────────────────────────────────────────────────

async def candidates(db, report: ImpactReport, *, task_key: str = "") -> list[dict]:
    """개정 코드 후보와 **근거**. 고르지 않는다 — 고르는 것은 사람이다.

    근거 셋(계획서 §3-2) —
      ① `eng_meta.dev_revision.code` — 이미 형식 검증을 통과한 값이다(가장 강한 근거)
      ② 리포트에 박힌 `project_name` — 수동 메타를 안 채운 리포트도 잡힌다
      ③ 허브 `plm_model.model_revision` — 과제가 정해졌을 때만 물을 수 있다
    """
    out: list[dict] = []
    seen: set[str] = set()

    def add(code: str, source: str, evidence: str) -> None:
        code = (code or "").strip()
        if not code or code in seen:
            return
        try:
            rev = parse_stage(code)
        except DataHubError as exc:
            # 형식이 아닌 것도 **버리지 않고** 보여 준다 — 사람이 보고 고칠 수 있다.
            out.append({"code": code, "source": source, "evidence": evidence,
                        "valid": False, "why": str(exc)})
            seen.add(code)
            return
        seen.add(code)
        out.append({"code": code, "phase": rev["phase"], "round": rev.get("round"),
                    "rev_seq": rev_seq(rev["phase"], rev.get("round")),
                    "source": source, "evidence": evidence, "valid": True})

    em = report.eng_meta or {}
    dev = em.get("dev_revision") or {}
    if dev.get("code"):
        add(str(dev["code"]), "eng_meta", "수동 메타의 dev_revision.code")

    # ② 리포트에 박힌 이름의 꼬리에서 단계를 찾아본다. **찾지 못하면 아무 말도 하지 않는다** —
    #    없는 후보를 만들어 내면 사람이 그것을 고를 수 있게 된다.
    embed = str(report.project_name or "")
    if embed:
        tail = embed.replace("-", "_").split("_")[-1].lower()
        add(tail, "report_embed", f"리포트에 박힌 project_name {embed!r} 의 꼬리")

    # ③ 허브 개발모델의 model_revision — 과제가 정해졌을 때만.
    if task_key:
        rows = (await db.execute(
            select(OntoObject).where(OntoObject.type_slug == TYPE_MODEL,
                                     OntoObject.source == SOURCE_HUB,
                                     OntoObject.deleted.is_(False)))).scalars().all()
        for m in rows:
            props = m.properties or {}
            if str(props.get("task") or "") != task_key:
                continue
            if props.get("model_revision"):
                add(str(props["model_revision"]), "hub_model_revision",
                    f"허브 개발모델 {m.key!r} 의 model_revision"
                    f"({props.get('model_revision_kind') or '종류 미지정'})")
    return out


# ── 확정 ───────────────────────────────────────────────────────────────────

async def _ancestors(db, start_key: str) -> set[str]:
    """`supersedes` 를 따라 앞으로 거슬러 닿는 판 key 들(자기 포함) — 순환 검사가 쓴다. ★살아 있는 앞 판 선을 **모두** 따라간다 — 한 판에
    앞 판 선이 둘일 수 있다(12-03 전에 앞 판을 바꿔 다시 확정한 판 — 이제 다시 확정은 옛 선을 걷는다). 예전엔 개정 줄이 보이는 선(나중 선) 하나만 따라가 옛 선을 거쳐
    도는 줄을 놓쳤다(다음 판 목록 11-15)."""
    seen: set[str] = set()
    todo = [start_key] if start_key else []
    while todo:
        seen.update(todo)
        nxt = set((await db.execute(select(OntoRelation.dst_key).where(
            OntoRelation.relation == REL_SUPERSEDES, OntoRelation.src_type == TYPE_REVISION,
            OntoRelation.src_key.in_(todo), OntoRelation.deleted.is_(False)))).scalars())
        todo = sorted(nxt - seen)
    return seen


async def lock_supersedes(db, *, wait: bool = True) -> None:
    """앞 판 줄(`supersedes`) 잠금 — 앞 판 선을 새로 긋거나 옮기는 길이 순환 검사 **앞에서** 쥔다(트랜잭션이 끝날 때 풀린다). 판 이름 잠금은
    판마다라 서로 다른 판 둘을 고치는 확정 둘(X@dv1 ← X@pv1 · X@pv1 ← X@dv1)을 줄 세우지 못했다 — 둘 다 상대의 굳지 않은 선을 못 보고
    검사를 지나 고리가 굳었다(재검토 11-14 F-11). ★잠금 차례 — 리포트 행 → **이것** → 판 이름. 판 이름보다 먼저다 — 받기의 이름 바뀜
    반영은 과제마다 판 이름을 나눠 쥐는데(이것을 쥔 채 다음 과제의 이름을 기다린다), 이름을 쥔 확정이 이것을 기다리면 둘이 서로를
    기다린다. 판 이름과 다른 열쇠 공간이다(`hashtext('dynaforge.supersedes')`). `wait=False` 면 기다리지 않고 `ReportsBusy`(합침 옮기기의
    누름)."""
    if wait:
        await db.execute(text("select pg_advisory_xact_lock(hashtext('dynaforge.supersedes'), 0)"))
    elif not (await db.execute(text("select pg_try_advisory_xact_lock(hashtext('dynaforge.supersedes'), 0)"))).scalar():
        raise ReportsBusy("누가 지금 앞 판 줄을 고치는 중입니다")


async def _edge(db, relation: str, src_type: str, src_key: str,
                dst_type: str, dst_key: str, **props) -> None:
    found = (await db.execute(
        select(OntoRelation).where(OntoRelation.relation == relation,
                                   OntoRelation.src_type == src_type,
                                   OntoRelation.src_key == src_key,
                                   OntoRelation.dst_type == dst_type,
                                   OntoRelation.dst_key == dst_key))).scalar_one_or_none()
    if found is None:
        db.add(OntoRelation(relation=relation, src_type=src_type, src_key=src_key,
                            dst_type=dst_type, dst_key=dst_key, source=SOURCE_SELF,
                            properties=props or None, deleted=False))
    else:
        found.deleted = False
        if props:
            found.properties = {**(found.properties or {}), **props}
    await db.flush()


async def set_revision(db, report: ImpactReport, *, task_key: str, code: str,
                       model_key: str = "", supersedes: str = "",
                       decided_by: str = "", note: str = "",
                       source: str = "manual") -> dict:
    """리포트를 과제의 한 개정에 **확정해서** 잇는다.

    실패를 예외로 올리지 않는다 — `{"ok": False, "error": …}` 다(이 리포 규약).
    ★사람이 끊은 리포트(끊은 기록이 있다)는 기계 경로(`source` 가 manual 이 아닌 것)를 `unlinked` 로 거절하고, 사람이 잇는
    것(manual)은 끊은 기록을 지우고 잇는다(11-11). 사람이 **이 리포트를** 다른 판에 확정해 두었으면 기계 경로는 `kept_manual` 로
    거절한다 — 리포트마다(선의 `link_source`) 가른다. 리포트 행을 먼저 잠그고 그 뒤에 읽는다(`lock_reports`).
    ★사람이 **기계 판**에 확정하면(11-15) 그 판에 얹힌 표시 없는 옛 선에 먼저 기계가 이었다고 적는다 — 그 판이 사람 판이 되면서 남의
    리포트가 사람 선으로 굳지 않게. 그 리포트를 누가 고치는 중이라 못 잠그면 `busy` 로 거절한다. 거절은 모두 쓰기 앞이다.
    """
    task_key = (task_key or "").strip()
    code = (code or "").strip()
    if not task_key or not code:
        return {"ok": False, "error": "missing", "detail": "과제와 개정 코드가 둘 다 필요합니다"}
    try:
        rev = parse_stage(code)
    except DataHubError as exc:
        return {"ok": False, "error": "bad_code", "detail": str(exc)}
    # 리포트 행을 먼저 잠그고 그 뒤에 읽는다 — 같은 리포트를 고치는 다른 길과 겹쳐도 선이 둘이 되거나(R11) 끊은 기록이 지워지지
    # 않는다(R2). 받기 뒤 자동 잇기가 이 리포트를 쥐고 있으면 그것이 커밋할 때까지 기다린다.
    # ★사람이 **기계 판**에 확정하면 그 판에 표시 없는 옛 선으로 얹힌 남의 리포트도 **같은 문장으로** 잠근다(id 차례 — 아래에서 그
    #   선들에 적는다, 재검토 11-15 RF-B-1). 잠그기 전에 보는 자리라 칸만 읽는다(정체 맵에 판 객체를 남기지 않는다).
    key = revision_key(task_key, code)
    also: list[str] = []
    if source == "manual":
        seen = (await db.execute(select(OntoObject.properties).where(
            OntoObject.type_slug == TYPE_REVISION, OntoObject.key == key))).first()
        if seen is not None and (seen[0] or {}).get("rev_source") != "manual":
            also = await _old_line_reports(db, key)
    locked = await lock_reports(db, [report.id, *also])
    if str(report.id) not in locked and inspect(report).has_identity:
        # 읽은 뒤 그사이 지워졌다(지우기가 굳은 뒤 차례가 왔다) — 선을 넣으면 지운 리포트의 선이 남는다(0019 트리거는 지울 때 한 번
        # 돈다 — 재검토 11-12). DB 에 넣은 적 없는 손 객체(시험)는 잠글 것이 없어 지나간다.
        return {"ok": False, "error": "report_gone", "detail": "리포트가 그사이 지워졌습니다"}
    # ★사람이 끊은 리포트(11-11) — 기계 경로(인제스트 때 잇기 · 수동 메타 고침 · 자동 잇기)는 **다시 잇지 않는다**. 이 자리에서
    #   막아야 앞으로 생길 자동 경로도 같은 규칙을 지난다. 사람이 손으로 이으면(manual) 아래에서 기록을 지운다.
    marks = await unlink_rows(db, report.id)
    if marks and source != "manual":
        return {"ok": False, "error": "unlinked",
                "detail": "사람이 이 리포트의 개정 연결을 끊었습니다 — 기계는 다시 잇지 않습니다"
                          "(손으로 다시 잇거나 끊은 기록을 지우면 다시 잇습니다)"}
    live = (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.src_type == TYPE_REPORT,
        OntoRelation.src_key == str(report.id), OntoRelation.deleted.is_(False))
        .execution_options(populate_existing=True))).scalars().all()
    if source != "manual":
        # ★사람이 **이 리포트를** 다른 판에 확정했으면 기계(인제스트 때 잇기 · 수동 메타 고침 · 자동 잇기 · 일괄 적용)는 옮기지
        #   않는다 — 리포트마다 가른다(검토 R5: 남이 자기 리포트를 같은 판에 확정했다고 내 기계 선이 굳으면 안 된다).
        others = [e for e in live if e.dst_key != key]
        legacy = await _manual_revisions(db, [e.dst_key for e in others if not (e.properties or {}).get("link_source")])
        if any(_human_link(e.properties, e.dst_key, legacy) for e in others):
            return {"ok": False, "error": "kept_manual",
                    "detail": "사람이 이 리포트를 다른 판에 확정했습니다 — 기계는 옮기지 않습니다(사람이 다시 확정하거나 끊으면 바뀝니다)"}

    # 과제 거울이 있으면 확인한다. **없다고 막지는 않는다** — 허브가 아직 없을 수 있고,
    # 그때 막으면 개정을 아예 못 붙인다. 대신 "확인 못 했다" 를 돌려준다.
    task = (await db.execute(
        select(OntoObject).where(OntoObject.type_slug == TYPE_TASK,
                                 OntoObject.key == task_key))).scalar_one_or_none()
    unverified = task is None

    if supersedes and supersedes == key:
        return {"ok": False, "error": "self_supersede", "detail": "자기를 앞 판으로 둘 수 없습니다"}

    if supersedes:
        await lock_supersedes(db)       # 앞 판 줄 잠금 — 리포트 행 다음 · 판 이름 앞(차례는 `lock_supersedes`)
    # ★판 이름 잠금(리포트 행 다음) — 같은 새 판을 다른 리포트가 지금 만들고 있으면 그것이 끝날 때까지 기다렸다가 그때의 판을
    #   읽는다(재검토 11-12 rr1 — 예전엔 둘째가 유일 제약에 걸렸다). 잠근 뒤 새로 읽는다(정체 맵의 옛 판 객체를 믿지 않는다).
    await lock_revision_names(db, [key])
    if supersedes:
        # ★순환을 막는다 — 막지 않으면 개정 줄을 따라가는 질의가 **영원히 돈다.** 앞 판 줄 잠금을 쥔 뒤에 본다 — 겹친 확정 둘이 서로의
        #   굳지 않은 선을 못 보고 고리를 굳혔다(F-11). 살아 있는 앞 판 선을 모두 따라간다(`_ancestors`)
        if key in await _ancestors(db, supersedes):
            return {"ok": False, "error": "cycle",
                    "detail": f"{supersedes!r} 의 앞줄에 이미 {key!r} 가 있습니다"}
    obj = (await db.execute(
        select(OntoObject).where(OntoObject.type_slug == TYPE_REVISION,
                                 OntoObject.key == key)
        .execution_options(populate_existing=True))).scalar_one_or_none()
    if source == "manual" and obj is not None and (obj.properties or {}).get("rev_source") != "manual":
        # ★기계 판에 사람이 확정한다 — 이 판은 이제 사람 판이다. 그 판에 얹혀 있던 **남의 옛 선**(누가 이었는지 안 적힌 선 — 운영
        #   main 의 기계 길이 이었다)이 그때부터 사람 선으로 읽히면(`_human_link` 의 옛 선 규칙) 아무도 확정한 적 없는 리포트에 ✓ 가
        #   뜨고 그 주인이 메타를 고쳐도 선이 안 옮는다(재검토 11-15 RF-B-1). 먼저 그 선들에 기계가 이었다고 적는다 — 접을 때와 같은
        #   규칙이다. 그 리포트 행은 위에서 함께 잠갔다. 그 뒤에 얹힌 것은 기다리지 않고 잠가 보고(판 이름을 쥐었다 —
        #   `lock_reports`), 누가 쥐고 있으면 아무것도 쓰지 않고 거절한다.
        late = [r for r in await _old_line_reports(db, key) if r not in locked and r != str(report.id)]
        try:
            await lock_reports(db, late)
        except ReportsBusy as exc:
            return {"ok": False, "error": "busy", "detail": f"{exc} — 확정하지 않았습니다. 잠시 뒤 다시 하십시오"}
        await _stamp_old_machine_lines(db, key)
    if marks:
        # 사람이 다시 잇는다 — 끊은 기록을 지운다(검사를 다 지난 뒤에 — 거절되면 기록이 남아야 한다). 같은 판의 기록을
        # 남겨 두면 아래 `_edge` 가 그 행을 되살리며 끊은 사람 · 때를 그대로 단 채 둔다.
        for m in marks:
            await db.delete(m)
        await db.flush()
    props: dict[str, Any] = {
        "task": task_key,
        "code": code,
        "phase": rev["phase"],
        "round": rev.get("round"),
        "rev_seq": rev_seq(rev["phase"], rev.get("round")),
        "rev_source": source,
        "status": "current",
    }
    if model_key:
        props["model"] = model_key
    if note:
        # 메모는 쓴 사람과 한 벌이다(`note_by`) — 보이는 사람은 그 사람 · 시스템 관리자다. 메모 없이 확정하면 아래 합치기가 옛 메모와 그
        # 쓴 사람을 그대로 둔다(예전엔 확정한 사람 `decided_by` 로 가려, 메모 없이 다시 확정한 남에게 앞 사람의 메모가 보였다 — F-09 검토)
        props["note"] = note
        props["note_by"] = decided_by or ""
    if source == "manual":
        props["decided_by"] = decided_by or ""
        props["decided_at"] = _now()

    if obj is None:
        # 지금 key 를 얻은 때(`keyed_at`) — 허브가 이 과제의 이름 바뀜을 처음 받은 때와 견준다(사용자 결정 12-04 「판이 만들어진 때로 가른다」)
        obj = OntoObject(type_slug=TYPE_REVISION, key=key,
                         label=f"{task_key} {code}", status="active",
                         properties=props, source=SOURCE_SELF, keyed_at=await keyed_now(db, task_key))
        db.add(obj)
    else:
        # ★**사람의 확정을 기계가 덮지 않는다.** 이미 사람이 정한 개정을 자동 경로가 다시
        #   지나가며 `rev_source` 를 기계 출처(`eng_meta` · `rule`)로 되돌리면, 사람이 고친 사실이 사라진다.
        was = (obj.properties or {}).get("rev_source")
        if was == "manual" and source != "manual":
            keep = {k: (obj.properties or {}).get(k)
                    for k in ("rev_source", "decided_by", "decided_at", "note", "note_by")}
            props.update({k: v for k, v in keep.items() if v is not None})
        obj.properties = {**(obj.properties or {}), **props}
        obj.label = f"{task_key} {code}"
        # 되살리는 판은 접힌 표지도 걷는다 — 합친 과제 옮기기가 접은 판(과제·개정 기능이 꺼진 박스에 합쳐진 과제명 그대로 들어온 리포트가
        # 글자 그대로 잇는다 — 켜져 있으면 그 이름은 합친 곳으로 풀린다, 12-03 F-12)이 살아 있는데
        # 「합쳐졌다」 고 말했다(재검토 11-14 F-12). 합친 과제 목록이 다시 세고 관리자가 다시 옮긴다
        if obj.deleted:
            # 걷힌 판(빈 기계 판 · 접힌 판)을 되살린다 — 지금 생긴 판이다(옛 행의 만든 때로 보면 그새 받은 이름 바뀜을 따라간다)
            obj.keyed_at = await keyed_now(db, task_key)
        obj.deleted, obj.merged_into = False, None
    await db.flush()

    await _edge(db, REL_OF, TYPE_REVISION, key, TYPE_TASK, task_key)
    if supersedes:
        # ★앞 판을 다시 확정하면(앞 판을 적는 것은 사람의 확정뿐이다 — PUT) 이 판의 다른 살아 있는 앞 판 선을 걷는다(`deleted` — 지우지
        #   않는다) — 정의가 many_to_one 이다(판 하나에 앞 판 하나). 예전엔 옛 선이 남아 한 판에 앞 판 선이 둘이 됐다(main 부터 — 사용자
        #   결정 12-03). 앞 판 줄 잠금을 쥐었다. 이미 둘인 옛 데이터는 순환 검사가 모두 따라가고(`_ancestors`) 개정 줄 · 접기는 나중 선을
        #   본다(`_prev_of`)
        for e in (await db.execute(select(OntoRelation).where(
                OntoRelation.relation == REL_SUPERSEDES, OntoRelation.src_type == TYPE_REVISION,
                OntoRelation.src_key == key, OntoRelation.dst_key != supersedes,
                OntoRelation.deleted.is_(False)))).scalars().all():
            e.deleted = True
        await _edge(db, REL_SUPERSEDES, TYPE_REVISION, key, TYPE_REVISION, supersedes)
    # ★리포트 하나에 개정 하나(앞 계획 §7 ③) — 다른 판으로 다시 확정하면 옛 선을 뗀다. 안 떼면 같은 리포트가 두 판에
    #   다 잡혀 판끼리 견준 숫자가 틀어진다(10-30 실측: dv1 → pv1 다시 확정 뒤 선 둘). **살아 있는 선만** 뗀다 — 끊은 기록
    #   (지운 표시를 단 선)은 위에서 사람이 이을 때만 지운다(R2). 마지막 선이 떠난 기계 판은 걷는다(`_retire_if_empty` — 12-03).
    left = sorted({old.dst_key for old in live if old.dst_key != key})
    for old in live:
        if old.dst_key != key:
            await db.delete(old)
    if left:
        await db.flush()
        for k in left:
            await _retire_if_empty(db, k)
    # 리포트는 우리 1급 표다 — 행을 만들지 않고 **선의 끝점**으로만 쓴다. 선에 **누가 이었나**를 적는다(`link_source` — manual 사람 ·
    # rule 이름이 정확 일치 규칙으로 허브 과제 하나에 풀렸다 · eng_meta 허브가 모르는 이름(기능이 꺼져 있던 때에는 어느 이름이든)을
    # 글자 그대로, 사람이면 `linked_by`) — 사람 판인지는 리포트마다 이것으로 가른다(판의 `rev_source` 는 판 하나에 하나라 여러
    # 리포트가 나눠 쓴다). 사람이 이은 선을 기계가 같은 판으로 다시 지나가면 사람 표시를 덮지 않는다.
    # ★여기서 **쓸 때** 찍는 표시다 — 이미 그 판에 있어 부르는 쪽이 쓰지 않고 지나간 선(`already`)은 옛 표시 그대로다. 판의
    # `rev_source` 는 그 판에 마지막으로 쓴 쪽의 값이다(사람 판은 기계가 덮지 않는다 — 재검토 11-14).
    stamp: dict[str, Any] = {"link_source": source, "linked_at": _now()}
    if source == "manual":
        stamp["linked_by"] = decided_by or ""
    row = (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.src_type == TYPE_REPORT,
        OntoRelation.src_key == str(report.id), OntoRelation.dst_type == TYPE_REVISION,
        OntoRelation.dst_key == key).execution_options(populate_existing=True))).scalar_one_or_none()
    if row is None:
        db.add(OntoRelation(relation=REL_MEASURED, src_type=TYPE_REPORT, src_key=str(report.id),
                            dst_type=TYPE_REVISION, dst_key=key, source=SOURCE_SELF, properties=stamp, deleted=False))
    elif row.deleted:
        row.deleted, row.properties = False, stamp
    elif source == "manual" or not _human_link(row.properties, key, await _manual_revisions(db, [key])):
        row.properties = {**(row.properties or {}), **stamp}
    await db.flush()

    return {"ok": True, "key": key, "rev_seq": props["rev_seq"],
            "task_unverified": unverified,
            "detail": ("과제 거울이 없어 확인하지 못했습니다 — 허브 수신이 켜지면 확인됩니다"
                       if unverified else "")}


_HUMAN_FIELDS = ("decided_by", "decided_at", "note", "note_by")


async def _retire_if_empty(db, key: str) -> bool:
    """마지막 리포트 선이 떠난 **기계** 판을 걷는다(`deleted` — 지우지 않는다 · 그 판의 `revision_of` 선도). 사용자 결정 12-03 — 스위치를
    껐다 켜면 꺼진 동안 글자 그대로 이은 판(「과제코드@판」 · 「별칭@판」)이 켠 뒤 자동 잇기가 선을 옮겨 빈 채 개정 줄 · 비교에 남았다.
    걷는 것은 사람 칸(`rev_source=manual` · 확정한 사람 · 메모)이 없고, 그 판을 가리키는 리포트 선(살아 있는 것 · 끊은 기록)이 없고, 앞 판
    선(어느 쪽이든 살아 있는 것)이 없을 때만이다. 그 판 이름을 기다리지 않고 쥐어 본다 — 누가 쥐고 있으면(그 판에 지금 잇는 중) 걷지 않는다.
    다시 이어지면 `set_revision` 이 판과 선을 되살린다. 걷었으면 참."""
    obj = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.key == key, OntoObject.source == SOURCE_SELF,
        OntoObject.deleted.is_(False)).execution_options(populate_existing=True))).scalar_one_or_none()
    if obj is None:
        return False
    props = obj.properties or {}
    if props.get("rev_source") == "manual" or any(props.get(k) for k in _HUMAN_FIELDS):
        return False
    try:
        await lock_revision_names(db, [key], wait=False)
    except ReportsBusy:
        return False
    lines = (await db.execute(select(OntoRelation.id).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.dst_type == TYPE_REVISION,
        OntoRelation.dst_key == key).limit(1))).first()
    chain = (await db.execute(select(OntoRelation.id).where(
        OntoRelation.relation == REL_SUPERSEDES, OntoRelation.deleted.is_(False),
        or_(and_(OntoRelation.src_type == TYPE_REVISION, OntoRelation.src_key == key),
            and_(OntoRelation.dst_type == TYPE_REVISION, OntoRelation.dst_key == key))).limit(1))).first()
    if lines is not None or chain is not None:
        return False
    obj.deleted = True
    for e in (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == REL_OF, OntoRelation.src_type == TYPE_REVISION, OntoRelation.src_key == key,
            OntoRelation.deleted.is_(False)))).scalars().all():
        e.deleted = True
    await db.flush()
    return True


async def link_from_eng_meta(db, report: ImpactReport) -> dict:
    """인제스트·PATCH 가 부르는 자동 경로. 수동 메타(`eng_meta`)의 과제 · 개정 코드로 **찾거나 만들고** 잇는다.

    ★판정은 자동 잇기(`auto_link_tasks`)와 **하나다**(사용자 결정 11-12 「허브에 있으면 판정을 따른다」) — 과제 이름을 같은 정확 일치
    규칙(`exact_matches` · `_pick`)으로 본다. 예전엔 이 길만 글자 그대로 이어서 두 기계 길이 같은 리포트를 다른 판에 놓았다(반입마다
    「과제코드@판」 헛 판 · 값이 같은 메타 저장이 rule 선을 되돌림 · 엇갈린 이름을 조용히 이음 — 재검토 11-12).
    「허브가 아는 이름」 은 **거울에 있는 과제를 가리키는 원천이 하나라도 있는** 이름이다(`exact_matches` 가 낸 것 가운데
    `alias_missing` 이 아닌 것 — 과제명 · 과제코드 · 옛 과제명 · 끝이 거울에 있는 우리 별칭 · 허브 별칭 · 이름(label)). 셋으로 가른다.
      허브가 알고 과제 **하나로** 풀린다(과제명 · 과제코드 · 옛 과제명 · 별칭) — 그 과제의 판에 `rule` 로 잇는다. 이미 그 판에만
        이어져 있으면 **아무것도 쓰지 않는다**(`already` — 선의 표시(`link_source` · `linked_at`)도 판도 다시 찍지 않는다).
      허브가 아는데 하나로 정해지지 않는다(여러 과제에 걸린다 · 이름(label)만 같다 · 거울의 과제와 맞는데 우리 별칭은 거울에 없는
        과제를 가리킨다 · 그만 쓴 과제 여럿) — **잇지 않는다**(`undecided`). 아무것도 쓰지 않는다 — 있던 기계 선도 옮기거나 떼지
        않는다. 그 선이 메타 글자와 다른 판이면 `mismatch` 가 말한다 — 메타 글자 그대로의 판이면 `mismatch` 는 비어 있고(글자가
        같으면 먼저 None 이다), 개정 보기의 `ambiguous` · `task_candidates` 와 미리 보기의 그 이름 줄만 그 리포트를 가리킨다(재검토
        11-14 — 예전 글은 조건 없이 「어긋남은 `mismatch` 가 말한다」 였다).
      허브가 **모른다**(거울의 과제를 가리키는 원천이 없다) — 예전처럼 수동 메타 **글자 그대로** `eng_meta` 로 잇는다. 허브 없는
        박스(dev)와 허브에 아직 없는 과제는 동작이 그대로다. ★끝이 거울에 없는 우리 별칭**만** 맞는 이름도 허브가 모르는 이름이다 —
        거울이 빈 박스에도 별칭은 생길 수 있어서(`confirm_alias` 는 끝이 거울에 있는지 보지 않는다) 그것을 엇갈림으로 세면 그 박스의
        반입 동작이 바뀐다. 자동 잇기 · 미리 보기는 그대로다 — 그 이름을 `alias_missing` 으로 보이고, 글자 그대로 이은 선을 옮기지
        않는다(별칭의 끝이 거울에 오면 그때 옮긴다).
    ★과제·개정 기능이 **꺼진** 박스(옵션으로 껐다 · 옵션이 비었거나 못 읽는 값이고 허브 설정이 없다 — `ontology_enabled`)는 거울로
    판정하지 않는다 — 어느 이름이든 셋째 길로 간다. 거울에 과제가 남아 있어도(운영 덤프로 되살린 dev · 받다가 끈 박스) 예전 그대로
    글자 그대로 `eng_meta` 로 잇는다(허브가 바꾼 옛 과제명만 지금 과제명으로 푼다 — 예전에도 그랬다). 판정을 따르면 그 결과(다른
    과제의 판에 `rule` 로 · 엇갈려 선 없음)를 보일 데가 없다 — 개정 보기 · 미리 보기는 409 이고 반입 뒤 잇기는 `skipped: off`
    다(재검토 11-14 「항목 2」 1 — 사용자 결정의 「허브 없는 박스(dev)는 동작이 그대로다」 를 기능 스위치로 읽었다, 조정 세션이 고른
    읽기). 나중에 켜면 받기 뒤 자동 잇기 · 일괄 적용이 하나로 풀리는 이름의 그 기계 선을 판정대로 옮긴다(하나로 정해지지 않는 이름은
    후보로 보이고 선은 그대로다).
    그래서 선의 `link_source` 는 — `rule` 은 이름이 정확 일치 규칙으로 허브 과제 하나에 풀려 이은 것(반입 · 메타 고침 · 받기 뒤 ·
    일괄 적용 · 끊은 기록을 지운 뒤), `eng_meta` 는 허브가 모르는 이름(기능이 꺼져 있던 때에는 어느 이름이든)을 글자 그대로 이은
    것이다. ★선을 **쓸 때** 찍는 표시다 — `already` 로 지나간 선은 옛 표시(`eng_meta` · `manual` · 없음)가 그대로라, 지금은 허브 과제
    하나로 풀리는 이름의 선이 `eng_meta` 일 수 있다(과제가 허브에 오기 전이나 기능이 꺼져 있던 때에 글자 그대로 이은 선). 한 판의
    리포트들이 서로 다른 표시를 가질 수 있고, 기계가 만든 판의 `rev_source` 는 그 판에 **마지막으로 쓴** 쪽의 것이다(재검토 11-14 —
    예전 글은 「판의 `rev_source` 도 같다」 였다).
    사람이 이미 정한 개정은 **건드리지 않는다**(`set_revision` 의 `kept_manual`). 사람이 끊은 리포트는 수동 메타를 고쳐도
    **다시 잇지 않는다** — `set_revision` 이 `unlinked` 로 거절하고, 메타 고침 자체는 그대로 저장된다(11-11). 허브가 합쳤거나 옮긴 과제의
    판에 이미 이어진 리포트도 옮기지 않는다(`kept_merged` — 자동 잇기와 같은 판정, 12-03).
    """
    from app.shared.features import ontology_enabled

    task = report_free_task(report)
    code = str(((report.eng_meta or {}).get("dev_revision") or {}).get("code") or "").strip()
    if not task or not code:
        return {"ok": False, "error": "nothing_to_link",
                "detail": "eng_meta 에 과제와 dev_revision.code 가 둘 다 있어야 합니다"}
    # 과제·개정 기능이 꺼진 박스는 거울로 판정하지 않는다 — 거울에 과제가 남아 있어도 아래 「허브가 모르는 이름」 길로 예전 그대로
    # 잇는다(재검토 11-14 「항목 2」 1 — 판정한 결과를 보일 화면이 그 박스에는 없다).
    # ★판정(거울 · 별칭 읽기)은 리포트 행 잠금보다 먼저다 — 받기의 층 1 쓰기 · 별칭 붙이기 · 떼기는 리포트 행 · 판 이름을 잠그지 않아, 그
    #   틈에 바뀐 거울을 이번 잇기가 옛 판정으로 쓸 수 있다. 받아들인다(사용자 결정 12-03 P2 — 일부러 멈춰야 보인다). 이름 바뀜 · 그만 씀은
    #   받기 뒤 자동 잇기 회차가 바뀐 거울로 다시 판정해 고치고, 「엇갈리게 됨」 · 「별칭을 뗌」 은 있던 선을 그대로 두는 규칙대로 남는다.
    found = await exact_matches(db, task) if ontology_enabled() else []
    if all(how == "alias_missing" for _, how in found):
        # 허브가 모르는 이름(맞는 데가 아예 없거나, 끝이 거울에 없는 우리 별칭만 맞는다)이거나 기능이 꺼져 있다 — 예전 그대로 글자
        # 그대로 잇는다. key 가 달라지는 것은 허브가 바꾼 옛 과제명뿐이다(지금 것으로 — 안 풀면 옛 key 로 개정이 새로 생겨 같은 판이
        # 둘이 된다, 층 2). 켜져 있으면 바뀐 과제가 거울에 살아 있을 때 위 판정이 먼저 그 과제로 풀어, 여기는 살아 있지 않을 때만 온다.
        task = await current_key(db, TYPE_TASK, task)
        return await set_revision(db, report, task_key=task, code=code, source="eng_meta")
    key, _how = _pick(found)
    if not key:
        return {"ok": False, "error": "undecided",
                "detail": f"수동 메타의 과제 {task!r} 는 허브 과제와 맞는 데가 있지만 하나로 정해지지 않습니다(여러 과제에 걸립니다 · "
                          "이름(label)만 같습니다 · 허브 과제와 맞는데 사람이 붙인 별칭은 거울에 없는 과제를 가리킵니다) — 잇지 않았습니다(있던 "
                          "선은 그대로 둡니다). 과제 잇기 미리 보기가 이 이름을 후보로 보입니다 — 사람이 고릅니다. 후보가 없으면(그만 쓴 "
                          "과제만 맞습니다) 못 붙임으로 보이고 고를 것이 없습니다 — 리포트의 개정 확정(손)으로 이으십시오"}
    target = revision_key(key, code)
    # 리포트 행을 먼저 잠그고 그 뒤에 선을 읽는다(다른 모든 길과 같은 차례 — `lock_reports`). 이미 그 판에만 이어져 있으면 쓰지
    # 않는다 — 「이미 바르게 이은 선은 그대로 둔다」(자동 잇기의 `already` 와 같은 판정 · 같은 차례: 사람 선인지 보기 전에 가른다).
    await lock_reports(db, [report.id])
    if await unlink_rows(db, report.id):
        # 끊은 기록이 있으면 그 기록이 이긴다 — 선이 살아 있어도(손으로 만든 꼴) 「이미 이어져 있다」 로 지나가지 않는다(사용자 결정 12-03 —
        # 자동 잇기의 `skipped_unlinked` 와 같은 판정 · 예전엔 이 길만 `already` 였다). 거절 글은 `set_revision` 의 것과 같다
        return {"ok": False, "error": "unlinked",
                "detail": "사람이 이 리포트의 개정 연결을 끊었습니다 — 기계는 다시 잇지 않습니다"
                          "(손으로 다시 잇거나 끊은 기록을 지우면 다시 잇습니다)"}
    live = set((await db.execute(select(OntoRelation.dst_key).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.src_type == TYPE_REPORT,
        OntoRelation.src_key == str(report.id), OntoRelation.deleted.is_(False)))).scalars().all())
    if live == {target} and not await _dead_revisions(db, [target]):
        return {"ok": True, "key": target, "already": True}
    if await _revisions_of_merged_tasks(db, live - {target}):
        # 이미 합쳐진(다른 타입으로 옮겨진) 과제의 판에 이어진 리포트는 옮기지 않는다 — 이름이 합친 곳으로 풀려도(별칭 · 합친 과제의 제 이름)
        # 그것은 새로 잇는 리포트에만 쓴다(사용자 결정 12-03 「이미 이어진 것은 옮기지 않는다」 · F-12 — 자동 잇기의 `kept_merged` 와 같은
        # 판정). 메타를 다시 저장해도 그 자리에 남고 관리자가 「합친 과제 옮기기」 로 옮긴다
        return {"ok": False, "error": "kept_merged",
                "detail": "이 리포트가 이어진 판의 과제를 허브가 합쳤거나 옮겼습니다 — 기계는 옮기지 않습니다(관리자가 합친 과제 옮기기로 "
                          "옮기거나 사람이 다시 확정합니다)"}
    return await set_revision(db, report, task_key=key, code=code, source=SOURCE_RULE)


async def _dead_revisions(db, keys) -> set[str]:
    """이 판 key 가운데 우리 판 객체가 없거나 지워진 것 — 그 판에 선이 살아 있어도 「이미 이어져 있다」 가 아니다(쓰는 길이 판 객체를
    되살린다 — `set_revision`). 예전엔 `already` 로 지나가 지워진 판 객체가 남았다(기계 잇기 둘 P1)."""
    keys = sorted(set(keys))
    if not keys:
        return set()
    alive = set((await db.execute(select(OntoObject.key).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF, OntoObject.deleted.is_(False),
        OntoObject.key.in_(keys)))).scalars())
    return set(keys) - alive


# ── 어긋남 ─────────────────────────────────────────────────────────────────

async def mismatch(db, report: ImpactReport) -> dict | None:
    """`eng_meta`(과제명이 없으면 리포트에 박힌 이름 — 잇는 쪽과 같다)와 이어진 개정이 다르면 그 사실을 돌려준다(없으면 `None`).

    ★**관계가 정본**이다. 그러나 조용히 맞추지 않는다 — 맞추면 사람이 넣은 값과 저장된
    값이 달라지고 그 차이는 아무 데도 안 뜬다. 화면이 보여 주고 사람이 고른다.
    「다르다」 는 글자가 아니라 **판정**으로 가른다(11-12) — 수동 메타의 이름(과제코드 · 별칭)이 기계 잇기와 같은 규칙으로 풀리는
    과제의 그 판에 이어져 있으면 어긋남이 아니다. 허브가 이름을 바꿨거나 합친 사실(`renamed` · `merged`)은 그보다 먼저 말한다.
    """
    edge = (await db.execute(
        select(OntoRelation).where(OntoRelation.relation == REL_MEASURED,
                                   OntoRelation.src_type == TYPE_REPORT,
                                   OntoRelation.src_key == str(report.id),
                                   OntoRelation.deleted.is_(False)))).scalars().first()
    if edge is None:
        return None
    linked = edge.dst_key
    em = report.eng_meta or {}
    # 과제명은 잇는 쪽과 같은 것으로 — 수동 메타가 먼저, 없으면 리포트에 박힌 이름(`report_free_task`). 예전엔 수동 메타만 읽어 박힌 이름으로
    # 이은 리포트에 「수동 메타가 비었다」 고 말했다(기계 잇기 둘 P5)
    task = report_free_task(report)
    code = str((em.get("dev_revision") or {}).get("code") or "").strip()
    if not task or not code:
        return {"kind": "eng_meta_missing", "linked": linked,
                "said": "이어진 개정은 있는데 수동 메타가 비었습니다"}
    expected = revision_key(task, code)
    if expected == linked:
        return None
    # ★수동 메타는 고치지 않는다(DataHub 칸이 거기 물려 있다). 허브가 과제명을 바꿨거나 합쳤고 이어진 개정이
    #   그리로 옮겨졌으면 「다르다」 가 아니라 그 사실을 말한다 — 둘 다 잘못이 아니고, 수동 메타가 옛 이름일 뿐이다.
    now = await current_key(db, TYPE_TASK, task)
    if now != task and revision_key(now, code) == linked:
        return {"kind": "renamed", "linked": linked, "eng_meta": expected,
                "said": f"수동 메타의 과제 {task!r} 는 허브에서 {now!r} 로 바뀌었습니다 — 이어진 개정은 옮겼습니다(수동 메타는 그대로 둡니다)"}
    st = await task_state(db, task)
    if st["state"] == "merged" and revision_key(st["into"], code) == linked:
        return {"kind": "merged", "linked": linked, "eng_meta": expected,
                "said": f"수동 메타의 과제 {task!r} 는 허브에서 {st['into']!r} 로 합쳐졌습니다 — 이어진 개정은 옮겼습니다(수동 메타는 그대로 둡니다)"}
    # 수동 메타의 이름이 과제코드 · 별칭이고, 기계 잇기와 같은 판정(`exact_matches` · `_pick`)으로 풀리는 과제의 그 판에 이어져 있다 —
    # 글자는 달라도 어긋남이 아니다(11-12 — 예전엔 글자만 견줘 바르게 이은 선에 「다르다」 경고가 떴다). 이름이 엇갈리면(하나로 안
    # 풀리면) 여기서 걸리지 않아 아래 「다르다」 로 말한다 — 사람이 고른다.
    key, _how = _pick(await exact_matches(db, task))
    if key and revision_key(key, code) == linked:
        return None
    return {"kind": "differs", "linked": linked, "eng_meta": expected,
            "said": "수동 메타와 이어진 개정이 다릅니다 — 관계가 정본입니다"}


async def linked_revision(db, report: ImpactReport) -> dict | None:
    """이 리포트에 이어진 개정(없으면 `None`) — 그 개정이 가리키는 과제와 함께."""
    edge = (await db.execute(
        select(OntoRelation).where(OntoRelation.relation == REL_MEASURED,
                                   OntoRelation.src_type == TYPE_REPORT,
                                   OntoRelation.src_key == str(report.id),
                                   OntoRelation.deleted.is_(False)))).scalars().first()
    if edge is None:
        return None
    rev = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.key == edge.dst_key))).scalar_one_or_none()
    props = (rev.properties or {}) if rev is not None else {}
    # 이 리포트의 선을 누가 이었나(manual 사람 · rule 이름이 허브 과제 하나로 풀렸다 · eng_meta 허브가 모르는 이름(기능이 꺼져 있던
    # 때에는 어느 이름이든)을 글자 그대로). 판의 rev_source 와 다르다(판은 나눠 쓴다). ★누가 이었는지 적지 않던 때의 옛 선은 그 판이
    # 사람 판이면 manual 로 답한다 — 서버가 그 선을 사람 선으로 지키는 판정(`_human_link`)을 그대로 쓴다(재검토 11-14 F-15 — 화면의 ✓
    # 가 이 값을 본다. 예전엔 null 이라 손으로 확정한 옛 리포트에서 ✓ 가 사라졌는데 기계는 그 선을 옮기지 못했다). 기계 판의 옛 선은
    # 적힌 것이 없어 null 이다. 기계 판이 사람 판이 될 때(손 확정 · 접기) 그 판의 옛 선에는 `eng_meta` 를 적어 둔다 — 남이 확정했다고
    # 이 값이 manual 로 바뀌지 않는다(재검토 11-15 RF-B-1).
    # 선을 **쓸 때** 찍힌 값이다 — `already` 로 지나간 선은 옛 값 그대로다(`set_revision` 의 주석 — 재검토 11-14)
    src = (edge.properties or {}).get("link_source")
    if not src and _human_link(edge.properties, edge.dst_key,
                               {edge.dst_key} if props.get("rev_source") == "manual" else set()):
        src = "manual"
    return {"key": edge.dst_key, "task": str(props.get("task") or edge.dst_key.rsplit("@", 1)[0]),
            "code": props.get("code") or edge.dst_key.rsplit("@", 1)[-1], "source": src}


# ── 개정 줄 ────────────────────────────────────────────────────────────────

async def history(db, task_key: str, *, scope=None) -> list[dict]:
    """한 과제의 개정 줄 — `rev_seq` 순으로, 각 판에 달린 리포트와 함께.

    개정 자체는 전사 공용 축이라 다 보인다. ★그 안의 **리포트**는 `scope`(리포트 검색과 같은 술어 — 소유 · 같은 소속)로
    거른다 — 읽지 못하는 리포트의 id 가 새지 않게(사용자 결정 11-11). 비우면 전부(시스템 관리자).
    """
    revs = (await db.execute(
        select(OntoObject).where(OntoObject.type_slug == TYPE_REVISION,
                                 OntoObject.deleted.is_(False)))).scalars().all()
    mine = [r for r in revs if str((r.properties or {}).get("task") or "") == task_key]
    if not mine:
        return []
    keys = [r.key for r in mine]
    edges = (await db.execute(
        select(OntoRelation).where(OntoRelation.relation == REL_MEASURED,
                                   OntoRelation.dst_type == TYPE_REVISION,
                                   OntoRelation.dst_key.in_(keys),
                                   OntoRelation.deleted.is_(False)))).scalars().all()
    if scope is not None and edges:
        seen = await visible_reports(db, [e.src_key for e in edges], scope)
        edges = [e for e in edges if e.src_key in seen]
    by_rev: dict[str, list[str]] = {}
    for e in edges:
        by_rev.setdefault(e.dst_key, []).append(e.src_key)
    # 한 판에 앞 판 선이 둘이면 나중에 만든 선(id 가 큰 것)을 보인다 — 순환 검사 · 접기가 읽는 선과 같다(`_prev_of`). 출발 타입도 본다 —
    # supersedes 는 StepForge 와 같은 정의라(D11) 허브에서 받은 CAD 개정(cad_revision)의 선이 같은 관계 이름으로 올 수 있다
    sups = (await db.execute(
        select(OntoRelation).where(OntoRelation.relation == REL_SUPERSEDES,
                                   OntoRelation.src_type == TYPE_REVISION,
                                   OntoRelation.src_key.in_(keys),
                                   OntoRelation.deleted.is_(False))
        .order_by(OntoRelation.id))).scalars().all()
    prev = {e.src_key: e.dst_key for e in sups}

    out = []
    for r in sorted(mine, key=lambda x: ((x.properties or {}).get("rev_seq") or 0, x.key)):
        p = r.properties or {}
        out.append({
            "key": r.key, "code": p.get("code"), "phase": p.get("phase"),
            "round": p.get("round"), "rev_seq": p.get("rev_seq"),
            "rev_source": p.get("rev_source"), "status": p.get("status"),
            "decided_by": p.get("decided_by"), "decided_at": p.get("decided_at"),
            "model": p.get("model"), "supersedes": prev.get(r.key),
            "reports": sorted(by_rev.get(r.key, [])),
        })
    return out


# ── 과거 붙이기 (S4) ───────────────────────────────────────────────────────
# 과거 리포트의 과제는 **자유 문자열**이다. 정본은 허브의 `plm_task.key` 다. 둘을 잇는 일이
# 남는데 ★**짐작으로 붙이지 않는다** — 틀려도 그럴듯하고, 그럴듯한 오류는 몇 달 뒤 결과를
# 비교할 때 발견된다. 그래서 계획을 먼저 내고(쓰지 않는다) 사람이 고른 것만 적용한다
# (SP 의 계획 → 확인 → 적용 꼴).

_STRIP = str.maketrans("", "", " \t-_./()[]")


def normalize(text: str) -> str:
    """비교용으로만 쓰는 정규화 — 대소문자·공백·구분기호를 지운다.

    ⚠**저장에는 쓰지 않는다.** 정규화한 값을 저장하면 원문이 사라지고, 원문이 사라지면
    "무엇을 보고 붙였나" 를 되짚을 수 없다.
    """
    return (text or "").strip().lower().translate(_STRIP)


async def resolve_task(db, free: str) -> tuple[str, str]:
    """자유 문자열 → (과제 key, 어떻게). 못 풀면 `("", "")`.

    **짐작이 없는 길만** 여기서 푼다(`exact_matches`) —
      `exact`        과제명(plm_task.key)과 글자 그대로 같다
      `task_code`    과제코드(`properties.task_code`)와 글자 그대로 같다
      `previous_key` 허브가 바꾼 옛 과제명이다(`onto_previous_keys` — 같은 과제다)
      `alias`        사람이 이 플랫폼에서 이미 붙인 기록이 있다
      `hub_alias`    허브 행의 별칭(`properties.aliases`)과 글자 그대로 같다
    ★원천이 **모두 같은 과제 하나**를 가리킬 때만 푼다(검토 반영 11-11). 둘이 엇갈리면(사람이 붙인 별칭과 나중에 온 같은 글자의
      허브 과제 — R8), 과제코드 · 허브 별칭이 두 과제에 걸리면(R6), 이름(label)이 글자 그대로 같은 다른 과제가 있으면 풀지 않고
      **후보**로 낸다(`candidates_for`) — 사람이 고른다. 예전엔 원천 차례로 먼저 걸린 것이 조용히 이겼다. 그만 쓴 과제는 살아 있는
      과제가 하나도 안 맞을 때만 센다(사용자 결정 11-12 「살아 있는 객체가 정한다」 — `exact_matches`).
    ⚠ key 는 **과제명**이다(rootdesign plm_task.key). 과제코드는 `properties.task_code` 에 있다 —
      보고서에는 과제코드가 적혀 오므로 그 경로가 없으면 과제코드로는 영영 안 풀린다(KR-01, 2026-10-27).
    정규화해서 같아 보이는 것은 **여기서 풀지 않는다**(후보일 뿐이다 — `task_candidates`).
    """
    return _pick(await exact_matches(db, free))


# 글자 그대로 맞은 원천 → 후보에 보일 근거
_EXACT_WHY = {"exact": "과제명이 글자 그대로 같습니다", "task_code": "과제코드가 글자 그대로 같습니다",
              "previous_key": "허브가 바꾼 옛 과제명입니다", "alias": "사람이 붙인 별칭이 가리킵니다",
              "hub_alias": "허브 별칭이 글자 그대로 같습니다", "label": "이름(label)이 글자 그대로 같습니다",
              "alias_missing": "사람이 붙인 별칭이 거울에 없는 과제를 가리킵니다"}


async def exact_matches(db, free: str) -> list[tuple[str, str]]:
    """자유 문자열과 **글자 그대로** 맞는 과제 — `(과제 key, 원천)` 목록. 원천 차례(과제명 · 과제코드 · 옛 과제명 · 우리 별칭 ·
    허브 별칭 · 이름), 같은 원천 안에서는 key 차례라 실행마다 같다(R6b — 예전 과제코드 고름은 차례 없는 `.first()` 였다).
    `label` 은 이것만으로는 잇지 않는다 — 다른 원천과 엇갈리는지 볼 때만 쓴다(정확 일치의 원천이 아니었다).
    ★살아 있는 과제가 정한다(사용자 결정 11-12 — SRC-08 다리와 같은 규칙) — 그만 쓴(deprecated) 과제는 살아 있는 과제가 하나도 안
    맞을 때만 센다. 그만 쓴 과제는 살아 있는 과제의 일치를 막지 못한다(재검토 rr2b — 그만 쓴 과제의 이름이 다른 과제의 과제코드와
    같아 엇갈림이 됐다). 살아 있는 과제가 안 맞으면 그만 쓴 과제 하나는 예전처럼 잇고, 여럿이면 못 붙임이다(후보로도 내지 않는다).
    ★사람이 붙인 별칭의 끝은 따라간다 — 허브가 이름을 바꾼 **옛 과제명**이면 지금 이름의 과제(리포트의 이름을 풀 때와 같다. 재검토 11-14
    F-05 — 별칭 표는 다음 받기가 새 key 로 고쳐 쓴다), 허브가 **합친** 과제면 합친 곳(끝까지 — 사용자 결정 D10 ① 「합친 과제는 합친 곳으로
    따라간다」, 예전엔 `alias_missing` 이었다). 원천 이름은 그대로 `alias` 다. 우리 개정을 옮기는 것(합침은 알리고 사람이 옮긴다 — 10-30)과는
    다른 일이다 — 이 이름이 어느 과제를 말하는지만 푼다. 그래서 합친 곳을 따르는 것은 **아직 안 이은** 리포트를 이을 때뿐이다 — 그 이름의
    리포트가 이미 합쳐진 과제의 판에 이어져 있으면 자동 잇기는 옮기지 않는다(`auto_link_tasks` 의 `kept_merged` — 사용자 결정 12-03
    「이미 이어진 것은 옮기지 않는다」, 관리자가 합친 과제 옮기기로 옮긴다).
    ★허브가 합친 과제의 **제 이름**(과제명)도 합친 곳으로 따라간다(사용자 결정 12-03 F-12 — 별칭과 같다, 원천 이름은 `exact`). 예전엔
    지워진 이름이라 허브가 모르는 이름으로 보아 인제스트 때 잇기가 글자 그대로의 옛 판에 이었다. 이것도 **아직 안 이은** 리포트에만 쓴다.
    ★따라갈 곳이 없으면(허브에서 지워짐 · 받은 적 없음 · 다른 타입으로 옮김 · 합친 곳도 살아 있지 않음) `alias_missing` — 엇갈림이다. 다른
    원천이 한 과제로 맞아도 잇지 않는다. 그 끝은 **까닭과 함께 후보**로 보인다(`candidates_for` — 사용자 결정 D10 ①, 저절로 잇지 않는다.
    예전엔 고를 수 없다고 후보에서 뺐다). 그 별칭**만** 맞는 이름은 거울의 과제를 가리키는 원천이 없다 — 자동 잇기 · 미리 보기는 잇지 않고
    까닭(`alias_missing`)과 그 후보를 보이고, 인제스트 때 잇기(`link_from_eng_meta`)는 허브가 모르는 이름으로 보고 수동 메타 글자 그대로
    잇는다(SRC-08 다리와 같은 규칙).
    """
    free = (free or "").strip()
    if not free:
        return []
    live = (OntoObject.type_slug == TYPE_TASK, OntoObject.deleted.is_(False))
    out: list[tuple[str, str]] = [(k, "exact") for k in (await db.execute(
        select(OntoObject.key).where(*live, OntoObject.key == free))).scalars()]
    out += [(k, "task_code") for k in (await db.execute(select(OntoObject.key).where(
        *live, OntoObject.properties["task_code"].astext == free).order_by(OntoObject.key))).scalars()]
    if not out:
        # 허브가 **합친** 과제의 제 이름(과제명) — 합친 곳으로 따라간다(끝까지 · 사용자 결정 12-03 F-12, 별칭의 D10 ① 과 같다). 원천 이름은
        # 그대로 `exact` 다(별칭이 따라가도 `alias` 인 것과 같다). 새로 잇는 리포트에만 쓴다 — 이미 그 과제의 판에 이어진 리포트는 기계 잇기가
        # 옮기지 않는다(`kept_merged` — 관리자가 「합친 과제 옮기기」 로). 합친 곳이 살아 있지 않거나 안 보이는 행이면 따르지 않는다
        # 재는 자리는 합친 곳에서 시작한다 — 그 이름의 이름 바뀜(옛 key 재사용)을 거치지 않는다(사용자 결정 12-04 · 최종 검토 — 예전엔 제 이름의
        # 지금 key 에서 시작해 합쳐진 재사용 A 의 이름이 이름 바뀜 쪽 B 로 갔다)
        gone = await _hub_task(db, free)
        if gone is not None and gone.deleted and gone.merged_into and not gone.hidden:
            end, last = await _merge_end(db, gone.merged_into)
            if last is not None and not last.deleted:
                out.append((end, "exact"))
    now = await current_key(db, TYPE_TASK, free)
    if now != free and await task_exists(db, now):
        out.append((now, "previous_key"))
    al = (await db.execute(select(OntoAlias.key).where(
        OntoAlias.type_slug == TYPE_TASK, OntoAlias.alias == free))).scalar_one_or_none()
    if al is not None:
        # 별칭의 끝을 따라간다 — 허브가 바꾼 옛 과제명이면 지금 이름(F-05), 합쳐졌으면 합친 곳(끝까지 — 사용자 결정 D10 ①). 지워졌거나
        # 받은 적 없거나 다른 타입으로 옮겨졌으면 따라갈 곳이 없다 — `alias_missing`(잇지 않고 그 끝을 까닭과 함께 후보로 — `candidates_for`)
        end, row = await _merge_end(db, al)
        out.append((end, "alias") if row is not None and not row.deleted else (al, "alias_missing"))
    out += [(t.key, "hub_alias") for t in (await db.execute(select(OntoObject).where(
        *live, OntoObject.properties["aliases"].contains([free])).order_by(OntoObject.key))).scalars()
        if free in hub_aliases(t)]
    out += [(k, "label") for k in (await db.execute(select(OntoObject.key).where(
        *live, OntoObject.label == free).order_by(OntoObject.key))).scalars()]
    keys = sorted({k for k, _ in out})
    quiet = set((await db.execute(select(OntoObject.key).where(
        *live, OntoObject.status == "deprecated", OntoObject.key.in_(keys)))).scalars()) if keys else set()
    alive = [m for m in out if m[0] not in quiet]
    return alive if any(how != "alias_missing" for _, how in alive) else out


async def resolve_confirm_task(db, free: str) -> dict:
    """사람이 판을 확정할 때 적은 과제 이름 → `{"ok": True, "key", "how"}` 또는 `{"ok": False, "error": "task_unresolved", "detail",
    "candidates", "ambiguous"}`.

    포털 요청 R-09(사용자 결정 2026-11-25 「풀고, 안 풀리면 거절」) — 화면은 과제코드를 적으라 해 두고 확정은 글자 그대로 과제 열쇠
    (과제명)로 써서, 과제코드를 치면 허브 과제에 안 붙는 판이 생겼다. 자동 잇기와 같은 규칙(`exact_matches` · `_pick` — 과제명 ·
    과제코드 · 옛 과제명 · 별칭이 과제 하나로 모일 때만)으로 풀어 그 과제명을 쓰고, 없음 · 둘 이상(끝이 거울에 없는 별칭 포함)이면
    거절하고 후보를 낸다. 허브 거울에 과제가 하나도 없는 박스(코어 받기 꺼짐)는 풀 거울이 없으니 예전처럼 글자 그대로다(`verbatim`)
    — 그때 막으면 개정을 아예 못 붙인다(`set_revision` 머리의 규칙과 같은 까닭).
    """
    free = (free or "").strip()
    mirror = (await db.execute(select(OntoObject.key).where(
        OntoObject.type_slug == TYPE_TASK, OntoObject.source == SOURCE_HUB).limit(1))).first()
    if mirror is None:
        return {"ok": True, "key": free, "how": "verbatim"}
    found = await exact_matches(db, free)
    key, how = _pick(found)
    if key:
        return {"ok": True, "key": key, "how": how}
    cands, ambiguous = await candidates_for(db, free, found=found)
    why = "둘 이상의 과제에 걸립니다" if ambiguous or missing_alias(found) else "허브 과제에서 찾지 못했습니다"
    return {"ok": False, "error": "task_unresolved", "ambiguous": ambiguous, "candidates": cands[:5],
            "detail": f"{free!r} — {why}(과제명 · 과제코드 · 옛 과제명 · 별칭으로 풉니다). 후보에서 골라 다시 확정하십시오"}


def missing_alias(found: list[tuple[str, str]]) -> str | None:
    """끝이 거울에 없는 사람의 별칭이 가리키는 key — 있으면 엇갈림이라 그 이름을 허브 과제에 잇지 않는다(그 끝은 까닭과 함께 후보로 낸다
    — `candidates_for`, 사용자 결정 D10 ①. 예전엔 후보로도 안 냈다)."""
    return next((k for k, how in found if how == "alias_missing"), None)


def _pick(found: list[tuple[str, str]]) -> tuple[str, str]:
    """원천들이 과제 하나로 모이고 이름 · 끝이 없는 별칭이 아닌 원천이 하나라도 있으면 그것(원천 차례 첫째) — 아니면 못 푼 것."""
    linkers = [m for m in found if m[1] not in ("label", "alias_missing")]
    return linkers[0] if linkers and len({k for k, _ in found}) == 1 else ("", "")


async def candidates_for(db, free: str, *, found: list[tuple[str, str]] | None = None,
                         rows: list[OntoObject] | None = None) -> tuple[list[dict], bool]:
    """못 푼 자유 문자열의 후보와 근거 — `(후보, 엇갈림)`. 글자 그대로 맞은 원천(엇갈려서 못 푼 것)을 먼저, 그다음 정규화해서
    같아 보이는 것(`task_candidates`). 엇갈림(`ambiguous`)은 글자 그대로 맞은 과제가 둘 이상이라는 뜻이다 — 사람이 고른다."""
    if found is None:
        found = await exact_matches(db, free)
    if rows is None:
        rows = await _live_tasks(db)
    labels = {t.key: t.label for t in rows}
    quiet = {t.key for t in rows if t.status == "deprecated"}
    stray = missing_alias(found)
    out: list[dict] = []
    for k, how in found:
        if any(c["key"] == k for c in out):
            continue
        if how == "alias_missing":
            # 사람이 붙인 별칭의 끝 — 따라갈 곳이 없다(지움 · 받은 적 없음 · 옮김 · 합친 곳도 살아 있지 않음). 저절로 잇지 않고 까닭과 함께
            # 보인다(사용자 결정 D10 ① — 사람이 별칭을 고치거나 살아 있는 과제로 확정한다. 다리 후보와 같은 규칙). 까닭은 줄을 다 말한다 —
            # 그 끝이 합쳐졌으면 합친 곳과 그 처지(「'A' 는 'B' 로 합쳐졌고 'B' 는 허브에서 지워졌다」), 이름은 그 끝(A)의 것이다. 예전엔
            # 마지막 행(B)의 처지 · 이름만 실어 「'A' 는 허브에서 지워졌다」 에 B 의 이름이 붙었다(검토 rv_beta2)
            hops: list[str] = []
            _, row = await _merge_end(db, k, hops=hops)        # 바뀐 이름 · 합친 곳을 따라간 마지막 행 — 그 처지가 줄의 끝이다
            first = await _hub_task(db, await current_key(db, TYPE_TASK, k)) if hops else row
            out.append({"key": k, "label": first.label if first is not None else None, "rank": -1,
                        "why": f"사람이 붙인 별칭이 가리키는 과제 {k!r} 는 {dead_end_said(hops, hub_state(row))} — 저절로 잇지 "
                               "않습니다(별칭을 고치거나 살아 있는 과제로 확정하십시오)"})
            continue
        if k in quiet:
            continue        # 그만 쓴 과제는 후보로 내지 않는다(새로 고르는 목록 — 다리와 같다)
        why = _EXACT_WHY[how] + (f" — 사람이 붙인 별칭은 거울에 없는 과제 {stray!r} 를 가리킵니다" if stray else "")
        out.append({"key": k, "label": labels.get(k), "why": why, "rank": -1})
    seen = {c["key"] for c in out}
    out += [c for c in await task_candidates(db, free, rows=rows) if c["key"] not in seen]
    return out, len({k for k, _ in found}) > 1


def hub_aliases(obj: OntoObject) -> list[str]:
    """허브 행의 별칭 — SP 는 있으면 `properties.aliases` 에 배열로 준다(키트 10-21 §5.2). 모양이 어긋나면 없는 것으로 본다."""
    raw = (obj.properties or {}).get("aliases")
    return [str(a) for a in raw if str(a or "").strip()] if isinstance(raw, list) else []


async def _live_tasks(db) -> list[OntoObject]:
    return (await db.execute(
        select(OntoObject).where(OntoObject.type_slug == TYPE_TASK,
                                 OntoObject.deleted.is_(False)))).scalars().all()


async def task_candidates(db, free: str, *, limit: int = 5,
                          rows: list[OntoObject] | None = None) -> list[dict]:
    """붙일 만한 과제 **후보와 근거**. 고르지 않는다.

    근거를 함께 내는 것이 요점이다 — 근거 없는 후보 목록은 사람이 검증할 수 없고,
    검증할 수 없는 목록은 결국 맨 위를 누르게 된다.
    `rows` 는 이미 읽은 과제 행(계획이 문자열마다 과제 전부를 다시 읽지 않게 넘긴다). 비우면 여기서 읽는다.
    """
    free = (free or "").strip()
    if not free:
        return []
    norm = normalize(free)
    if rows is None:
        rows = await _live_tasks(db)
    out: list[dict] = []
    for t in rows:
        if t.status == "deprecated":
            continue        # 그만 씀 — 새로 고르는 목록에서만 숨긴다(사용자 결정 10-30). 이미 이은 것 · 검색에는 그대로 보인다
        # key 는 **과제명**, 과제코드는 properties.task_code 에 있다(KR-01). 둘 다 본다.
        code = normalize(str((t.properties or {}).get("task_code") or ""))
        if code and code == norm:
            out.append({"key": t.key, "label": t.label, "task_code": (t.properties or {}).get("task_code"),
                        "why": "과제코드가 구분기호만 다릅니다", "rank": 0})
        elif normalize(t.key) == norm:
            out.append({"key": t.key, "label": t.label, "why": "과제명이 구분기호만 다릅니다",
                        "rank": 1})
        elif normalize(t.label) == norm:
            out.append({"key": t.key, "label": t.label, "why": "이름(label)이 구분기호만 다릅니다",
                        "rank": 2})
        elif norm and any(normalize(a) == norm for a in hub_aliases(t)):
            out.append({"key": t.key, "label": t.label, "why": "허브 별칭이 구분기호만 다릅니다",
                        "rank": 2})
        elif norm and norm in normalize(t.label):
            out.append({"key": t.key, "label": t.label, "why": "이름(label)이 이 말을 품고 있습니다",
                        "rank": 3})
        elif norm and code and norm in code:
            out.append({"key": t.key, "label": t.label, "task_code": (t.properties or {}).get("task_code"),
                        "why": "과제코드가 이 말을 품고 있습니다", "rank": 4})
    out.sort(key=lambda c: (c["rank"], c["key"]))
    return out[:limit]


_BOUNDARY = r"(^|[\s\-_./()\[\]])"
_KIND_RANK = {"prefix": 0, "word": 1, "substring": 2}
_FIELD_RANK = {"task_name": 0, "task_code": 1, "alias": 2, "label": 3}


def match_kind(q: str, text: str) -> str | None:
    """`q` 가 `text` 에 어떻게 걸렸나 — `prefix`(앞부분) · `word`(낱말 경계) · `substring`(부분) · 안 걸리면 `None`."""
    ql, t = (q or "").lower(), (text or "").lower()
    if not ql or ql not in t:
        return None
    if t.startswith(ql):
        return "prefix"
    if re.search(_BOUNDARY + re.escape(ql), t):
        return "word"
    return "substring"


async def search_tasks(db, q: str = "", *, project: str = "", include_deleted: bool = False,
                       limit: int = 100) -> dict:
    """과제 검색 — 과제명(key) · 과제코드 · 별칭(허브 `properties.aliases` 와 우리 별칭 표) · 이름을 본다.

    ★**순위를 매긴 뒤 자른다**(KR-16 다시, 10-30) — key 순으로 먼저 자른 창 안에서만 순위를 매기면 짧은 질의의 앞부분
    일치가 창 밖으로 밀린다. 걸린 것을 전부 받아(과제는 수천 건 이하) 앞부분 · 낱말 경계 · 부분 순, 같은 꼴이면 과제명 ·
    과제코드 · 별칭 · 이름 순으로 놓는다. 행마다 `matched_by`(어느 칸) · `match_kind`(어떻게)를 단다. 별칭으로 걸렸으면
    `matched_alias` 에 그 별칭이 온다(KR-01 다시).
    """
    q = (q or "").strip()
    stmt = select(OntoObject).where(OntoObject.type_slug == TYPE_TASK)
    if not include_deleted:
        stmt = stmt.where(OntoObject.deleted.is_(False))
    if project:
        stmt = stmt.where(OntoObject.properties["project"].astext == project)
    if not q:
        rows = (await db.execute(stmt.order_by(OntoObject.key).limit(limit + 1))).scalars().all()
        return {"items": [_task_item(r) for r in rows[:limit]], "truncated": len(rows) > limit}
    like = f"%{q}%"
    ours: dict[str, list[str]] = {}
    for alias, key in (await db.execute(select(OntoAlias.alias, OntoAlias.key).where(
            OntoAlias.type_slug == TYPE_TASK, OntoAlias.alias.ilike(like)))).all():
        ours.setdefault(key, []).append(alias)
    # 허브 별칭은 배열의 글자(`->>`)로 먼저 거르고(넉넉한 거르개) 아래에서 원소마다 정확히 본다
    cond = (OntoObject.key.ilike(like) | OntoObject.label.ilike(like)
            | OntoObject.properties["task_code"].astext.ilike(like)
            | OntoObject.properties["aliases"].astext.ilike(like))
    if ours:
        cond = cond | OntoObject.key.in_(sorted(ours))
    hits = []
    for r in (await db.execute(stmt.where(cond))).scalars().all():
        fields = [("task_name", r.key or "", None), ("task_code", str((r.properties or {}).get("task_code") or ""), None),
                  *[("alias", a, "hub") for a in hub_aliases(r)], *[("alias", a, "dynaforge") for a in ours.get(r.key, [])],
                  ("label", r.label or "", None)]
        best = None
        for field, text, origin in fields:
            kind = match_kind(q, text)
            if kind and (best is None or (_KIND_RANK[kind], _FIELD_RANK[field]) < best[0]):
                best = ((_KIND_RANK[kind], _FIELD_RANK[field]), field, kind, text, origin)
        if best is not None:
            hits.append((best, r))
    hits.sort(key=lambda h: (h[0][0], h[1].key or ""))
    items = []
    for (_, field, kind, text, origin), r in hits[:limit]:
        item = {**_task_item(r), "matched_by": field, "match_kind": kind}
        if field == "alias":
            item.update(matched_alias=text, alias_source=origin)
        items.append(item)
    return {"items": items, "total": len(hits), "truncated": len(hits) > limit}


def _task_item(r: OntoObject) -> dict:
    return {"key": r.key, "label": r.label, "status": r.status, "deleted": r.deleted,
            "properties": r.properties or {}, "matched_by": None, "updated_at": r.updated_at}


def report_free_task(report: ImpactReport) -> str:
    """리포트가 말하는 과제 — 수동 메타가 먼저, 없으면 리포트에 박힌 이름.

    기계 잇기 둘(인제스트 · 메타 고침의 `link_from_eng_meta` · 자동 잇기의 계획)이 **이 하나**를 쓴다 — 두 벌이 되면 한쪽만 고쳐진다.
    """
    em = report.eng_meta or {}
    return str(em.get("project") or report.project_name or "").strip()


async def plan_task_links(db, *, limit: int | None = None, scope=None, count_kept: bool = False) -> dict:
    """★**계획이다 — 아무것도 쓰지 않는다.**

    자유 문자열별로 묶어서 「붙는 것」·「후보가 있는 것」·「못 붙인 것」 을 가른다.
    못 붙인 것을 **목록으로 돌려주는 것이 요점**이다 — 조용히 건너뛰면 "다 붙었다" 로 읽힌다.

    `scope` 는 볼 리포트를 좁히는 조건(`ImpactReport` 에 거는 WHERE)이다. 비우면 전부다. 일반 사용자에게는 라우트가
    리포트 검색과 같은 술어(소유 · 같은 소속)를 넘긴다 — 목록도 수도 그 사람이 읽을 수 있는 리포트만으로 센다(SRC-10).
    사람이 끊은 리포트(11-11)는 항목마다 `unlinked` 로, 수는 `counts.unlinked` 로 보인다 — 판정이 `links` 여도 적용 · 자동
    잇기가 건너뛴다.
    `count_kept` 를 주면(미리 보기 라우트) 이미 이어진 판에 그대로 둘 리포트 수 `counts.kept_merged` 도 센다 — 판정이 `links` 인데
    이어진 판의 과제를 허브가 합쳤거나 옮긴 리포트, 적용 · 자동 잇기가 내는 `kept_merged` 와 같은 판정(`_link_verdict`)이다. 자동
    잇기는 제 판정을 따로 하므로 이 셈을 건너뛴다.
    """
    # 칸 셋만 읽는다 — 리포트 행 통째(parts · findings · summary …)는 수천 건이면 수백 MB 이고, 받기마다 도는 자동 잇기
    # (SRC-09 — `auto_link_tasks`)가 이 길로 전부를 본다. 행은 `report_free_task` 가 읽는 칸(eng_meta · project_name)을 다 가졌다.
    stmt = select(ImpactReport.id, ImpactReport.eng_meta, ImpactReport.project_name)
    if scope is not None:
        stmt = stmt.where(scope)
    reps = (await db.execute(stmt)).all()
    groups: dict[str, list] = {}
    no_name: list[str] = []
    tasks: list[OntoObject] | None = None   # 후보를 볼 과제 행 — 못 푼 문자열이 처음 나올 때 한 번만 읽는다
    marks = await unlinked_reports(db)      # 사람이 끊은 리포트 — 기록은 적다(끊은 리포트 수만큼). 범위 안의 것만 아래에서 쓴다
    for r in reps:
        free = report_free_task(r)
        if not free:
            no_name.append(r.id)
            continue
        groups.setdefault(free, []).append(r)

    plan: list[dict] = []
    for free in sorted(groups):
        rows = groups[free]
        found = await exact_matches(db, free)
        key, how = _pick(found)
        codes = sorted({str((r.eng_meta or {}).get("dev_revision", {}).get("code") or "")
                        for r in rows} - {""})
        entry = {
            "free": free,
            "reports": sorted(r.id for r in rows),
            "n_reports": len(rows),
            "codes": codes,
            "task_key": key,
            "how": how or None,
            "unlinked": sorted(r.id for r in rows if r.id in marks),
        }
        if missing_alias(found):
            entry["alias_missing"] = missing_alias(found)    # 끝이 거울에 없는 사람의 별칭 — 그래서 잇지 않았다(떼고 다시 붙인다)
        if key:
            entry["verdict"] = "links"
        else:
            if tasks is None:
                tasks = await _live_tasks(db)
            cands, ambiguous = await candidates_for(db, free, found=found, rows=tasks)
            entry["candidates"] = cands
            entry["ambiguous"] = ambiguous      # 글자 그대로 맞은 과제가 둘 이상 — 잇지 않고 사람이 고른다(R8 · R6)
            entry["verdict"] = "proposal" if cands else "unmatched"
        plan.append(entry)
        if limit and len(plan) >= limit:
            break

    counts = {
        "reports": len(reps),
        "reports_without_a_name": len(no_name),
        "strings": len(groups),
        "links": sum(1 for e in plan if e["verdict"] == "links"),
        "proposal": sum(1 for e in plan if e["verdict"] == "proposal"),
        "unmatched": sum(1 for e in plan if e["verdict"] == "unmatched"),
        "unlinked": sum(1 for r in reps if r.id in marks),
    }
    if count_kept:
        target = {rid: e["task_key"] for e in plan if e["verdict"] == "links" for rid in e["reports"]}
        counts["kept_merged"] = sum(1 for rid, st in (await _link_state(db, sorted(target))).items()
                                    if _link_verdict(st.get("rename_side") or target[rid], st) == "kept_merged")
    # ★붙은 수만 말하지 않는다. 못 붙인 수와 **이름조차 없는 리포트 수**를 같이 말한다 —
    #   그것을 빼면 "다 붙었다" 가 거짓이 된다.
    return {"counts": counts, "plan": plan, "reports_without_a_name": sorted(no_name)}


async def confirm_alias(db, *, alias: str, key: str, by: str = "", note: str = "",
                        type_slug: str = TYPE_TASK) -> dict:
    """사람이 "이 문자열은 저 과제다" 를 적는다. **한 문자열은 한 과제만** 가리킨다."""
    alias, key = (alias or "").strip(), (key or "").strip()
    if not alias or not key:
        return {"ok": False, "error": "missing", "detail": "문자열과 식별자가 둘 다 필요합니다"}
    found = (await db.execute(
        select(OntoAlias).where(OntoAlias.type_slug == type_slug,
                                OntoAlias.alias == alias))).scalar_one_or_none()
    if found is not None and found.key != key:
        # 별칭 표는 허브가 바꾼 이름을 다음 반영 때 고쳐 쓴다 — 그 전이면 지금 이름으로 견준다. 같은 과제면 지금 고쳐 쓰고, 다른 과제면
        # 지금 이름을 댄다(예전엔 다음 반영까지 옛 key 를 대고 같은 과제로 붙이기도 거절했다 — 다음 판 목록 11-15)
        now = await current_key(db, type_slug, found.key)
        if now != key:
            # 조용히 갈아치우지 않는다 — 앞서 붙인 사람의 판단을 덮는 일이다.
            return {"ok": False, "error": "already_bound", "existing": now,
                    "detail": f"{alias!r} 는 이미 {now!r} 에 붙어 있습니다 — 먼저 떼야 합니다"}
        found.key = key
        # 지금 key 를 가리키게 된 때 — 붙인 때(confirmed_at)는 그대로. 과제 별칭은 판과 같은 규칙으로 이름 바뀜을 따라갈지 가른다(`keyed_now`)
        found.keyed_at = await (keyed_now(db, key) if type_slug == TYPE_TASK else _clock(db))
    if found is None:
        db.add(OntoAlias(type_slug=type_slug, alias=alias, key=key, source="manual",
                         confirmed_by=by or "", note=note or "",
                         keyed_at=await (keyed_now(db, key) if type_slug == TYPE_TASK else _clock(db))))
    else:
        found.confirmed_by = by or found.confirmed_by
        found.note = note or found.note
    await db.flush()
    return {"ok": True, "alias": alias, "key": key}


async def apply_task_links(db, *, only: list[str] | None = None) -> dict:
    """계획 중 **붙는 것만** 실제로 잇는다(후보·못 붙인 것은 건드리지 않는다) — 관리자 버튼(POST /ontology/task-links/apply).

    `only` 를 주면 그 자유 문자열만. ★받기 뒤 자동 잇기와 **같은 길 · 같은 기계 출처**(`rule`)로 잇는다(검토 반영 11-11 — 예전엔
    `manual` 이라 그새 끊은 기록을 지우고(R1) 주인이 확정한 판에서 옮기고(R4) 판에 관리자 이름을 찍었다). 버튼은 사람의 손이지만
    리포트마다 본 판단이 아니다 — 그래서 사람이 끊은 리포트는 건너뛰고(`skipped_unlinked`), 사람이 손으로 확정한 리포트는
    옮기지 않고(`kept_manual`), 판에 누가 정했다(`decided_by`)를 찍지 않는다. 결과는 자동 잇기와 같은 꼴에 고른 문자열 수(`strings`).
    받기 잠금 · 커밋은 부르는 쪽(라우트 — 그 잠금이 잡혀 있으면 409).
    """
    planned = await plan_task_links(db)
    picked = [e for e in planned["plan"] if e["verdict"] == "links" and (only is None or e["free"] in only)]
    got = await auto_link_tasks(db, report_ids=sorted({rid for e in picked for rid in e["reports"]}))
    got["strings"] = len(picked)
    return got


# ── 과거 붙이기 자동 (SRC-09) ──────────────────────────────────────────────
# 위 적용은 관리자 버튼이다. 받기(`plm_sync`) 뒤와 리포트 반입 뒤에는 「붙는 것」 만 **스스로** 잇는다 — 인제스트 때 잇기
# (`link_from_eng_meta`)도 같은 판정을 따르지만(11-12 — 예전엔 수동 메타 글자 그대로만 봤다) **그때의 거울**로 본 것이라, 뒤에 들어온
# 과제명 · 과제코드 · 별칭으로 늦게 풀리는 리포트가 남는다(허브가 모르던 이름은 글자 그대로의 판에 있다가 받기 뒤에 옮겨진다).
# 반입 뒤 잇기는 그래서 이름이 허브 과제 하나로 풀리면 대개 `already` 로 세기만 한다(허브가 모르는 이름은 글자 그대로 이어졌어도
# 후보 · 못 붙임으로 센다 — 재검토 11-14) — 응답 · 잡 경고에 실을 수(후보 · 못 붙임)를 내고, 인제스트 때 잇기가 깨졌을 때의 그물이다.

# 정확 일치 규칙으로 허브 과제 하나에 풀려 이은 선(`link_source`) · 기계가 만든 판(`rev_source`)의 출처 — 자동 잇기 · 일괄 적용과,
# 11-12 부터 인제스트 때 잇기 · 수동 메타 고침도 같은 값을 쓴다(코어와 잇기 뼈대 규칙 — 정확 일치만 `rule` 로 잇는다).
SOURCE_RULE = "rule"
_REFUSED_KEEP = 20          # 실행 기록에 남기는 거절 줄 상한 — 같은 결함이 수천 줄로 불어나지 않게


async def auto_link_tasks(db, *, report_ids: list[str] | None = None) -> dict:
    """계획 중 **붙는 것만** 스스로 잇는다(SRC-09). 후보 · 못 붙인 것은 **세기만** 한다 — 짐작으로 잇지 않는다.

    「붙는 것」 은 계획의 `links` 다 — 과제명 · 과제코드 · 옛 과제명 · 우리 별칭 · 하나뿐인 허브 별칭이 **글자 그대로** 같은 것
    (`resolve_task`). 리포트마다 여섯으로 가른다.
      `skipped_unlinked` ★사람이 이 리포트의 연결을 끊었다(끊은 기록) — 다시 잇지 않는다(11-11). 손으로 다시 잇거나 기록을
                        지우면 풀린다
      `linked`          이었다(새로 · 기계가 이은 다른 판에서 옮김) — `rev_source=rule`
      `already`         이미 그 판에 이어져 있다 — 쓰지 않는다(두 번째 실행은 아무것도 쓰지 않는다). 반입 뒤에는 대개 이것이다 —
                        인제스트 때 잇기(`link_from_eng_meta`)가 같은 판정으로 먼저 이었다(11-12)
      `kept_manual`     ★사람이 **이 리포트를** 손으로 확정해 두었다(선의 `link_source=manual`) — 옮기지 않는다. 리포트마다
                        가른다(남이 자기 리포트를 같은 판에 확정했다고 내 기계 선이 굳지 않는다 — 검토 R5). set_revision 도
                        기계 출처면 같은 까닭으로 거절한다
      `kept_merged`     ★이 리포트가 이어진 판의 과제를 허브가 **합쳤거나 다른 타입으로 옮겼다**(그 과제의 처지가 merged · moved —
                        `hub_state`) — 옮기지 않는다. 이름이 합친 곳(옮긴 뒤엔 같은 과제코드의 새 과제)으로 풀려도 그렇다(별칭의 끝이 합쳐진 과제면 `exact_matches` 가 합친 곳으로 푼다 — 그것은 아직
                        안 이은 리포트에만 쓴다. 사용자 결정 12-03 「이미 이어진 것은 옮기지 않는다」). 관리자가 「합친 과제 옮기기」 로
                        옮긴다(10-30 「알리고 사람이 옮긴다」 — 다른 타입으로 옮긴 과제는 사람이 그쪽 과제로 다시 확정한다, 11-30) —
                        관리 화면의 합친 과제 목록(`merged_tasks` — 옮긴 과제도 든다)이 그 판 · 리포트를 센다.
                        합쳐진 과제명 그대로 적힌 리포트도 같다 — 그 이름도 합친 곳으로 풀리지만(12-03 F-12) 옮기지 않는다
      `skipped_no_code` 과제는 풀렸는데 개정 코드가 없다 — 만들어 내지 않는다
    ★이름이 허브가 바꾼 옛 과제명이고 리포트의 기계 선이 지금 바뀐 이름의 판에 있으며 그 이름 바뀜을 처음 받기 전이나 옛 이름이 아직
    바뀐 이름으로 풀리던 동안(다시 쓴 옛 이름이 나타나기 전 · 안 보이거나 그만 쓰던 동안) 이었으면, 옛 이름을 바뀐 이름 쪽으로 푼다 — 다시
    쓴 옛 이름(또는 그 합친 곳)으로 되가져가지 않는다(사용자 결정 12-05 D4 · 12-09 D4 테두리 · `_link_state` 의 `rename_side`). 다시 쓴
    옛 이름이 또 바뀌어 짝이 다른 것을 가리켜도(A → D) 선이 있는 판의 과제(B)가 그 옛 이름을 옛 식별자로 지니고 그 선이 B 가 key 를 얻기
    전에 이어졌으면 B 쪽이다(사용자 결정 12-12 Q2 Z2 — 「key 를 얻은 때」 는 B 행의 `keyed_at` 이고 비면 받은 때라 깜박임 · 빈 칸 꼴에서는
    그 뒤에 이은 선도 B 쪽이다 · 12-13 D-3 「지금 꼴을 두고」). 사람 선은 원래대로다(kept_manual).
    `report_ids` 를 주면 그 리포트만(반입 뒤 — 반입은 과제 · 별칭을 바꾸지 않아 다른 리포트의 판정은 그대로다), 비우면 전부
    (받기 뒤 — 과제 · 별칭이 바뀌면 어느 리포트든 새로 풀릴 수 있고, 지난번에 못 이은 것도 다시 본다). 받기 잠금 · 커밋은
    부르는 쪽, 리포트 행 잠금은 여기서 — 쓸 리포트만 id 차례로 잠그고 잠근 뒤 상태를 다시 읽어 가른다(`lock_reports`).

    수의 단위 — `linked` · `already` · `kept_manual` · `kept_merged` · `skipped_no_code` · `skipped_unlinked` · `reports` ·
    `reports_without_a_name` 은 리포트, `candidates` · `unmatched` 는 자유 문자열이다(미리 보기 `counts` 의 `proposal` ·
    `unmatched` 와 같은 단위).
    """
    scope = None if report_ids is None else ImpactReport.id.in_(list(report_ids))
    # 계획(판정)은 잠그기 전에 읽는다 — 잠근 뒤 다시 보는 것은 리포트 쪽 상태(`_link_state`)뿐이고 거울 · 별칭은 다시 읽지 않는다. 그 틈의
    # 허브 바뀜은 다음 회차가 고친다(사용자 결정 12-03 P2 「받아들인다」 — `link_from_eng_meta` 의 같은 주석)
    planned = await plan_task_links(db, scope=scope)
    c = planned["counts"]
    out: dict[str, Any] = {"scope": "all" if report_ids is None else "reports", "reports": c["reports"],
                           "linked": 0, "already": 0, "kept_manual": 0, "kept_merged": 0, "skipped_no_code": 0,
                           "skipped_unlinked": 0,
                           "refused": [],
                           "candidates": c["proposal"], "unmatched": c["unmatched"],
                           "reports_without_a_name": c["reports_without_a_name"]}
    target = {rid: e["task_key"] for e in planned["plan"] if e["verdict"] == "links" for rid in e["reports"]}
    free_of = {rid: e["free"] for e in planned["plan"] if e["verdict"] == "links" for rid in e["reports"]}
    if not target:
        return out

    def aim(rid: str, s: dict) -> str:
        # 이름 바뀜을 처음 받기 전이나 옛 이름이 아직 바뀐 이름으로 풀리던 동안 이어진 기계 선이면 옛 이름을 이름 바뀜 쪽으로 푼다 — 반영 ①
        # 이 원래 판째 옮긴 리포트도, 그 동안 자동 잇기가 바뀐 이름에 이은 리포트도 다시 쓴 옛 이름(또는 그 합친 곳)으로 되가져가지 않는다
        # (사용자 결정 12-05 D4 · 12-09 D4 테두리 · 적대 검토 a1). 예전엔 재사용이 나타나면 다음 자동 잇기가 가져갔다
        return s.get("rename_side") or target[rid]

    def decide(rid: str, s: dict) -> str:
        return _link_verdict(aim(rid, s), s)

    pending = []
    for rid, s in (await _link_state(db, sorted(target))).items():
        d = decide(rid, s)
        if d == "write":
            pending.append(rid)
        else:
            out[d] += 1
    if not pending:
        return out
    # ★쓸 리포트 행만 id 차례로 먼저 잠그고(다른 모든 길과 같은 차례) **다시 읽는다** — 계획을 읽은 뒤 사람이 끊었거나 손으로
    #   확정했거나 수동 메타를 고쳤으면 그것이 이긴다(검토 R1 · R2 · R11). 잠근 행은 이 트랜잭션이 끝날 때 풀린다.
    await lock_reports(db, pending)
    for rid, s in (await _link_state(db, pending)).items():
        if s["free"] != free_of[rid]:               # 그새 수동 메타가 바뀌었다(또는 리포트가 지워졌다) — 다음 잇기가 본다
            if len(out["refused"]) < _REFUSED_KEEP:
                out["refused"].append({"report": rid, "why": "changed"})
            continue
        d = decide(rid, s)
        if d != "write":
            out[d] += 1
            continue
        rep = await db.get(ImpactReport, rid)
        if rep is None:
            continue
        # 리포트마다 저장점 — 한 리포트의 쓰기가 DB 에서 깨져도(긴 key · 교착 …) 그 리포트만 되감고 거절 줄에 적는다. 예전엔 회차 전체가
        # 되감겨 다음 받기까지 아무 리포트도 안 이어졌다(재검토 11-14 F-07)
        try:
            async with db.begin_nested():
                got = await set_revision(db, rep, task_key=aim(rid, s), code=s["code"], source=SOURCE_RULE)
        except DBAPIError as exc:
            logger.exception("자동 잇기 — report %s 를 잇다 깨졌다(그 리포트만 되감았다)", rid)
            if len(out["refused"]) < _REFUSED_KEEP:
                out["refused"].append({"report": rid, "why": short_error(exc)})
            continue
        if got.get("ok"):
            out["linked"] += 1
        elif got.get("error") == "unlinked":       # set_revision 이 잠근 뒤 다시 본 끊은 기록 — 여기까지 올 일은 없다
            out["skipped_unlinked"] += 1
        elif got.get("error") == "kept_manual":
            out["kept_manual"] += 1
        elif len(out["refused"]) < _REFUSED_KEEP:
            out["refused"].append({"report": rid, "why": got.get("error")})
    return out


def _link_verdict(task_key: str, s: dict) -> str:
    """자동 잇기가 리포트 하나를 어떻게 가르나 — `task_key` 는 이름이 풀린 과제, `s` 는 `_link_state` 의 한 줄. 쓸 것이면 `write`,
    아니면 그 수의 이름(`auto_link_tasks` 머리글). 미리 보기의 `counts.kept_merged` 도 이 판정으로 센다 — 두 벌로 두면 갈린다."""
    if s["marked"]:
        return "skipped_unlinked"
    if not s["code"]:
        return "skipped_no_code"
    key = revision_key(task_key, s["code"])
    if s["live"] == {key} and key not in s["dead"]:
        return "already"
    if s["human"] - {key}:
        return "kept_manual"
    if s["merged"] - {key}:
        return "kept_merged"        # 이어진 판의 과제를 허브가 합쳤거나 옮겼다 — 관리자가 옮긴다(사용자 결정 12-03 · 11-30)
    return "write"


async def _link_state(db, ids: list[str]) -> dict[str, dict]:
    """리포트들의 **지금** 선 상태 — `{"free", "code", "live", "marked", "human", "merged", "dead"}`. 잠그기 전에 고를 때와 잠근 뒤
    다시 볼 때 같은 함수를 쓴다(잠그기 전에 본 것으로 쓰지 않는다). `human` 은 사람이 정한 판으로 이어진 선의 판 key 들, `merged` 는
    허브가 합쳤거나 다른 타입으로 옮긴 과제의 판으로 이어진 선의 판 key 들(`_revisions_of_merged_tasks`), `dead` 는 선은 살아 있는데 우리
    판 객체가 없거나 지워진 판 key 들이다(`_dead_revisions`). `rename_side` — 리포트의 이름(옛 과제명)에 이름 바뀜이 있고 이 리포트의 기계
    선이 지금 바뀐 이름의 판에 있으며, 그 선을 이은 때(`linked_at`)가 이름 바뀜을 처음 받은 때보다 앞이거나 **그 옛 이름을 다시 쓴 행이 그
    이름을 가리기 시작한 때**(거울 허브 행의 `keyed_at` — 층 1 이 찍는다 · 비었으면 받은 때 `synced_at`)보다 앞이면 그 바뀐 이름(사용자 결정
    12-05 D4 · 12-09 D4 테두리 — 옛 이름이 아직 B 로 풀리던 동안 이은 것도 B 쪽, 판 · 별칭의 읽기 ⓑ 와 한 규칙. 반영이 옮긴 것도, 그
    동안 자동 잇기가 이은 것도 다시 쓴 옛 이름으로 되가져가지 않는다). ★짝이 다른 것을 가리켜도(다시 쓴 A 가 또 D 로 바뀌어 짝 장부의
    A → B 를 A → D 가 덮었다) 기계 선이 있는 판의 과제(B)의 허브 행이 리포트의 이름(A)을 옛 식별자로 지니고 그 선을 이은 때가 B 가 지금
    key 를 얻은 때(그 행의 `keyed_at` — 비었으면 받은 때)보다 앞이면 B 쪽이다(사용자 결정 12-12 Q2 Z2 — 반영이 옮긴 원래 A 의 리포트를 D 로
    되가져가지 않는다. 이름 바뀜을 받은 뒤 「A」 가 B 로 풀리던 동안 이은 선은 B 가 key 를 얻은 뒤라 못 가른다 — 짝을 따른다).
    「B 가 지금 key 를 얻은 때」 는 그 행의 `keyed_at`(그 key 를 가리기 시작한 때)이라 B 가 그만 씀 · 안 보임에서 돌아오면 다시 찍히고,
    비었으면(0034 앞에 받은 행) 받은 때(`synced_at`)라 B 를 다시 받을 때마다 늦어진다 — 그 꼴(빈 칸 · 깜박임 둘 · 빈 칸에 사람이 리포트
    이름을 그 옛 이름으로 고친 꼴)에서는 key 를 얻은 뒤 이은 선도 B 쪽이다(사용자 결정 12-13 D-3 「지금 꼴을 두고」 — 뜻으로는 「A」 가 B 로
    풀리던 동안 이은 선이다).
    """
    st = {rid: {"free": "", "code": "", "live": set(), "marked": False, "human": set(), "merged": set(), "dead": set(),
                "rename_side": None} for rid in ids}
    if not ids:
        return st
    for row in (await db.execute(select(ImpactReport.id, ImpactReport.eng_meta, ImpactReport.project_name)
                                 .where(ImpactReport.id.in_(ids)))).all():
        st[row.id]["free"] = report_free_task(row)
        st[row.id]["code"] = str(((row.eng_meta or {}).get("dev_revision") or {}).get("code") or "").strip()
    edges = (await db.execute(select(OntoRelation.src_key, OntoRelation.dst_key, OntoRelation.properties).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.src_type == TYPE_REPORT,
        OntoRelation.src_key.in_(ids), OntoRelation.deleted.is_(False)))).all()
    legacy = await _manual_revisions(db, [dst for _, dst, props in edges if not (props or {}).get("link_source")])
    merged = await _revisions_of_merged_tasks(db, [dst for _, dst, _ in edges])
    dead = await _dead_revisions(db, [dst for _, dst, _ in edges])
    frees = sorted({s["free"] for s in st.values() if s["free"]})
    pairs = await _task_renames(db, frees)
    # 그 옛 이름을 지금 가리는 허브 행(다시 쓴 A)이 그 이름을 가리기 시작한 때 — 층 1 이 찍는다(`sp_core.save_rows`), 그 앞의 행은 받은 때
    masked = dict((await db.execute(select(OntoObject.key, func.coalesce(OntoObject.keyed_at, OntoObject.synced_at)).where(
        *_reused_live(TYPE_TASK), OntoObject.key.in_([f for f in frees if f in pairs])))).all()) if pairs else {}
    # 기계 선이 있는 판의 과제 행 — (옛 식별자, 그 과제가 지금 key 를 얻은 때 — keyed_at · 비면 받은 때 · D-3).
    # 짝이 다른 것을 가리킬 때 B 쪽을 가른다(Z2)
    homes = {k: (set(prev or []), at) for k, prev, at in (await db.execute(select(
        OntoObject.key, OntoObject.previous_keys, func.coalesce(OntoObject.keyed_at, OntoObject.synced_at)).where(
        OntoObject.type_slug == TYPE_TASK, OntoObject.source == SOURCE_HUB,
        OntoObject.key.in_(sorted({dst.rsplit("@", 1)[0] for _, dst, _ in edges}))))).all()} if frees and edges else {}
    for src, dst, props in edges:
        st[src]["live"].add(dst)
        if dst in dead:
            st[src]["dead"].add(dst)
        human = _human_link(props, dst, legacy)       # 리포트마다 — 이 리포트의 선을 사람이 이었나(R5)
        if human:
            st[src]["human"].add(dst)
        if dst in merged:
            st[src]["merged"].add(dst)
        renamed = pairs.get(st[src]["free"])
        if renamed is not None and not human and dst.startswith(f"{renamed[0]}@"):
            at = (props or {}).get("linked_at")
            since = masked.get(st[src]["free"])
            if _linked_before(at, renamed[1]) or (since is not None and _linked_before(at, since)):
                st[src]["rename_side"] = renamed[0]
        elif not human and st[src]["rename_side"] is None and st[src]["free"]:
            olds, got_key = homes.get(dst.rsplit("@", 1)[0], (set(), None))
            if st[src]["free"] in olds and got_key is not None and _linked_before((props or {}).get("linked_at"), got_key):
                st[src]["rename_side"] = dst.rsplit("@", 1)[0]
    for rid in await unlinked_reports(db, ids):
        st[rid]["marked"] = True
    return st


def _linked_before(linked_at: Any, seen: datetime) -> bool:
    """선을 이은 때(`linked_at` — 앱 시계의 ISO 글)가 이름 바뀜을 처음 받은 때보다 앞인가 — 못 읽으면 아니다."""
    try:
        at = datetime.fromisoformat(str(linked_at))
    except (TypeError, ValueError):
        return False
    return at.tzinfo is not None and at < seen


def _human_link(props: dict | None, key: str, legacy_manual: set[str]) -> bool:
    """이 리포트 선을 사람이 이었나 — 선에 적힌 `link_source` 로 가른다. 적지 않던 때의 옛 선은 그 판이 사람 판이면 사람 선으로
    본다(조심 쪽 — 사람이 정한 것일 수 있다). 기계 판이 사람 판이 될 때(손 확정 · 접기)에는 그 판의 옛 선에 먼저 기계가 이었다고
    적는다(`_stamp_old_machine_lines`, 11-15) — 이 옛 선 규칙에 닿는 것은 **그 전부터 사람 판이던** 판의 옛 선뿐이다.
    ★운영 main 때 손으로 확정한 판에 얹힌 표시 없는 옛 선(남의 리포트가 기계 길로 같은 판에 이어진 것일 수도 있다)도 사람 선으로 읽는다 —
    조심 쪽 그대로다(사용자 결정 12-03). 누가 이었는지 가를 근거가 없어 다시 적지 않는다 — 그 리포트는 기계가 옮기지 않고(`kept_manual`)
    사람이 다시 확정하거나 끊으면 바뀐다."""
    src = (props or {}).get("link_source")
    return src == "manual" if src else key in legacy_manual


async def _revisions_of_merged_tasks(db, keys) -> set[str]:
    """이 판 key 가운데 허브가 **합쳤거나 다른 타입으로 옮긴** 과제(거울 행이 지워졌고 `merged_into` 나 `moved_to` 가 있고 안 보이게 되지
    않았다 — `hub_state` 의 merged · moved)에 매달린 우리 판. 관리 화면의 합친 과제 목록(`merged_tasks` — 옮긴 과제도 든다)이 세는 판과
    같은 것(살아 있는 우리 개정 행의 `properties.task`)이다. 합친 것은 「합친 과제 옮기기」 가, 옮긴 것은 사람이 그쪽 과제로 다시 확정해
    옮긴다(사용자 결정 11-30 — 층 2 는 합침과 같게 「알리고 사람이 옮긴다」). 그 과제에 이름 바뀜이 있으면 그것을 처음 받은 때보다 먼저 생긴
    판은 뺀다 — 이름 바뀜의 것이라 받기 반영이 옮긴다(`_task_renames` — 목록 · 옮기기와 같은 규칙, 사용자 결정 12-04)."""
    keys = sorted(set(keys))
    if not keys:
        return set()
    rows = (await db.execute(select(OntoObject.key, OntoObject.properties, _rev_keyed()).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF, OntoObject.deleted.is_(False),
        OntoObject.key.in_(keys)))).all()
    task_of = {k: str((props or {}).get("task") or "") for k, props, _ in rows}
    tasks = sorted({t for t in task_of.values() if t})
    if not tasks:
        return set()
    merged = set((await db.execute(select(OntoObject.key).where(
        OntoObject.type_slug == TYPE_TASK, OntoObject.source == SOURCE_HUB, OntoObject.deleted.is_(True),
        OntoObject.hidden.is_(False), or_(OntoObject.merged_into.isnot(None), OntoObject.moved_to.isnot(None)),
        OntoObject.key.in_(tasks)))).scalars())
    renames = await _task_renames(db, merged)
    return {k for k, _, at in rows if task_of[k] in merged
            and not (task_of[k] in renames and at < renames[task_of[k]][1])}


async def _manual_revisions(db, keys) -> set[str]:
    """이 판 key 가운데 사람이 정한 판(`rev_source=manual`)."""
    keys = sorted(set(keys))
    if not keys:
        return set()
    return {k for k, props in (await db.execute(select(OntoObject.key, OntoObject.properties).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.key.in_(keys)))).all()
        if (props or {}).get("rev_source") == "manual"}


async def link_report(db, report: ImpactReport) -> dict:
    """리포트 하나의 과제 잇기(붙는 것만)를 지금 돈다 — 반입을 **커밋한 뒤**(SRC-09 — 업로드 · 번들 · 7-1 반입이 모두
    `ingest_report` 를 지나므로 거기서 한 번)와 사람이 끊은 기록을 지운 뒤(11-11)에 부른다. 그 리포트만 본다.

    ★실패가 반입을 되돌리지 않는다 — 저장점 안에서 돌고, 깨지면 그 저장점만 되감고 `{"error": …}` 를 돌려준다(부르는 쪽이
    응답 · 잡 경고에 싣는다). 받기와 같은 잠금(`plm_sync.LOCK_HOLDERS` — 다른 리포트의 이 잇기도 쥔다)을 걸고, 쥐고 있으면 건너뛰고
    그렇게 말한다(허브 받기가 켜져 있으면 다음 받기 뒤 자동 잇기가 전부를 본다 — 꺼져 있으면 관리자 일괄 적용이 잇는다). 과제·개정 기능이 꺼져 있으면(`KOORM_ONTOLOGY=0` · 허브 설정 없음 — 라우트와
    같은 판정) 하지 않고 `skipped: off` 로 말한다.
    """
    from app.shared.features import ontology_state
    from app.worker import plm_sync

    rid = report.id
    st = ontology_state()
    if not st["enabled"]:
        # 기능이 꺼져 있으면 라우트처럼 하지 않는다(KOORM_ONTOLOGY=0 · 허브 설정 없음 — 검토 반영 11-11). 인제스트 때 잇기
        # (`_link_revision`)는 꺼져 있어도 돈다 — 다만 거울로 판정하지 않고 예전 그대로 글자 그대로 잇는다(`link_from_eng_meta`).
        return {"scope": "reports", "skipped": "off", "detail": f"과제·개정 기능이 꺼져 있습니다 — {st['reason']}"}
    try:
        if not await plm_sync.try_lock(db):
            await db.commit()          # 잠금 질의로 연 트랜잭션만 닫는다 — rollback 은 리포트 행을 만료시킨다
            return {"scope": "reports", "skipped": "busy",
                    "detail": f"{plm_sync.LOCK_HOLDERS} 가운데 하나가 잠금을 쥐고 있어 이번엔 잇지 않았습니다 — 허브 받기가 "
                              "켜져 있으면 다음 받기 뒤 자동 잇기가, 아니면 관리자 일괄 적용이 잇습니다"}
        async with db.begin_nested():
            got = await auto_link_tasks(db, report_ids=[rid])
        await db.commit()
        return got
    except Exception as exc:           # noqa: BLE001 — 잇기 하나가 반입을 무르게 하면 안 된다
        logger.exception("과제 잇기 실패 — report %s", rid)
        try:
            await db.commit()          # 저장점은 이미 되감겼다 — 잠금만 푼다
        except Exception:              # noqa: BLE001
            await db.rollback()
            await db.refresh(report)   # rollback 은 모든 행을 만료시킨다 — 부르는 쪽이 리포트를 계속 읽는다
        return {"scope": "reports", "error": short_error(exc)}     # 짧은 꼴 — 코드 · 뜻만(SQL 문 · 값 · 드라이버 글은 위 로그)


# ── 되돌리기 ───────────────────────────────────────────────────────────────
# ★사람이 확정하는 기능에 **되돌리는 길이 없으면 반쪽**이다. 그리고 `confirm_alias` 는
#   이미 "먼저 떼야 한다" 고 말하는데 뗄 길이 없었다 — **불가능한 것을 지시하는 오류 메시지**가
#   가장 나쁘다(사람이 그 말을 믿고 찾아다닌다).

async def remove_alias(db, *, alias: str, type_slug: str = TYPE_TASK) -> dict:
    """붙여 둔 별칭을 뗀다. 없으면 **없다고 말한다**(조용히 성공하지 않는다)."""
    alias = (alias or "").strip()
    if not alias:
        return {"ok": False, "error": "missing", "detail": "뗄 문자열이 필요합니다"}
    found = (await db.execute(
        select(OntoAlias).where(OntoAlias.type_slug == type_slug,
                                OntoAlias.alias == alias))).scalar_one_or_none()
    if found is None:
        return {"ok": False, "error": "not_found", "detail": f"{alias!r} 에 붙은 것이 없습니다"}
    was = found.key
    await db.delete(found)
    await db.flush()
    # ⚠**이미 이어 둔 개정은 건드리지 않는다.** 별칭은 "다음부터 이렇게 붙여라" 는 규칙이고,
    #   과거에 그 규칙으로 붙인 것은 사람이 확정한 사실이다. 함께 끊으면 되돌릴 수 없다.
    return {"ok": True, "alias": alias, "was": was,
            "detail": "이미 이어 둔 개정은 그대로 둡니다 — 끊으려면 리포트마다 해제하십시오"}


async def unlink_revision(db, report: ImpactReport, *, by: str = "") -> dict:
    """리포트와 개정 사이의 선을 끊는다. **개정 객체는 지우지 않는다.**

    왜 객체를 남기나 — 그 판에 다른 리포트가 달려 있을 수 있고, `supersedes` 줄의 가운데일
    수도 있다. 지우면 줄이 끊기고 그것은 되돌릴 수 없다. 선만 끊으면 다시 이을 수 있다.

    ★선은 지우지 않고 **끊은 표시**(`deleted` + 끊은 사람 · 때)로 남긴다 — 이 표의 규약이고(끊은 선은 표시만 한다), 그것이
    「사람이 끊었다」 는 기록이다(사용자 결정 11-11). 기록이 있는 리포트는 기계(자동 잇기 · 인제스트 때 잇기 · 수동 메타 고침 ·
    관리자 일괄 적용)가 다시 잇지 않는다 — 사람이 손으로 다시 잇거나(`set_revision` manual) 기록을 지우면(`clear_unlink`) 풀린다.
    리포트 행을 먼저 잠그고 그 뒤에 선을 읽는다 — 커밋 전인 자동 잇기와 겹치면 그것이 끝날 때까지 기다렸다가 **그때 이어진 선**을
    끊는다(검토 R7 — 예전엔 다른 트랜잭션이 지운 선을 고치려다 500 이 났다). 잠근 뒤 이어진 선이 없으면 `not_linked` 다.
    """
    await lock_reports(db, [report.id])
    edges = (await db.execute(
        select(OntoRelation).where(OntoRelation.relation == REL_MEASURED,
                                   OntoRelation.src_type == TYPE_REPORT,
                                   OntoRelation.src_key == str(report.id),
                                   OntoRelation.deleted.is_(False))
        .execution_options(populate_existing=True))).scalars().all()
    if not edges:
        return {"ok": False, "error": "not_linked", "detail": "이어진 개정이 없습니다"}
    keys = sorted({e.dst_key for e in edges})
    at = _now()
    for e in edges:
        e.deleted = True
        e.properties = {**(e.properties or {}), "unlinked_by": by or "", UNLINK_MARK: at}
    await db.flush()
    return {"ok": True, "was": keys, "unlinked_by": by or "", "unlinked_at": at,
            "detail": "개정 객체는 남깁니다 — 다른 리포트가 달려 있거나 줄의 가운데일 수 있습니다. 끊은 기록을 남겼습니다 — 자동 잇기 · "
                      "수동 메타 고침이 다시 잇지 않습니다(손으로 다시 잇거나 끊은 기록을 지우면 다시 잇습니다)"}


# ── 사람이 끊은 기록 (11-11 사용자 결정 「끊은 것을 기록해 자동이 건너뛴다」) ───────────
# 기록은 끊은 리포트 선 자체다 — `deleted` 와 `unlinked_at` · `unlinked_by` 를 단 `measured_at`. 리포트를 지우면 0019 트리거가
# 함께 지운다. 사람의 판단이 이긴다 — SRC-08 의 사람 선이 다시 반입해도 남는 것과 같은 자세다.

def _unlink_marks():
    return (OntoRelation.relation == REL_MEASURED, OntoRelation.src_type == TYPE_REPORT,
            OntoRelation.deleted.is_(True), OntoRelation.properties.has_key(UNLINK_MARK))


async def unlink_rows(db, report_id: str) -> list[OntoRelation]:
    """이 리포트의 끊은 기록(끊은 표시를 단 리포트 선) — 늘 새로 읽는다(잠근 뒤에 부르면 그때의 것이다)."""
    return (await db.execute(select(OntoRelation).where(
        *_unlink_marks(), OntoRelation.src_key == str(report_id))
        .execution_options(populate_existing=True))).scalars().all()


async def unlinked_reports(db, ids=None) -> dict[str, dict]:
    """사람이 끊은 리포트 → `{"by", "at", "was"}`(`ids` 를 주면 그 안에서만). 기록은 끊은 리포트 수만큼이라 적다."""
    stmt = select(OntoRelation.src_key, OntoRelation.dst_key, OntoRelation.properties).where(*_unlink_marks())
    if ids is not None:
        stmt = stmt.where(OntoRelation.src_key.in_(list(ids)))
    out: dict[str, dict] = {}
    for src, dst, props in (await db.execute(stmt)).all():
        p = props or {}
        rec = out.setdefault(src, {"by": p.get("unlinked_by") or "", "at": p.get(UNLINK_MARK), "was": []})
        rec["was"].append(dst)
    for rec in out.values():
        rec["was"].sort()
    return out


async def clear_unlink(db, report: ImpactReport) -> dict:
    """사람이 끊은 기록을 지운다 — 이 리포트를 기계(자동 잇기 · 인제스트 때 잇기 · 수동 메타 고침)가 다시 볼 수 있게 된다.
    없으면 **없다고 말한다**(조용히 성공하지 않는다). 리포트 행을 먼저 잠근다(다른 길과 같은 차례)."""
    await lock_reports(db, [report.id])
    marks = await unlink_rows(db, report.id)
    if not marks:
        return {"ok": False, "error": "not_unlinked", "detail": "끊은 기록이 없습니다"}
    was = sorted({m.dst_key for m in marks})
    for m in marks:
        await db.delete(m)
    await db.flush()
    return {"ok": True, "was": was, "detail": "끊은 기록을 지웠습니다 — 자동 잇기가 이 리포트를 다시 봅니다"}


# ── 개정 간 비교 ───────────────────────────────────────────────────────────

async def visible_reports(db, ids, scope) -> set[str]:
    """이 리포트 id 가운데 `scope`(리포트 검색과 같은 술어)로 읽을 수 있는 것. `scope` 가 비면 그대로 다(시스템 관리자)."""
    ids = sorted({str(i) for i in ids if i})
    if scope is None or not ids:
        return set(ids)
    return set((await db.execute(select(ImpactReport.id).where(ImpactReport.id.in_(ids), scope))).scalars())


async def compare(db, task_key: str, *, scope=None) -> dict:
    """한 과제의 개정을 **나란히** 놓는다 — 그것이 이 기능의 목적이다.

    숫자는 **리포트에 이미 승격된 칸**(`worst_stress`·`worst_g`·`max_severity`·`n_cases`)을
    그대로 쓴다. 다시 계산하지 않는다 — 같은 값을 두 곳에서 계산하면 반드시 갈린다. 응력만 MPa 로 옮긴다.

    ★**판마다 리포트가 여럿일 수 있다.** 그때 하나를 골라 대표로 삼지 않는다 — 어느 것을
    골랐는지가 안 보이면 비교가 거짓이 된다. 최악값은 **그 판의 리포트 전부에서** 모으고,
    몇 건에서 모았는지를 함께 낸다.
    ★리포트 줄 · 수치는 `scope` 로 읽을 수 있는 리포트만으로 센다(사용자 결정 11-11 — 판은 다 보이고, 읽지 못하는 리포트의
    id · 최악값 · 심각도 · 케이스 수는 새지 않는다). 비우면 전부(시스템 관리자).
    """
    line = await history(db, task_key, scope=scope)
    # ★모르는 과제와 '개정 없음' 을 가른다(KR-07). 단, **개정이 있으면 그 자체로 '아는' 과제다** —
    #   개정은 거울에 없는 자유 문자열 key 에도 붙을 수 있다(set_revision). 그래서 개정이 없을 때만
    #   거울 존재를 따진다: 거울에 있으면 '개정 없음', 없으면 unknown_task.
    if not line:
        if await task_exists(db, task_key):
            return {"task": task_key, "task_found": True, "revisions": [],
                    "note": "이 과제는 있으나 이어진 개정이 없습니다"}
        return {"task": task_key, "task_found": False, "reason": "unknown_task", "revisions": [],
                "hint": "list_tasks 로 정본 과제명을 먼저 찾으십시오 — 과제코드로도 검색되고 matched_by 로 무엇으로 걸렸는지 옵니다"}

    ids = sorted({rid for r in line for rid in r["reports"]})
    rows = {}
    if ids:
        for rep in (await db.execute(
                select(ImpactReport).where(ImpactReport.id.in_(ids)))).scalars():
            rows[rep.id] = rep

    out = []
    for rev in line:
        reps = [rows[i] for i in rev["reports"] if i in rows]
        stresses = [v for r in reps if (v := worst_mpa(r)) is not None]      # 단위계가 다른 판을 견준다
        gs = [r.worst_g for r in reps if r.worst_g is not None]
        sev = [r.max_severity for r in reps if r.max_severity]
        out.append({
            **rev,
            "n_reports": len(rev["reports"]),
            # ★없는 것을 0 으로 만들지 않는다 — 0 은 "쟀는데 0" 으로 읽힌다.
            "worst_stress": max(stresses) if stresses else None,
            "worst_g": max(gs) if gs else None,
            "max_severity": ("CRITICAL" if "CRITICAL" in sev else
                             "WARNING" if "WARNING" in sev else
                             sev[0] if sev else None),
            "n_cases": sum(r.n_cases or 0 for r in reps),
            # 몇 건에서 모았나 — 한 건과 열 건의 최악값은 같은 뜻이 아니다.
            "measured_from": len(reps),
            "missing_reports": sorted(set(rev["reports"]) - set(rows)),
        })
    # 앞 판 대비 변화 — **양쪽에 값이 있을 때만** 낸다(한쪽이 비면 변화를 말할 수 없다).
    for i, cur in enumerate(out):
        prev = out[i - 1] if i else None
        if prev and cur["worst_stress"] is not None and prev["worst_stress"] is not None:
            cur["d_worst_stress"] = round(cur["worst_stress"] - prev["worst_stress"], 3)
        else:
            cur["d_worst_stress"] = None
    return {"task": task_key, "task_found": True, "revisions": out}


async def task_exists(db, key: str) -> bool:
    """받은 거울에 이 과제명(plm_task.key)이 있나 — '모르는 과제'와 '개정 없음'을 가르는 데 쓴다(KR-07)."""
    row = (await db.execute(
        select(OntoObject.id).where(OntoObject.type_slug == TYPE_TASK,
                                    OntoObject.key == key,
                                    OntoObject.deleted.is_(False)))).first()
    return row is not None


# ── 허브 식별자 바뀜 · 합침 — 층 2(SP 키트 10-21 §6) ────────────────────────
# 층 1(`app/runner/sp_core.py`)은 사본(허브 거울 행 · 허브 선)만 맞춘다. 우리 것 — 개정(`<과제>@<코드>` 열쇠 · 우리 선) ·
# 별칭 표 · 개정의 모델 칸 — 은 여기서 **사본 표만 읽고** 맞춘다. SP API 를 부르지 않는다.
#   식별자 바뀜 — 같은 것이다. 저절로 옮긴다(키트 §6: 같은 레코드의 key 만 바꾼다. 새 레코드를 만들지 않는다).
#   합침(`merged_into`) — 저절로 옮기지 않는다. 알리고 관리자가 누른다(사용자 결정 10-30 「알리고 사람이 옮긴다」).
#   다른 타입으로 옮김(`moved_to` — 키트 11-28 · 규칙 17) — 합침과 같게 저절로 옮기지 않고 알린다(사용자 결정 11-30). 우리 개정은 과제
#   (plm_task)에만 매달리므로 한 번 눌러 옮기는 길은 없다 — 사람이 그쪽의 맞는 과제로 판을 다시 확정하거나 별칭을 고친다.

MOVE_RENAME = "hub_rename"
MOVE_MERGE = "hub_merge"
REFLECT_LOCK_TIMEOUT = "10s"    # 층 2 반영이 옮길 선의 리포트 행을 먼저 잠그며 기다리는 한도 — 넘기면 이번 받기는 미룬다(사용자 결정 12-03 P-03)
_HOPS = 10      # 합침 · 바뀜이 줄줄이 이어질 때 따라가는 한도 — 데이터가 돌아도 멈춘다


def _reused_live(type_slug: str):
    """옛 key 를 **다시 쓴** 허브 행 가운데 이름 바뀜을 가리는 것 — 살아 있고(지워지지 않음) 그만 쓰지 않은 행, 그리고 합쳐졌거나 다른 타입으로
    옮겨진 행(`merged_into` · `moved_to` — 안 보이는 행은 빼고). 그만 쓴(deprecated) 행은 살아 있는 객체가 정한다는 규칙(사용자 결정
    11-12)대로 바뀐 이름을 가리지 못하고, 그냥 지워진 행(합침 · 옮김 표시 없음)이 쓴 옛 key 는 바뀐 이름을 따른다(사용자 결정 12-03 13e).
    합쳐지거나 옮겨진 재사용 행은 가린다(사용자 결정 12-04 「합친 재사용은 이름 바뀜을 가린다」) — 그 이름으로 새로 들어오는 리포트는 합친
    곳으로 간다(F-12 — `exact_matches`).
    ★이것은 **이름 풀기**(새로 들어오는 리포트 · 별칭의 끝 · 코어 다리의 옛 key 일치)의 규칙이다. 그 옛 key 에 이미 매달린 우리 개정 · 별칭 ·
    코어 다리 사람 선은 재사용 행의 처지로 가르지 않고 **지금 key 를 얻은 때**로 가른다(`renames` — 사용자 결정 12-04 「판이 만들어진 때로
    가른다」 · 사람 선은 「같은 규칙으로」 · 13e 는 새로 들어오는 리포트에만 남는다). 예전엔 이 규칙으로 옮길지도 정해, 이름 바뀜과 합친
    재사용이 함께 오면 원래 판이 「합친 과제」 로 갔고 재사용이 잠깐 안 보이거나 그만 쓰면 그 기간의 사람 확정이 이름 바뀜 쪽으로 되돌릴 수
    없이 옮겨졌다(고침 커밋 적대 검토 12-04 — 사람 선도 같은 꼴이었다)."""
    return (OntoObject.type_slug == type_slug, OntoObject.source == SOURCE_HUB,
            or_(and_(OntoObject.deleted.is_(False), OntoObject.status.is_distinct_from("deprecated")),
                and_(OntoObject.deleted.is_(True), OntoObject.hidden.is_(False),
                     or_(OntoObject.merged_into.isnot(None), OntoObject.moved_to.isnot(None)))))


async def renamed_keys(db, type_slug: str) -> dict[str, str]:
    """(옛 key → 지금 key). 그 옛 key 로 살아 있는(지워지지 않고 그만 쓰지 않은) 허브 행이나 합쳐지거나 옮겨진 허브 행이 다시 있으면 뺀다 —
    다시 쓰인 식별자다(그 key 는 그 행의 것이다 — `_reused_live`). 이름 풀기(코어 다리의 옛 key 일치 · 보기의 끝 처지 · 개정의 모델 칸)가
    이것을 쓴다. 이름 바뀜에 우리 개정 · 별칭 · 코어 다리 사람 선을 옮기는 것은 이것이 아니라 `renames`(가리지 않고 때로 가른다)다."""
    pairs = [(o, k) for o, k in (await db.execute(select(OntoPreviousKey.old_key, OntoPreviousKey.key).where(
        OntoPreviousKey.type_slug == type_slug))).all() if o and k and o != k]
    if not pairs:
        return {}
    live = set((await db.execute(select(OntoObject.key).where(
        *_reused_live(type_slug), OntoObject.key.in_([o for o, _ in pairs])))).scalars())
    return {o: k for o, k in pairs if o not in live}


async def current_key(db, type_slug: str, key: str) -> str:
    """옛 식별자면 지금 것으로, 아니면 그대로(키트 §6 — 못 찾으면 옛 → 새 로 풀어 다시 찾는다). 그 key 를 다시 쓴 허브 행이 그냥 지워졌거나
    그만 쓴 것이면 바뀐 이름을 따르고, 합쳐졌거나 옮겨진 것이면 그대로다(`renamed_keys` 와 같은 규칙 — `_reused_live`)."""
    key = (key or "").strip()
    if not key:
        return key
    if (await db.execute(select(OntoObject.id).where(*_reused_live(type_slug), OntoObject.key == key))).first() is not None:
        return key
    now = (await db.execute(select(OntoPreviousKey.key).where(
        OntoPreviousKey.type_slug == type_slug, OntoPreviousKey.old_key == key))).scalar_one_or_none()
    return now or key


async def renames(db, type_slug: str, keys=None) -> dict[str, tuple[str, datetime]]:
    """그 타입의 이름 바뀜 짝 — 옛 key → (지금 key, 우리 박스가 그 이름 바뀜을 **처음 받은 때** — `sp_core._rekey`). `keys` 를 주면 그 옛
    key 만. 쪽 경계 꼴(앞 쪽에서 다시 쓴 것이 옛 key 의 행을 덮었다)의 그 때는 그 앞 쪽이 굳은 때다(사용자 결정 12-12 W3 · 12-13 D-1 — 그
    쪽이 굳은 뒤 그 key 로 정한 것은 다시 쓴 것의 것 · `sp_core._record_pairs`).

    `renamed_keys` 와 달리 **가리지 않는다** — 허브가 옛 key 를 다시 썼어도 이름 바뀜은 있다. 그 옛 key 에 매달린 우리 것(과제의 개정 · 별칭 ·
    코어 객체를 끝으로 한 리포트의 다리 사람 선)은 이 때로 가른다(사용자 결정 12-04 「판이 만들어진 때로 가른다」 · 사람 선은 「같은 규칙으로」)
    — 이 때보다 먼저 지금 key 를 얻은 것(`keyed_at`)만 이름 바뀜을 따라가고(받기 반영), 그 뒤(재사용 기간)의 것은 다시 쓴 옛 key 의 것으로
    남는다. 과제는 재사용이 합쳐지거나 옮겨지면 「합친 과제」 알림 · 관리자 옮기기가 그 남은 것만 세고 옮기며, 재사용이 잠깐 안 보이거나
    (hidden) 그만 써도(deprecated) · 그냥 지워져도 따라가지 않는다(13e 는 새로 들어오는 리포트에만)."""
    stmt = select(OntoPreviousKey.old_key, OntoPreviousKey.key, OntoPreviousKey.seen_at).where(
        OntoPreviousKey.type_slug == type_slug)
    if keys is not None:
        keys = sorted(set(keys))
        if not keys:
            return {}
        stmt = stmt.where(OntoPreviousKey.old_key.in_(keys))
    return {o: (k, at) for o, k, at in (await db.execute(stmt)).all() if o and k and o != k}


async def _task_renames(db, keys=None) -> dict[str, tuple[str, datetime]]:
    """과제(plm_task)의 이름 바뀜 짝(`renames`) — 반영 · 합친 과제 알림 · 옮기기 · 자동 잇기가 읽는 자리."""
    return await renames(db, TYPE_TASK, keys)


async def _clock(db) -> datetime:
    """DB 의 문장 시각(`clock_timestamp`) — 판 · 별칭이 지금 key 를 얻은 때(`keyed_at`)로 찍는다. 짝의 처음 받은 때(`sp_core._rekey`)와 같은
    시계다 — DB 의 now() 는 트랜잭션에 하나라 한 트랜잭션 안의 앞뒤(받기의 한 쪽 · 시험)를 가르지 못한다."""
    return (await db.execute(select(func.clock_timestamp()))).scalar_one()


async def keyed_now(db, key: str, *, type_slug: str = TYPE_TASK) -> datetime:
    """판 · 별칭이 지금 이 과제 key 를, 코어 다리 사람 선이 지금 이 끝(그 코어 타입의 key)을 얻는 때(`keyed_at`) — 보통은 지금(`_clock`).
    ★그 key 가 허브가 바꾼 옛 이름이고 지금 그 이름이 바뀐 이름으로 풀리면(다시 쓴 행이 가리지 않는다 — `current_key`) 그 이름으로 생긴 것은
    **이름 바뀜의 것**이다 — 그 이름 바뀜을 처음 받은 때 바로 앞으로 찍어 다음 반영이 바뀐 이름으로 옮긴다. 재사용 기간(다시 쓴 행이 그 이름을
    가린다)에 생긴 것만 재사용의 것으로 남는다(사용자 결정 12-04 「그 뒤(재사용 기간)에 만들어진 A 판은 재사용 A 의 것」 — 재사용이 없는데 옛
    이름으로 생긴 것은 재사용 기간의 것이 아니다). 그런 것 — 이름이 바뀐 뒤 옛 이름으로 붙인 별칭(10-30 · F-05 — 다음 받기가 새 key 로 고쳐
    쓴다), 이름 바뀜을 받는 트랜잭션이 굳기 전에 옛 이름을 풀어 둔 확정, 기능이 꺼진 박스의 글자 그대로 잇기. 코어 다리 사람 선은 거울에
    살아 있는 끝에만 확정되므로 다시 쓴 행이 그만 쓴(deprecated) 것일 때 그 key 로 확정한 선이 그렇다(사용자 결정 12-04 읽기 ⓑ)."""
    renamed = (await renames(db, type_slug, [key])).get(key)
    if renamed is not None and await current_key(db, type_slug, key) != key:
        return renamed[1] - timedelta(microseconds=1)
    return await _clock(db)


def _rev_keyed():
    """우리 개정이 지금 key 를 얻은 때 — 비면 만든 때(`synced_at` — 0034 를 올린 뒤 재기동 전에 옛 코드가 만든 판)."""
    return func.coalesce(OntoObject.keyed_at, OntoObject.synced_at)


def _keyed_window(col, before: datetime | None, since: datetime | None) -> list:
    """지금 key 를 얻은 때로 고른다 — `before` 앞(이름 바뀜을 따라갈 것 · 받기 반영) · `since` 부터(다시 쓴 옛 key 에 남는 것 · 합친 과제)."""
    return [*([col < before] if before is not None else []), *([col >= since] if since is not None else [])]


async def _hub_task(db, key: str) -> OntoObject | None:
    return (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == TYPE_TASK, OntoObject.key == key,
        OntoObject.source == SOURCE_HUB))).scalar_one_or_none()


async def _merge_end(db, key: str, *, hops: list[str] | None = None) -> tuple[str, OntoObject | None]:
    """합쳐진 곳을 끝까지 — A→B 로 합쳤는데 B 도 C 로 합쳐졌거나 이름이 바뀌었으면 C. `hops` 를 주면 합쳐 옮겨 간 곳을 차례로 담는다
    (처음 key 는 빼고 — 바뀐 이름은 지금 이름으로. 돌면 다시 만난 key 까지) — 까닭 글(`dead_end_said`)이 쓴다."""
    cur, row, seen = key, None, set()
    for i in range(_HOPS):
        cur = await current_key(db, TYPE_TASK, cur)
        if i and hops is not None:
            hops.append(cur)
        if cur in seen:
            break
        seen.add(cur)
        row = await _hub_task(db, cur)
        if row is None or not row.deleted or not row.merged_into:
            break
        cur = row.merged_into
    return cur, row


def hub_state(row: OntoObject | None) -> str:
    """허브 거울 행 하나의 처지 낱말 — 과제의 `task_state` 와 코어 다리 끝의 `dst_state`(리포트 보기)가 **같은 낱말**을 쓴다(한 곳).
    `hidden` · `moved` · `merged` · `gone`(사라짐 — 「사용 안 함」) · `deprecated` · `active`, 행이 없으면 `unknown`(받은 적 없음)."""
    if row is None:
        return "unknown"
    if row.deleted and row.hidden:
        return "hidden"
    if row.deleted and row.moved_to and not row.merged_into:
        return "moved"
    if row.deleted and row.merged_into:
        return "merged"
    if row.deleted:
        return "gone"
    return "deprecated" if row.status == "deprecated" else "active"


# 끝이 살아 있지 않은 처지를 사람 말로 — 별칭의 끝(과제 · 코어 다리 후보의 까닭)이 쓴다(`dead_end_said`)
STATE_SAID = {"gone": "허브에서 지워졌습니다", "unknown": "받은 적이 없습니다", "moved": "허브가 다른 타입으로 옮겼습니다",
              "hidden": "이 자격으로는 안 보입니다", "merged": "합쳐졌는데 합친 곳이 살아 있지 않습니다"}


def dead_end_said(hops: list[str], state: str) -> str:
    """따라갈 곳이 없는 별칭의 끝 — 그 처지를 사람 말로(과제 후보 · 코어 다리 후보의 까닭이 같은 글을 쓴다). `hops` 는 그 끝에서 합쳐 옮겨
    간 곳들(차례대로), `state` 는 마지막 곳의 처지 낱말(`hub_state`). 합친 곳이 없으면 그 끝의 처지(「허브에서 지워졌다」), 있으면 줄을 다
    말한다 — 「'B' 로 합쳐졌고 'B' 는 허브에서 지워졌다」(첫 걸음을 잃지 않는다 — 검토 rv_beta2). 합친 곳을 따라가다 돌거나 한도에 닿아
    마지막 곳도 합쳐진 채면 끝이 없다고 말한다."""
    if not hops:
        return STATE_SAID.get(state, state)
    path = " → ".join(repr(k) for k in hops)
    if state == "merged":
        return f"{path} 로 합쳐졌는데 합친 곳을 따라가도 살아 있는 끝에 닿지 않습니다(돌거나 너무 깁니다)"
    return f"{path} 로 합쳐졌고 {hops[-1]!r} 는 {STATE_SAID.get(state, state)}"


async def task_state(db, key: str) -> dict:
    """과제 하나의 지금 처지 — 화면이 띄울 알림 재료.

    state — `active` · `deprecated`(그만 씀 — 새로 고르는 목록에서만 숨긴다) · `merged`(합쳐짐 — 관리자가 옮긴다) ·
    `moved`(허브가 다른 타입으로 옮김 — moved_to 의 같은 key, 사람이 그쪽으로 다시 확정한다) ·
    `gone`(허브에서 사라짐 — 「사용 안 함」) · `hidden`(이 자격으로 안 보임) · `renamed`(옛 식별자 — 이름 바뀜을 처음 받기 전에 이 이름으로 생긴
    우리 판 · 별칭은 다음 반영이 옮긴다, 그 뒤에 생긴 것은 남는다 — `_task_renames`) ·
    `unknown`(허브에 없는 자유 문자열). 사용자 결정 10-30(지시서 기본안).
    """
    key = (key or "").strip()
    row = await _hub_task(db, key) if key else None
    if row is None:
        now = await current_key(db, TYPE_TASK, key) if key else key
        if now != key:
            return {"key": key, "state": "renamed", "now": now}
        return {"key": key, "state": "unknown"}
    base = {"key": key, "label": row.label}
    state = hub_state(row)
    if state == "moved":
        there = (await db.execute(select(OntoObject).where(
            OntoObject.type_slug == row.moved_to, OntoObject.key == row.key,
            OntoObject.source == SOURCE_HUB))).scalar_one_or_none()
        return {**base, "state": "moved", "moved_to": row.moved_to, "into": row.key,
                "into_label": there.label if there is not None else None,
                "into_active": bool(there is not None and not there.deleted)}
    if state == "merged":
        into, end = await _merge_end(db, row.merged_into)
        return {**base, "state": "merged", "merged_into": row.merged_into, "into": into,
                "into_label": end.label if end is not None else None,
                "into_active": bool(end is not None and not end.deleted)}
    return {**base, "state": state}


async def _same_edge(db, r: OntoRelation, src: str, dst: str) -> OntoRelation | None:
    return (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == r.relation, OntoRelation.src_type == r.src_type, OntoRelation.src_key == src,
        OntoRelation.dst_type == r.dst_type, OntoRelation.dst_key == dst,
        OntoRelation.id != r.id))).scalar_one_or_none()


async def _repoint(db, old: str, new: str, *, incoming_only: bool) -> dict:
    """우리 선에서 개정 끝 `old` 를 `new` 로. 같은 선이 이미 있으면 옛 줄을 지운다(살아 있는 쪽을 남긴다).

    `supersedes` 가 제 자신을 가리키거나 줄이 돌게 되면 옮기지 않고 끊는다(`deleted`) — 개정 줄을 따라가는 질의가
    돈다(`set_revision` 의 순환 거절과 같은 까닭). 끊은 것은 돌려줘서 실행 기록에 남긴다.
    """
    done = {"reports": 0, "edges": 0, "dropped": []}
    ends = [and_(OntoRelation.dst_type == TYPE_REVISION, OntoRelation.dst_key == old)]
    if not incoming_only:
        ends.append(and_(OntoRelation.src_type == TYPE_REVISION, OntoRelation.src_key == old))
    rows = (await db.execute(select(OntoRelation).where(
        OntoRelation.source == SOURCE_SELF, OntoRelation.deleted.is_(False), or_(*ends)))).scalars().all()
    for r in rows:
        src = new if (not incoming_only and r.src_type == TYPE_REVISION and r.src_key == old) else r.src_key
        dst = new if (r.dst_type == TYPE_REVISION and r.dst_key == old) else r.dst_key
        if r.relation == REL_SUPERSEDES and (src == dst or src in await _ancestors(db, dst)):
            r.deleted = True
            done["dropped"].append(f"{r.src_key} → {r.dst_key}")
            await db.flush()
            continue
        clash = await _same_edge(db, r, src, dst)
        if clash is not None:
            clash.deleted = False
            await db.delete(r)
        else:
            r.src_key, r.dst_key = src, dst
        await db.flush()
        done["reports" if r.relation == REL_MEASURED else "edges"] += 1
    # 사람이 끊은 기록(그 판을 가리킨 끊은 표시)도 같은 판을 따라간다 — 예전엔 살아 있는 선만 옮겨 기록이 사라진 key · 숨은 판을
    # 가리켰다(다음 판 목록 11-15). 그 자리에 같은 리포트의 선(산 것이든 표시든)이 이미 있으면 두고 옮기지 않는다 — 기록은 리포트마다
    # 찾아 막으므로 막는 것은 그대로다
    for m in (await db.execute(select(OntoRelation).where(
            *_unlink_marks(), OntoRelation.source == SOURCE_SELF, OntoRelation.dst_type == TYPE_REVISION,
            OntoRelation.dst_key == old))).scalars().all():
        if await _same_edge(db, m, m.src_key, new) is None:
            m.dst_key = new
            await db.flush()
    return done


def _rev_code(key: str, props: dict | None) -> str:
    return str((props or {}).get("code") or key.rsplit("@", 1)[-1])


async def _task_revision_keys(db, tasks: list[str], *, before: datetime | None = None,
                              since: datetime | None = None) -> list[tuple[str, str]]:
    """이 과제들에 매달린 살아 있는 우리 개정의 `(key, 코드)`(key 차례) — **열만** 읽는다. 잠그기 전에 읽는 자리라 정체 맵에 판 객체를
    남기지 않는다(남기면 잠근 뒤에도 그 옛 칸으로 덮는다 — 재검토 11-12 rr6). `before` · `since` — 지금 key 를 얻은 때로 고른다
    (`_keyed_window` — 이름 바뀜을 처음 받은 때 앞의 것 · 그때부터의 것)."""
    if not tasks:
        return []
    return sorted((k, _rev_code(k, p)) for k, p in (await db.execute(select(OntoObject.key, OntoObject.properties).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF, OntoObject.deleted.is_(False),
        OntoObject.properties["task"].astext.in_(list(tasks)), *_keyed_window(_rev_keyed(), before, since)))).all())


async def _task_revisions(db, tasks: list[str], *, before: datetime | None = None,
                          since: datetime | None = None) -> list[OntoObject]:
    """이 과제들에 매달린 살아 있는 우리 개정 행(key 차례) — 늘 새로 읽는다(`populate_existing` — 잠근 뒤에 부르는 자리다). `before` ·
    `since` 는 `_task_revision_keys` 와 같다."""
    if not tasks:
        return []
    return (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF, OntoObject.deleted.is_(False),
        OntoObject.properties["task"].astext.in_(list(tasks)), *_keyed_window(_rev_keyed(), before, since))
        .order_by(OntoObject.key).execution_options(populate_existing=True))).scalars().all()


async def _reports_on(db, keys: list[str]) -> list[str]:
    """이 개정들에 살아 있는 선으로 이어진 리포트 id — 이 개정을 가리키는 **끊은 기록**(끊은 표시를 단 선)을 가진 리포트도. 옮기기는 그
    기록도 같은 판을 따라 옮기므로(`_repoint`) 그 리포트도 잠근다 — 예전엔 살아 있는 선만 모아, 잠그지 않은 리포트의 기록을 옮기는 사이
    사람이 그 리포트를 다시 확정해 기록을 지우면 StaleDataError 로 그 받기의 층 2 반영 전체가 되돌아갔다(최종 검토 12-04)."""
    if not keys:
        return []
    return sorted(set((await db.execute(select(OntoRelation.src_key).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.src_type == TYPE_REPORT,
        OntoRelation.dst_type == TYPE_REVISION, OntoRelation.dst_key.in_(keys),
        or_(OntoRelation.deleted.is_(False), OntoRelation.properties.has_key(UNLINK_MARK))))).scalars().all()))


async def _prev_of(db, key: str) -> str:
    """이 판의 앞 판 key(살아 있는 `supersedes` 선 — 없으면 빈 문자열). 접기가 이것으로 읽는다(순환 검사는 선을 모두 따라간다 —
    `_ancestors`).

    ★선이 **둘**일 수 있다 — 사람이 앞 판을 바꿔 다시 확정하면 앞 선이 남았다(main 부터 12-03 까지 — 이제 다시 확정은 옛 선을 걷는다,
    `set_revision`. 정의는 many_to_one 이다). 그때 남은 옛 데이터는 나중에 만든 선(id 가 큰 것 — 되살린 선은 처음 만든 차례 그대로다)이다. 개정 줄(`history`)도 같은 선을 보인다 — 예전엔 차례를 적지
    않아 접기가 개정 줄과 다른 앞 판을 남는 판에 이었다(재검토 11-15 RF-B-2).
    """
    row = (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == REL_SUPERSEDES, OntoRelation.src_type == TYPE_REVISION,
        OntoRelation.src_key == key, OntoRelation.deleted.is_(False))
        .order_by(OntoRelation.id.desc()))).scalars().first()
    return row.dst_key if row else ""


async def _old_line_reports(db, key: str) -> list[str]:
    """이 판에 **옛 선**(누가 이었는지 `link_source` 가 없는 살아 있는 리포트 선)으로 이어진 리포트 id. 칸만 읽는다 — 잠그기 전에도
    부른다(`set_revision`)."""
    rows = (await db.execute(select(OntoRelation.src_key, OntoRelation.properties).where(
        OntoRelation.relation == REL_MEASURED, OntoRelation.source == SOURCE_SELF,
        OntoRelation.src_type == TYPE_REPORT, OntoRelation.dst_type == TYPE_REVISION,
        OntoRelation.dst_key == key, OntoRelation.deleted.is_(False)))).all()
    return sorted({src for src, props in rows if not (props or {}).get("link_source")})


async def _stamp_old_machine_lines(db, key: str) -> None:
    """이 (기계) 판에 이어진 **옛 선**(누가 이었는지 `link_source` 가 없는 살아 있는 리포트 선)에 `eng_meta` 를 적는다 — 기계 판이
    사람 판이 되면 표시 없는 선이 그때부터 사람 선으로 읽힌다(`_human_link` 의 옛 선 규칙). 그렇게 되는 두 자리에서 부른다 — 사람
    판과 접힐 때(남는 판이 사람 판이다 — 재검토 11-14 F-01 · F-02)와 사람이 그 판에 확정할 때(`set_revision` — 재검토 11-15 RF-B-1).

    표시를 안 적던 때(운영 main)의 기계 길은 인제스트 · 메타 고침의 글자 그대로 잇기 하나였고, 사람이 확정하면 그 판이 사람 판이
    됐다(기계가 다시 지나가도 사람 판 그대로다) — 기계 판에 남은 표시 없는 선은 그 기계 길이 이은 것이다. 언제 이었는지는 모른다
    (`linked_at` 은 적지 않는다). ★가리지 못하는 것 하나 — main 의 접기가 이미 기계 판으로 옮겨 놓은 사람 선은 여기서도 기계 선이다.
    부르는 쪽이 그 리포트 행을 잠가 둔다(`move_task_revisions` 의 잠금 차례 ① · `set_revision` 은 제 리포트와 한 문장으로).
    """
    await db.flush()
    for e in (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == REL_MEASURED, OntoRelation.source == SOURCE_SELF,
            OntoRelation.src_type == TYPE_REPORT, OntoRelation.dst_type == TYPE_REVISION,
            OntoRelation.dst_key == key, OntoRelation.deleted.is_(False))
            .execution_options(populate_existing=True))).scalars().all():
        if not (e.properties or {}).get("link_source"):
            e.properties = {**(e.properties or {}), "link_source": "eng_meta"}
    await db.flush()


async def move_task_revisions(db, from_key: str, to_key: str, *, by: str = "", reason: str = "",
                              wait: bool = True, before: datetime | None = None, since: datetime | None = None) -> dict:
    """과제 A 에 매달린 **우리 것**(개정 · 별칭)을 과제 B 로 옮긴다 — 식별자 바뀜(저절로)과 합침(관리자)이 함께 쓴다.

    ★`before` · `since` — 지금 key 를 얻은 때(`keyed_at`)로 옮길 것을 고른다(사용자 결정 12-04 「판이 만들어진 때로 가른다」). 받기 반영은
    `before` 에 이름 바뀜을 처음 받은 때를 준다 — 그보다 먼저 A 로 생긴 판 · 별칭만 B 로 간다. 합친 과제 옮기기는 A 에 이름 바뀜이 있으면
    `since` 에 그때를 준다 — 그 뒤(재사용 기간)에 생긴 것만 합친 곳으로 간다(앞의 것은 이름 바뀜의 것 — 받기 반영이 옮긴다). 옮긴 판 · 별칭은
    옮긴 때를 새로 찍는다(이어 바뀌거나 다시 쓰일 때 같은 규칙으로 가른다).

    개정 key 는 `<과제>@<코드>` 라 과제가 바뀌면 key 도 바뀐다 — 같은 개정 행의 key 만 바꾸고 선의 끝을 따라 옮긴다.
    ★B 에 같은 코드 개정이 이미 있으면 A 쪽 리포트 선(`measured_at`)과 A 쪽을 앞 판으로 둔 선만 B 개정으로 옮기고,
    A 쪽 개정은 지우지 않고 비활성(`merged_into`)으로 둔다 — 지우면 되돌릴 수 없다. 옮긴 사람 · 까닭은 개정 칸에 남긴다.
    ★그렇게 접을 때 **사람이 정한 것은 남는다**(재검토 11-14 F-01 · F-02) — A 쪽만 사람 판이면 남는 B 판이 사람이 정한 칸
    (`rev_source` · `decided_by` · `decided_at` · `note` — 메모는 쓴 사람 `note_by` 와 한 벌)을 받는다. 한쪽만 사람 판이면 기계 판
    쪽의 옛 선(누가 이었는지 안 적힌 선)에 기계가 이었다고 먼저 적는다(`_stamp_old_machine_lines`) — 안 적으면 그 기계 선이 사람
    판에 얹혀 사람 선으로 굳는다. 예전엔 반대로 사람의 옛 선이 기계 판에 얹혀 다음 자동 잇기가 옮겼다. A 쪽의 앞 판 선은 B 판에 앞 판이 없으면 B 판에 잇는다 — B 판에 다른 앞 판이
    있거나 이으면 줄이 돌 때는 잇지 않고 `dropped` 에 적어 돌려준다(끊은 줄과 같은 자리 — 남는 판의 줄에서 빠진 것이다). `model` 은 B 판이
    비어 있을 때만 받는다. 둘 다 사람 판이면 남는 판의 것이 남고, 접힌 판의 것은 그 판 행에 기록으로 남는다 — 접힌 판의 메모는 그 숨은
    행에 그대로 있고 쓴 사람 · 시스템 관리자에게만 보인다(메모 가리기 규칙 그대로 · 사용자 결정 12-03 「그대로」). 남는 판에 덧붙이지 않는다
    — 메모는 쓴 사람(`note_by`)과 한 벌이라 남는 판의 메모에 섞으면 그 짝이 깨진다.
    ★잠금 차례(다른 모든 길과 같다) — ① 옮길 판과 **옮겨 갈 자리의 판**에 이어진 리포트 행(`lock_reports` — 접으면 그 자리 판의 옛
    선에도 적는다) ② 판 이름(옛 key · 새 key — `lock_revision_names`)
    ③ 이름을 쥔 뒤 판 행을 **새로 읽고**(기다리는 동안 사람이 판 칸을 고쳤을 수 있다 — 예전엔 잠그기 전에 읽은 판 객체로 덮어
    `rev_source` · `decided_by` · `note` 가 사라졌다, 재검토 11-12 rr6) 그새 이어진 리포트(늦게 온 선)도 잠근다. 판 이름을 쥔 뒤에는
    리포트를 기다리지 않는다(NOWAIT) — 늦게 온 리포트를 다른 트랜잭션이 쥐고 있거나 그새 옮길 판이 달라졌으면 **아무것도 쓰지 않고**
    `deferred` 로 돌려준다(이름 바뀜은 다음 받기가, 합침은 관리자가 다시 누른다 — rr5 의 교착 대신). 받기 반영 안에서는 ① 도 기다리지
    않는다 — 반영이 옮길 리포트를 먼저 한꺼번에 잠갔다(그 뒤에 만난 리포트를 기다리면 id 차례가 깨진다 — `lock_reports`, 최종 검토 12-04).
    `wait=False`(관리자가 누른 합침 옮기기)면 ① · ② 도 기다리지 않는다 — 그 과제의 리포트나 판을 다른 트랜잭션이 쥐고 있으면 바로
    `deferred` 다(재검토 11-14 F-08 — 누름이 그 트랜잭션이 끝날 때까지 답 없이 기다렸다). 까닭은 `detail` 에 일어난 그대로 적힌다.
    """
    from_key, to_key = (from_key or "").strip(), (to_key or "").strip()
    done: dict[str, Any] = {"from": from_key, "to": to_key, "revisions": 0, "collapsed": 0,
                            "reports": 0, "edges": 0, "aliases": 0, "dropped": [], "deferred": False}
    if not from_key or not to_key or from_key == to_key:
        return done
    first = await _task_revision_keys(db, [from_key], before=before, since=since)
    # 옛 key 와 새 key — 리포트 행도 판 이름도 이 둘을 다 잠근다(접으면 새 key 판의 칸 · 옛 선에도 쓴다)
    names = [k for k, _ in first] + [revision_key(to_key, c) for _, c in first]
    try:
        held = await lock_reports(db, await _reports_on(db, names), wait=wait)
        await lock_supersedes(db, wait=wait)     # 앞 판 선을 옮기고 순환을 끊는다 — 확정의 순환 검사와 줄 세운다(F-11 · 판 이름 앞)
        await lock_revision_names(db, names, wait=wait)
        revs = await _task_revisions(db, [from_key], before=before, since=since)
        if [r.key for r in revs] != [k for k, _ in first]:
            raise ReportsBusy("옮길 판이 그새 달라졌습니다")
        await lock_reports(db, set(await _reports_on(db, names)) - held)
        if not wait:
            await _lock_aliases_nowait(db, from_key)
    except ReportsBusy as exc:
        done["deferred"] = True
        done["detail"] = f"{exc} — 이번엔 옮기지 않았습니다"
        return done
    # 이번에 함께 옮겨 가는 판의 옛 key → 새 key — 앞 판이 아직 옛 이름이어도(key 차례로 옮긴다) 같은 판인지 가릴 수 있다
    going = {r.key: revision_key(to_key, _rev_code(r.key, r.properties)) for r in revs}
    stamp = await _clock(db)            # 옮긴 판 · 별칭이 B 의 key 를 얻은 때(`keyed_at`)
    for rev in revs:
        props = dict(rev.properties or {})
        code = _rev_code(rev.key, props)
        old, new = rev.key, revision_key(to_key, code)
        note = {"from": old, "to": new, "why": reason, "by": by, "at": _now()}
        props["moves"] = [*(props.get("moves") or []), note]
        there = (await db.execute(select(OntoObject).where(
            OntoObject.type_slug == TYPE_REVISION, OntoObject.key == new)
            .execution_options(populate_existing=True))).scalar_one_or_none()
        if there is None:
            # 같은 개정이다 — key 만 바꾼다
            for e in (await db.execute(select(OntoRelation).where(
                    OntoRelation.relation == REL_OF, OntoRelation.source == SOURCE_SELF,
                    OntoRelation.src_type == TYPE_REVISION, OntoRelation.src_key == old))).scalars().all():
                await db.delete(e)
            rev.key = new
            rev.keyed_at = stamp
            rev.label = f"{to_key} {code}"
            rev.properties = {**props, "task": to_key}
            rev.previous_keys = list(dict.fromkeys([*(rev.previous_keys or []), old]))
            await db.flush()
            await _edge(db, REL_OF, TYPE_REVISION, new, TYPE_TASK, to_key)
            moved = await _repoint(db, old, new, incoming_only=False)
            done["revisions"] += 1
        else:
            # B 에 같은 판이 있다 — 리포트와 「이것을 앞 판으로 둔 선」 만 그리로. A 쪽 개정은 비활성.
            if there.deleted:
                there.deleted, there.merged_into, there.keyed_at = False, None, stamp
            # ★사람이 정한 것은 남는다(재검토 11-14 F-01 · F-02). 차례가 요점이다 — 옛 선에 적기 → 남는 판의 칸 → 앞 판 선 → 선 옮기기.
            tp = dict(there.properties or {})
            mine_manual, there_manual = props.get("rev_source") == "manual", tp.get("rev_source") == "manual"
            if mine_manual != there_manual:
                # 한쪽만 사람 판 — 선이 섞이기 전에 기계 판 쪽의 옛 선에 기계가 이었다고 적는다. 남는 판은 어느 쪽이든 사람 판이 된다
                await _stamp_old_machine_lines(db, new if mine_manual else old)
            # 둘 다 사람 판이면 남는 판의 칸이 그대로 남는다 — 접힌 판의 메모는 그 행에 남아 쓴 사람 · 관리자만 본다(12-03 「그대로」)
            if mine_manual and not there_manual:
                for k in ("rev_source", "decided_by", "decided_at"):
                    if props.get(k) is not None:
                        tp[k] = props[k]
                if props.get("note") is not None:
                    # 메모는 쓴 사람(`note_by`)과 한 벌로 옮긴다 — 쓴 사람이 안 적힌 옛 메모면 남는 판의 쓴 사람도 걷는다(그 메모를
                    # 남는 판에 적힌 사람이 쓴 것으로 읽지 않게 — 쓴 사람을 모르는 메모는 시스템 관리자만 본다)
                    tp["note"] = props["note"]
                    if props.get("note_by") is not None:
                        tp["note_by"] = props["note_by"]
                    else:
                        tp.pop("note_by", None)
            if props.get("model") and not tp.get("model"):
                tp["model"] = props["model"]
            # 남는 판에도 옮긴 줄을 적는다 — 누가 · 왜(관리자 메모) 접었는지가 접힌 판(숨은 행)에만 남았다(다음 판 목록 11-15). 보이는 칸은 접힌
            # 판의 것과 같다(누른 사람은 그 사람 · 시스템 관리자만 — 라우트)
            tp["moves"] = [*(tp.get("moves") or []), note]
            there.properties = tp
            prev, own = await _prev_of(db, old), await _prev_of(db, new)
            if prev and going.get(prev, prev) != going.get(own, own):
                if own or prev == new or new in await _ancestors(db, prev):
                    # 남는 판에 다른 앞 판이 있거나 이으면 줄이 돈다 — 잇지 않고 알린다(끊은 줄과 같은 자리로 돌려준다)
                    done["dropped"].append(f"{old} → {prev}")
                else:
                    await _edge(db, REL_SUPERSEDES, TYPE_REVISION, new, TYPE_REVISION, prev)
            moved = await _repoint(db, old, new, incoming_only=True)
            rev.properties = props
            rev.deleted, rev.merged_into = True, new
            await db.flush()
            done["collapsed"] += 1
        done["reports"] += moved["reports"]
        done["edges"] += moved["edges"]
        done["dropped"] += moved["dropped"]
    res = await db.execute(update(OntoAlias).where(
        OntoAlias.type_slug == TYPE_TASK, OntoAlias.key == from_key, *_keyed_window(OntoAlias.keyed_at, before, since))
        .values(key=to_key, keyed_at=stamp))
    done["aliases"] = int(res.rowcount or 0)
    await db.flush()
    return done


async def _lock_aliases_nowait(db, key: str) -> None:
    """이 과제를 가리키는 별칭 행을 기다리지 않고 잠근다 — 누름(wait=False)이 마지막 별칭 고침에서 그 행을 고치는 중인 트랜잭션(별칭
    붙이기 · 떼기)을 기다리지 않게(F-08 의 남은 자리 — 다음 판 목록 11-15). 못 잠그면 그 저장점만 되감고 `ReportsBusy`."""
    try:
        async with db.begin_nested():
            await db.execute(select(OntoAlias.id).where(OntoAlias.type_slug == TYPE_TASK, OntoAlias.key == key)
                             .with_for_update(nowait=True))
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03":          # lock_not_available
            raise ReportsBusy("누가 지금 그 과제의 별칭을 고치는 중입니다") from exc
        raise


async def merged_tasks(db) -> list[dict]:
    """허브에서 합쳐졌거나(`merged_into`) 다른 타입으로 옮겨졌는데(`moved_to`) 우리 것(개정 · 별칭)이 아직 옛 과제에 매달린 것 — 관리자에게
    알리는 목록. 합침은 「B 로 옮기기」 를 누를 수 있고(`movable`), 옮김은 사람이 그쪽 과제로 다시 확정한다(사용자 결정 11-30).
    ★그 과제의 key 가 허브가 바꾼 옛 이름(A → B)을 다시 쓴 것이면, 그 이름 바뀜을 처음 받은 때보다 먼저 A 로 생긴 판 · 별칭은 세지 않는다 —
    원래 A 의 것이라 받기 반영이 B 로 옮긴다(옮기기도 같은 것만 옮긴다 — `move_merged_task`, 사용자 결정 12-04 「판이 만들어진 때로
    가른다」). 예전엔 이름 바뀜과 합친 재사용이 받기 한 번 사이에 함께 오면 원래 A 의 판이 「합친 과제 A → C」 로 떴고 옮기기가 C 로 보냈다."""
    gone = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == TYPE_TASK, OntoObject.source == SOURCE_HUB, OntoObject.deleted.is_(True),
        OntoObject.hidden.is_(False), or_(OntoObject.merged_into.isnot(None), OntoObject.moved_to.isnot(None))))).scalars().all()
    if not gone:
        return []
    keys = {g.key for g in gone}
    renames = await _task_renames(db, keys)

    def stays(task: str, at) -> bool:     # 이름 바뀜의 것(그 짝을 처음 받기 전에 생긴 것)이 아니다 — 이 과제에 남는다
        return not (task in renames and at < renames[task][1])

    revs: dict[str, list[str]] = {}
    for k, props, at in (await db.execute(select(OntoObject.key, OntoObject.properties, _rev_keyed()).where(
            OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF,
            OntoObject.deleted.is_(False)))).all():
        task = str((props or {}).get("task") or "")
        if task in keys and stays(task, at):
            revs.setdefault(task, []).append(k)
    aliases: dict[str, int] = {}
    for a, at in (await db.execute(select(OntoAlias.key, OntoAlias.keyed_at).where(
            OntoAlias.type_slug == TYPE_TASK, OntoAlias.key.in_(sorted(keys))))).all():
        if stays(a, at):
            aliases[a] = aliases.get(a, 0) + 1
    out = []
    for g in sorted(gone, key=lambda x: x.key):
        mine = sorted(revs.get(g.key, []))
        if not mine and not aliases.get(g.key):
            continue
        reports = 0
        if mine:
            reports = len((await db.execute(select(OntoRelation.id).where(
                OntoRelation.relation == REL_MEASURED, OntoRelation.dst_type == TYPE_REVISION,
                OntoRelation.dst_key.in_(mine), OntoRelation.deleted.is_(False)))).all())
        if g.merged_into:
            into, end = await _merge_end(db, g.merged_into)
        else:
            into = g.key
            end = (await db.execute(select(OntoObject).where(
                OntoObject.type_slug == g.moved_to, OntoObject.key == g.key,
                OntoObject.source == SOURCE_HUB))).scalar_one_or_none()
        out.append({"key": g.key, "label": g.label, "merged_into": g.merged_into,
                    "moved_to": None if g.merged_into else g.moved_to, "movable": bool(g.merged_into), "into": into,
                    "into_label": end.label if end is not None else None,
                    "into_active": bool(end is not None and not end.deleted),
                    "revisions": mine, "reports": reports, "aliases": aliases.get(g.key, 0)})
    return out


async def move_merged_task(db, key: str, *, by: str = "", note: str = "") -> dict:
    """관리자가 누른 「B 로 옮기기」 — 허브가 합친 과제(A)의 우리 것을 합쳐진 곳(끝까지 따라간 B)으로.

    받는 곳은 허브가 정한 것뿐이다 — 고를 칸을 두지 않는다(사람이 고르는 것은 「옮길까」 이지 「어디로」 가 아니다).
    누름은 **기다리지 않는다** — 그 과제의 리포트 · 판을 다른 트랜잭션이 쥐고 있거나 옮길 판이 그새 달라졌으면 아무것도 옮기지 않고
    `busy` 로 돌려준다(까닭은 `detail` 에 일어난 그대로 — 재검토 11-14 F-08, 예전엔 끝없이 기다리거나 일어나지 않은 까닭을 댔다).
    """
    row = await _hub_task(db, (key or "").strip())
    if row is not None and row.deleted and row.moved_to and not row.merged_into and not row.hidden:
        return {"ok": False, "error": "moved_type", "moved_to": row.moved_to,
                "detail": f"허브가 {key!r} 를 다른 타입({row.moved_to})으로 옮겼습니다 — 우리 개정은 과제(plm_task)에만 매달려 한 번에 옮기지 "
                          "않습니다. 그쪽의 맞는 과제로 판을 다시 확정하거나(set_report_revision) 별칭을 고치십시오(confirm_task_alias)"}
    if row is None or not row.deleted or not row.merged_into or row.hidden:
        return {"ok": False, "error": "not_merged", "detail": f"{key!r} 는 허브에서 합쳐진 과제가 아닙니다"}
    into, end = await _merge_end(db, row.merged_into)
    if end is None or end.deleted:
        return {"ok": False, "error": "target_gone", "into": into,
                "detail": f"합쳐진 곳 {into!r} 도 허브에 살아 있지 않습니다 — 옮길 곳이 없습니다"}
    # 이 key 가 허브가 바꾼 옛 이름을 다시 쓴 것이면 그 이름 바뀜을 처음 받은 때부터 생긴 것만 — 앞의 것은 이름 바뀜의 것이다(받기 반영이
    # 옮긴다 · 목록 `merged_tasks` 와 같은 규칙, 사용자 결정 12-04)
    renamed = (await _task_renames(db, [row.key])).get(row.key)
    got = await move_task_revisions(db, row.key, into, by=by, reason=MOVE_MERGE + (f" — {note}" if note else ""),
                                    wait=False, since=renamed[1] if renamed else None)
    if got["deferred"]:
        return {"ok": False, "error": "busy", "into": into,
                "detail": f"{got['detail']}. 잠시 뒤 다시 누르십시오"}
    return {"ok": True, **got}


async def reflect_after_sync(db) -> dict:
    """층 2 — 받은 사본만 읽고 이 플랫폼의 것에 반영한다(받기 한 번마다 `plm_sync.sync_once` 가 부른다).

    ① 과제 식별자 바뀜 — 우리 개정 · 별칭을 새 key 로 저절로 옮긴다. ★그 이름 바뀜을 처음 받은 때보다 먼저 옛 key 로 생긴 것만이다
    (`_task_renames` — 사용자 결정 12-04 「판이 만들어진 때로 가른다」). 허브가 옛 key 를 다시 썼으면 그 뒤에 생긴 것은 재사용의 것으로
    남는다 — 재사용이 살아 있든 · 합쳐지거나 옮겨졌든(③ 이 센다) · 잠깐 안 보이거나 그만 썼든 · 그냥 지워졌든 같다.
    ② 모델 식별자 바뀜 — 개정의 `model` 칸을 가림(`renamed_keys` — 그 옛 key 를 다시 쓴 산 모델이 있으면 고쳐 쓰지 않는다)으로 고쳐 쓴다.
    때로 가르지 않는다 — 한계(사용자 결정 12-05 D2 「그대로 두고 적는다」): 재사용 모델로 정한 판도 그 재사용이 잠깐 안 보이거나 그만
    쓰면 그 사이의 반영이 새 이름으로 고쳐 쓰고, 재사용이 돌아와도 되돌리지 않는다.
    ③ 합쳐진 과제 — **옮기지 않고 센다**(실행 기록 · 관리 화면이 띄운다). ④ 코어 다리 끝의 식별자 바뀜 — 리포트의 사람 다리 선
    (`maps_to` · `indicates` · `follows_method`)의 끝을 새 key 로 옮긴다(사용자 결정 D10 ② — 같은 것이다. 지워지거나 합쳐진 끝은
    옮기지 않고 보기가 `dst_state` 로 말한다 — `bridges.follow_renamed_ends`). ★① 과 같은 규칙이다 — 그 이름 바뀜을 처음 받기 전에 그
    끝을 얻은 선만 옮기고(`keyed_at` — 사용자 결정 12-04 「같은 규칙으로」), 허브가 옛 key 를 다시 쓴 뒤 그 key 로 확정한 선은 남는다.
    ①(과제) · ④(다리 끝)는 이름 바뀜을 받은 차례로 옮긴다. 매번 전체 대조다(키트 §6 — 수만 건 이하면 그것이 가장 단순하고 틀릴 일이
    적다). 옮길 것이 없으면 아무것도 쓰지 않는다.
    ★④ 가 다리 정의(파일)를 못 읽거나 그 선을 못 찾으면 ④ 만 건너뛰고 ① ~ ③ 은 돈다 — 로그에 남기고 결과의 `bridge_ends_error`(짧은
    꼴)에 적는다(받기 실행 기록이 「확인 필요」 로 알린다 — `plm_sync`). 다리 하나가 과제 이름 바뀜 반영 전체를 막으면 안 된다(다시 붙일
    때의 `bridges.keep_on_reattach` 와 같은 자세 — 검토 rv_beta2). 다음 받기가 다시 본다.
    ★① · ④ 앞에서 옮길 선의 리포트 행을 한꺼번에 잠그며 기다리는 것은 `REFLECT_LOCK_TIMEOUT`(10초)까지다 — 넘기면 ① · ④ 를 통째로 미룬다
    (`deferred` 는 이름이 바뀐 과제 수 · 다리 끝이 있었으면 `bridge_ends_error` — 사용자 결정 12-03 P-03). ② · ③ 은 돈다. 과제마다 미룰
    때(그 과제의 리포트를 누가 쥐었다)는 그 옛 key 로 바뀐 짝도 함께 미룬다(적대 검토 RVQ4). ★미루는 동안 원래 판 · 선에 더해진 것(같은
    코드로 새로 이어진 리포트 · 다시 확정한 별칭 · 같은 다리 짝의 다시 확정)은 다음 반영이 원래 판 · 선과 함께 새 key 로 옮긴다 — 그대로
    둔다(사용자 결정 12-05 D3).
    """
    from app.modules.reports import bridges          # 다리가 이 모듈을 읽는다 — 여기서는 부를 때 읽는다(돌아 읽기를 피한다)
    out: dict[str, Any] = {"renamed": 0, "revisions": 0, "collapsed": 0, "reports": 0, "aliases": 0,
                           "models": 0, "dropped": [], "merged_waiting": 0, "deferred": 0}
    # 이름 바뀜을 받은 차례(처음 받은 때)로 옮긴다 — 다른 과제가 옛 이름으로 바뀌면(A → B 뒤에 X → A) A 의 것이 먼저 B 로 가야 X 의 것이
    # A 로 올 때 원래 A 의 판에 접히지 않는다(예전 key 차례로는 X 가 A 보다 앞이면 그렇게 접혀 함께 B 로 갔다 — 사용자 결정 12-04 「좁힌다」)
    pairs = sorted(((old, new, seen) for old, (new, seen) in (await _task_renames(db)).items()), key=lambda p: (p[2], p[0]))
    try:
        async with db.begin_nested():               # 읽기뿐 — DB 에서 깨져도 이 저장점만 되감고 나머지 반영은 돈다
            ends = await bridges.renamed_human_ends(db)
    except Exception as exc:                        # noqa: BLE001 — 다리 정의 하나가 층 2 반영 전체를 막으면 안 된다
        logger.exception("코어 다리 사람 선의 끝 옮기기를 건너뛴다 — 다리 정의 · 선을 못 읽었다(과제 · 모델 반영은 그대로 돈다)")
        out["bridge_ends_error"] = short_error(exc)
        ends = []
    # 옛 key 에 아직 우리 것(살아 있는 개정 · 별칭) 가운데 이름 바뀜을 처음 받기 전에 생긴 것이 매달린 짝만 옮긴다 — 미루면 이것들만 미룬
    # 것이다. 그 뒤에 생긴 것은 다시 쓴 옛 key 의 것이라 셈에도 넣지 않는다
    names: list[str] = []
    pending: set[str] = set()
    if pairs:
        to = {old: (new, seen) for old, new, seen in pairs}
        for k, props, at in (await db.execute(select(OntoObject.key, OntoObject.properties, _rev_keyed()).where(
                OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF, OntoObject.deleted.is_(False),
                OntoObject.properties["task"].astext.in_(sorted(to))))).all():
            old = str((props or {}).get("task") or "")
            if old in to and at < to[old][1]:
                names += [k, revision_key(to[old][0], _rev_code(k, props))]
                pending.add(old)
        pending |= {a for a, at in (await db.execute(select(OntoAlias.key, OntoAlias.keyed_at).where(
            OntoAlias.type_slug == TYPE_TASK, OntoAlias.key.in_(sorted(to))))).all() if at < to[a][1]}
    renamed = [(old, new, seen) for old, new, seen in pairs if old in pending]
    if renamed or ends:
        # 옮길 선이 달린 리포트 행을 **한꺼번에 · 한 번** 먼저 잠근다(아직 판 이름을 쥐지 않았다 — 기다려도 된다). 과제마다 옮기는 동안
        # 그새 새로 이어진 리포트는 기다리지 않고(이 잠금 뒤다 — id 차례 밖이다) 그 과제를 미룬다 — `deferred`, 다음 받기가 옮긴다(재검토 rr5 ·
        # 최종 검토 12-04).
        # 판은 열만 읽는다 — 정체 맵에 옛 판 객체를 남기지 않는다(옮기기가 잠근 뒤 새로 읽는다). 옮겨 갈 자리의 판(새 key)에 이어진
        # 리포트도 함께 잠근다 — 접으면 그 판의 옛 선에도 적는다(`move_task_revisions` 의 잠금 차례 ①과 같은 범위). 끝의 key 가 바뀐
        # 다리 사람 선의 리포트도 같은 문장으로 잠근다(두 문장으로 나눠 잠그면 다른 길과 차례가 엇갈린다).
        # ★기다림에 한도를 둔다(`REFLECT_LOCK_TIMEOUT` — 사용자 결정 12-03 P-03). 이 반영은 받기의 마지막 트랜잭션 안이고 받기 잠금을 쥔
        # 채라, 리포트를 오래 쥔 손 하나가 그동안 반입 뒤 잇기 · 일괄 적용 · 합친 과제 옮기기를 모두 busy 로 묶었다. 한도를 넘기면 이번
        # 받기의 이름 바뀜 옮기기 · 다리 끝 옮기기를 통째로 미룬다(`deferred` · `bridge_ends_error`) — 다음 받기가 다시 본다.
        try:
            async with db.begin_nested():       # 한도를 넘기면 이 저장점만 되감긴다(그 안의 한도 설정도 함께)
                await db.execute(text("select set_config('lock_timeout', :v, true)"), {"v": REFLECT_LOCK_TIMEOUT})
                await lock_reports(db, [*await _reports_on(db, names), *{rid for _, rid in ends}])
            await db.execute(text("set local lock_timeout to default"))     # 뒤의 잠금(판 이름 · 줄)은 예전처럼 기다린다
            # 이제부터 이 트랜잭션은 리포트를 기다리지 않는다 — 옮기기가 그새 이어진 리포트(id 가 더 작을 수 있다)를 만나면 그 과제를
            # 미룬다(`lock_reports` — 기다리면 id 차례가 깨져 세션 지우기와 교착했다, 최종 검토 12-04)
            db.info[_REPORTS_FIRST] = weakref.ref(db.sync_session.get_transaction())
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) != "55P03":              # lock_not_available — 한도를 넘겼다
                raise
            logger.warning("층 2 반영 — 리포트 행을 %s 안에 잠그지 못해 이번 받기의 옮기기를 미룬다(과제 %d · 다리 끝 %d)",
                           REFLECT_LOCK_TIMEOUT, len(pending), len(ends))
            # 미룬 수는 이번 받기에서 옮길 것이 있던 과제만 — 이미 다 옮긴 옛 이름 바뀜까지 세어 알림이 부풀었다(최종 검토 12-04)
            out["deferred"] = len(pending)
            if ends:
                out["bridge_ends_error"] = (f"리포트 행을 {REFLECT_LOCK_TIMEOUT} 안에 잠그지 못했습니다 — 누가 그 리포트를 고치는 중이라 "
                                            "이번 받기는 미뤘습니다")
            renamed, ends = [], []
    if ends:
        moved = await bridges.follow_renamed_ends(db, [i for i, _ in ends])     # 판 이름을 쥐기 전에 — 잠근 뒤 다시 읽고 옮긴다
        if moved:
            logger.info("코어 다리 사람 선 %d 개의 끝을 허브가 바꾼 key 로 옮겼다", moved)
    waiting: set[str] = set()                   # 이번 반영에서 미룬 이름 바뀜의 옛 key
    for old, new, seen in renamed:
        if new in waiting:
            # 미룬 이름 바뀜의 옛 key 로 바뀐 짝(A → B 를 미뤘는데 X → A)도 함께 미룬다 — 돌리면 X 의 판이 아직 A 에 있는 원래 판에 접혀 다음
            # 반영이 둘을 함께 B 로 옮겼다(적대 검토 RVQ4). 다음 받기가 받은 차례대로 둘 다 옮긴다
            out["deferred"] += 1
            waiting.add(old)
            continue
        got = await move_task_revisions(db, old, new, reason=MOVE_RENAME, before=seen)
        if got["deferred"]:
            out["deferred"] += 1
            waiting.add(old)
            continue
        if got["revisions"] or got["collapsed"] or got["aliases"]:
            out["renamed"] += 1
        for k in ("revisions", "collapsed", "reports", "aliases"):
            out[k] += got[k]
        out["dropped"] += got["dropped"]
    models = await renamed_keys(db, TYPE_MODEL)
    if models:
        # 고칠 판을 칸만 읽어 고르고 그 판 이름을 쥔 뒤 **새로 읽어** 고친다 — 예전엔 이름 잠금 없이 판을 통째로 읽어 두고 고쳐, 그새 같은 판을
        # 확정한 사람의 칸(메모 · 확정한 사람)을 옛 사본으로 덮었다(재검토 11-14 P-04). 판 이름을 쥔 길은 이름 뒤에 아무것도 기다리지 않아
        # (앞 판 줄 잠금은 이름 앞이다) 여기서 기다려도 돌지 않는다
        keys = sorted(k for k, props in (await db.execute(select(OntoObject.key, OntoObject.properties).where(
            OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF))).all()
            if str((props or {}).get("model") or "") in models)
        if keys:
            await lock_revision_names(db, keys)
            for r in (await db.execute(select(OntoObject).where(
                    OntoObject.type_slug == TYPE_REVISION, OntoObject.source == SOURCE_SELF, OntoObject.key.in_(keys))
                    .execution_options(populate_existing=True))).scalars().all():
                was = str((r.properties or {}).get("model") or "")
                if was in models:
                    r.properties = {**(r.properties or {}), "model": models[was]}
                    out["models"] += 1
            await db.flush()
    out["merged_waiting"] = len(await merged_tasks(db))
    return out
