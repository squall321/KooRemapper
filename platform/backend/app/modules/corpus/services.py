# 전사 코퍼스 통계 — 개인 식별 없이 '조직이 무엇을 어떻게 모델링해 왔는가'만 집계한다.
"""왜 집계를 따로 두는가.

세션·파일·잡은 전부 user_id 스코프라, 게이트웨이 서비스 계정으로 조회하는 심의는
아무것도 못 본다(세션 12·K파일 25건이 있는데 0건, 2026-08-17 실측). 그렇다고 남의
모델 내용을 열어 줄 수는 없다.

그래서 '내용'이 아니라 '분포'를 낸다 — 세션명·파일명·소유자를 담지 않고 수치와
표준 키워드(물성 카드·오퍼레이션 이름)만 낸다. 개인을 식별하지 않으므로 시야 배선
(신원 전달) 없이도 지금 붙고, 심의는 "일반적으로" 대신 "우리 조직은 이렇게" 를 말할 수 있다.

표본이 적으면 분포가 오해를 부르므로 모든 응답에 모집단 크기(n)를 함께 낸다.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ImpactCase, ImpactReport, Job, Session, SessionFile
from app.reports import headline

# 물성·요소·접촉 계열만 센다. *NODE/*ELEMENT 같은 구조 키워드는 모든 덱에 있어 정보가 없다.
_PREFIX_MATERIAL = "*MAT_"
_PREFIX_SECTION = "*SECTION_"
_PREFIX_CONTACT = "*CONTACT_"
NUMBER = re.compile(r"\d+(?:[.,]\d+)*(?:[eE][+-]?\d+)?")


# 집계는 meta 를 통째로 읽지 않는다 — 재는 칸만 JSON 경로(meta -> '칸')로 읽는다(사용자 결정 12-05 「필요한 칸만 읽기」 — 덱 하나의 meta 에는
# modelmeta(파트마다의 메트릭 · 접촉 연결)까지 실려 파트 수만큼 커지고, 화면은 방문마다 세 집계를 부른다). meta 가 객체가 아니거나(JSON null ·
# 배열 · 글 · 수) 칸이 없으면 그 값은 NULL(None)로 온다 — 통째로 읽어 isinstance(dict) · .get 으로 거르던 것과 같은 답이다. 행은 예전처럼 meta 가
# SQL NULL 이 아닌 것 모두다(n_files_scanned — JSON null 은 SQL NULL 이 아니다 · 워커가 meta=None 으로 넣은 산출 파일이 그 꼴). 차례(ORDER BY)도
# 예전처럼 주지 않는다(동률인 카드의 차례는 행을 읽은 차례다). 옛 꼴과 답이 같은지는 tests/test_corpus_paths.py 가 묶는다.
_HAS_META = SessionFile.meta.isnot(None)


def _kw(kc: Any) -> dict:
    """session_files.meta 의 keyword_counts(그 칸만 읽어 온 값). 형식이 다르면 빈 dict(집계가 멈추지 않게)."""
    return kc if isinstance(kc, dict) else {}


async def corpus_summary(db: AsyncSession) -> dict:
    """모델 규모 감각 — 몇 개를 얼마나 크게 다루는 조직인가."""
    n_sessions = (await db.execute(select(func.count()).select_from(Session))).scalar_one()
    n_files = (await db.execute(select(func.count()).select_from(SessionFile))).scalar_one()
    n_jobs = (await db.execute(select(func.count()).select_from(Job))).scalar_one()

    rows = (await db.execute(
        select(SessionFile.meta["nodes"], SessionFile.meta["elements"], SessionFile.meta["parts"]).where(_HAS_META))).all()
    nodes, elems, parts = [], [], []
    for row in rows:
        for v, bucket in zip(row, (nodes, elems, parts)):
            if isinstance(v, (int, float)) and v > 0:
                bucket.append(int(v))

    def _dist(vals: list[int]) -> dict:
        if not vals:
            return {"n": 0}
        s = sorted(vals)
        return {"n": len(s), "min": s[0], "median": s[len(s) // 2], "max": s[-1], "total": sum(s)}

    return {
        "sessions": n_sessions,
        "files": n_files,
        "jobs": n_jobs,
        "mesh_scale": {"nodes": _dist(nodes), "elements": _dist(elems), "parts": _dist(parts)},
        "note": "전사 집계(개인 식별 없음). 소유자·세션명·파일명은 담지 않습니다.",
    }


async def material_usage(db: AsyncSession, limit: int = 30) -> dict:
    """물성 카드별 사용 모델 수.

    시험 계획의 우선순위 근거가 '민감도 추정'에서 '실사용 빈도'로 바뀌는 지점이다 —
    어떤 물성 모델이 실제로 몇 개 덱에 들어가 있는지는 추정이 아니라 조회다.
    """
    rows = (await db.execute(select(SessionFile.meta["keyword_counts"]).where(_HAS_META))).scalars().all()
    files_with = 0
    per_file: Counter[str] = Counter()   # 이 카드가 등장한 '파일 수'(카드 개수가 아니라)
    occurrences: Counter[str] = Counter()
    for kc in rows:
        kws = _kw(kc)
        seen = {k for k in kws if k.startswith(_PREFIX_MATERIAL)}
        if seen:
            files_with += 1
        for k in seen:
            per_file[k] += 1
            try:
                occurrences[k] += int(kws.get(k) or 0)
            except (TypeError, ValueError):
                pass
    items = [
        {"card": k, "files": c, "occurrences": occurrences.get(k, c)}
        for k, c in per_file.most_common(limit)
    ]
    return {
        "n_files_scanned": len(rows),
        "n_files_with_material": files_with,
        "materials": items,
        "note": "files = 이 카드가 등장한 K파일 수. 물성 확보 우선순위의 실사용 근거로 씁니다.",
    }


async def operation_usage(db: AsyncSession) -> dict:
    """오퍼레이션 실행 이력 — 조직이 실제로 쓰는 전처리 관행."""
    rows = (await db.execute(
        select(Job.operation, Job.status, func.count()).group_by(Job.operation, Job.status)
    )).all()
    agg: dict[str, dict] = {}
    for op, status, cnt in rows:
        e = agg.setdefault(op, {"operation": op, "total": 0, "succeeded": 0, "failed": 0, "other": 0})
        e["total"] += cnt
        if status == "succeeded":
            e["succeeded"] += cnt
        elif status in ("failed", "canceled"):
            e["failed"] += cnt
        else:
            e["other"] += cnt
    items = sorted(agg.values(), key=lambda e: -e["total"])
    return {
        "n_jobs": sum(e["total"] for e in items),
        "operations": items,
        "note": "실행 이력 기준. 카탈로그에 있으나 한 번도 안 쓴 오퍼레이션은 여기 없습니다.",
    }


async def section_contact_usage(db: AsyncSession, limit: int = 20) -> dict:
    """요소 정식(*SECTION_)·접촉(*CONTACT_) 사용 분포 — 해석 설계의 관행 근거."""
    rows = (await db.execute(select(SessionFile.meta["keyword_counts"]).where(_HAS_META))).scalars().all()
    sec: Counter[str] = Counter()
    con: Counter[str] = Counter()
    for kc in rows:
        kws = _kw(kc)
        for k in kws:
            if k.startswith(_PREFIX_SECTION):
                sec[k] += 1
            elif k.startswith(_PREFIX_CONTACT):
                con[k] += 1
    return {
        "n_files_scanned": len(rows),
        "sections": [{"card": k, "files": c} for k, c in sec.most_common(limit)],
        "contacts": [{"card": k, "files": c} for k, c in con.most_common(limit)],
    }


def recurring(rows: list[list]) -> list[dict]:
    """리포트마다의 소견 → 되풀이되는 갈래 열 가지(여러 리포트에 나온 것부터). 아는 소견은 갈래 이름으로 모으고, 나머지는 제목에서 파트 머리
    (「Part 3 (이름): 」)를 떼고 숫자를 N 으로 바꾼다 — 값만 다른 줄이 하나로 모이고, 남의 모델의 파트 이름이 전사 집계에 실리지 않는다."""
    out: dict[str, dict] = {}
    for findings in rows:
        seen = set()
        for g in headline.group_findings(findings):
            part = headline.PART.match(g["title"])
            t = NUMBER.sub("N", g["title"][part.end():] if part and part[1] else g["title"]).strip()[:80]
            if not t:
                continue
            k = out.setdefault(t, {"title": t, "severity": g["severity"], "reports": 0, "count": 0})
            k["severity"] = min(k["severity"], g["severity"], key=lambda s: headline.RANK.get(s, 2))
            k["reports"] += t not in seen
            k["count"] += g["count"]
            seen.add(t)
    return sorted(out.values(), key=lambda k: (-k["reports"], -k["count"], k["title"]))[:10]


async def report_corpus(db: AsyncSession) -> dict:
    """해석 결과 분포 — 어떤 실패모드가 반복되는가.

    리포트가 아직 없으면 0 을 그대로 낸다. '없다'와 '조회 못 했다'는 다르고,
    심의가 그 차이를 알아야 근거 없이 단정하지 않는다.
    """
    n_rep = (await db.execute(select(func.count()).select_from(ImpactReport))).scalar_one()
    n_case = (await db.execute(select(func.count()).select_from(ImpactCase))).scalar_one()
    kinds = (await db.execute(
        select(ImpactReport.kind, func.count()).group_by(ImpactReport.kind)
    )).all()

    sev: Counter[str] = Counter()
    rows = [] if not n_rep else [f for f in (await db.execute(
        select(ImpactReport.findings).where(ImpactReport.findings.isnot(None)))).scalars().all() if isinstance(f, list)]
    for f in (x for row in rows for x in row if isinstance(x, dict)):
        sev[str(f.get("severity") or "UNKNOWN").upper()] += 1

    return {
        "reports": n_rep,
        "cases": n_case,
        "by_kind": [{"kind": k, "reports": c} for k, c in kinds],
        "findings_by_severity": dict(sev),
        "frequent_findings": recurring(rows),
        "note": ("해석 결과 리포트가 아직 없습니다." if not n_rep else
                 "전사 집계. 반복되는 findings 는 설계 규칙 후보입니다."),
    }
