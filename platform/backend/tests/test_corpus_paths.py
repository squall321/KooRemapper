# 코퍼스 집계 셋(summary · materials · sections-contacts)이 meta 를 통째로 읽지 않고 재는 칸만 읽어도 답이 그대로인지 — 옛 꼴(통째 읽기)을 본으로 견준다
"""사용자 결정 12-05 「필요한 칸만 읽기」 — 응답은 바이트까지 그대로.

고치기 전 빨강이 아니라 「같음」 시험이다. 옛 함수(통째 읽기)를 여기 본으로 남기고, 변형을 다 넣은 표본에서 새 함수와 답을 견준다(틀린 경로 ·
행 거르기 · 차례를 넣는 변이가 빨개진다). 집계는 표 전체를 훑으므로(다른 시험 · 워커의 행도 든다) 한 트랜잭션(REPEATABLE READ — 한 장면)에서
행을 넣고 두 쪽을 부른 뒤 되돌린다 — 커밋하지 않으니 남의 눈에 보이지 않고 치울 것도 없다.
"""
from __future__ import annotations

import json
import re
import sys
import uuid
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import event, func, null, select, text
from sqlalchemy.dialects.postgresql import JSONB

from app.database import engine
from app.models import Job, Session, SessionFile, User
from app.modules.corpus import services as svc

pytestmark = pytest.mark.asyncio(loop_scope="session")

ALL = 10 ** 9                    # 서비스 함수에는 상한이 없다(라우트가 200 으로 묶는다) — 꼬리표 카드가 잘리지 않게 다 받는다
_UNSET = object()                # meta 를 아예 주지 않는 행(SQL NULL)
ROW_MARKED = ("plain", "bools", "floats", "zero_neg", "num_strings", "huge", "nested", "big")     # 행마다 하나뿐인 카드를 다는 행


# ── 본 — 고치기 전 꼴(meta 통째 읽기 · c85d5f2a 의 services.py). 고치지 않는다 — 새 함수가 이것과 같아야 한다(note 글은 견주지 않는다)
def _ref_kw(meta):
    if not isinstance(meta, dict):
        return {}
    kc = meta.get("keyword_counts")
    return kc if isinstance(kc, dict) else {}


async def _ref_rows(db):
    return (await db.execute(select(SessionFile.meta).where(SessionFile.meta.isnot(None)))).scalars().all()


async def ref_summary(db) -> dict:
    n_sessions = (await db.execute(select(func.count()).select_from(Session))).scalar_one()
    n_files = (await db.execute(select(func.count()).select_from(SessionFile))).scalar_one()
    n_jobs = (await db.execute(select(func.count()).select_from(Job))).scalar_one()
    nodes, elems, parts = [], [], []
    for m in await _ref_rows(db):
        if not isinstance(m, dict):
            continue
        for key, bucket in (("nodes", nodes), ("elements", elems), ("parts", parts)):
            v = m.get(key)
            if isinstance(v, (int, float)) and v > 0:
                bucket.append(int(v))

    def _dist(vals):
        if not vals:
            return {"n": 0}
        s = sorted(vals)
        return {"n": len(s), "min": s[0], "median": s[len(s) // 2], "max": s[-1], "total": sum(s)}

    return {"sessions": n_sessions, "files": n_files, "jobs": n_jobs,
            "mesh_scale": {"nodes": _dist(nodes), "elements": _dist(elems), "parts": _dist(parts)}}


async def ref_materials(db, limit: int = 30) -> dict:
    rows = await _ref_rows(db)
    files_with = 0
    per_file: Counter = Counter()
    occurrences: Counter = Counter()
    for m in rows:
        kws = _ref_kw(m)
        seen = {k for k in kws if k.startswith("*MAT_")}
        if seen:
            files_with += 1
        for k in seen:
            per_file[k] += 1
            try:
                occurrences[k] += int(kws.get(k) or 0)
            except (TypeError, ValueError):
                pass
    items = [{"card": k, "files": c, "occurrences": occurrences.get(k, c)} for k, c in per_file.most_common(limit)]
    return {"n_files_scanned": len(rows), "n_files_with_material": files_with, "materials": items}


async def ref_sections(db, limit: int = 20) -> dict:
    rows = await _ref_rows(db)
    sec: Counter = Counter()
    con: Counter = Counter()
    for m in rows:
        kws = _ref_kw(m)
        for k in kws:
            if k.startswith("*SECTION_"):
                sec[k] += 1
            elif k.startswith("*CONTACT_"):
                con[k] += 1
    return {"n_files_scanned": len(rows),
            "sections": [{"card": k, "files": c} for k, c in sec.most_common(limit)],
            "contacts": [{"card": k, "files": c} for k, c in con.most_common(limit)]}


def _same(new: dict, ref: dict) -> None:
    """바이트까지 — 칸 차례도 견준다(note 는 읽는 길과 무관한 고정 글이라 뺀다)."""
    got = json.dumps({k: v for k, v in new.items() if k != "note"}, ensure_ascii=False)
    assert got == json.dumps(ref, ensure_ascii=False)


# ── 표본 — 변형을 다 넣는다. T 는 이 시험만의 꼬리표(카드 이름이 남의 행과 겹치지 않게)
def _sample(T: str) -> list[tuple[str, object]]:
    A, B, C, D, E, F, G = (f"*MAT_{T}_{x}" for x in "ABCDEFG")
    kc1 = {A: 3, B: "4", C: "x", f"*SECTION_{T}_S": 1, f"*CONTACT_{T}_K": 2, "*NODE": 10}
    kc2 = {A: 2.7, B: True, C: None, D: [1], f"*SECTION_{T}_S": "junk", f"*SECTION_{T}_T": 0, f"*SECTION_{T}_U": 4}
    kc3 = {A: -2, D: {}, E: " 5 ", F: 10 ** 20, G: "x", f"*mat_{T}_lower": 9, f"*CONTACT_{T}_K": None, f"*SECTION_{T}_V": 1}
    inner = {"nodes": 5, "elements": 5, "parts": 5, "keyword_counts": {A: 1, f"*SECTION_{T}_S": 1}}
    rows = [
        ("plain", {"nodes": 100, "elements": 50, "parts": 3, "keyword_counts": kc1}),
        ("bools", {"nodes": True, "elements": False, "parts": True, "keyword_counts": kc2}),         # bool 은 int 다 — True 는 1 로 센다
        ("floats", {"nodes": 2.9, "elements": 0.5, "parts": -3.2, "keyword_counts": kc3}),          # 0.5 는 0 으로 들어간다(int 로 깎는다)
        ("zero_neg", {"nodes": -5, "elements": 0, "parts": 0.0}),
        ("num_strings", {"nodes": "120", "elements": "1e3", "parts": " 7 "}),                       # 글로 된 수는 세지 않는다
        ("huge", {"nodes": 10 ** 30, "elements": 1e300, "parts": 2 ** 63}),
        ("nested", {"nodes": [5], "elements": {"n": 5}, "parts": None}),
        ("no_keys", {"bbox": [0, 1], "includes": ["a.k"]}),
        ("empty", {}),
        ("kc_list", {"nodes": 7, "keyword_counts": [A]}),
        ("kc_str", {"keyword_counts": A}),
        ("kc_num", {"keyword_counts": 3}),
        ("kc_null", {"keyword_counts": None}),
        ("kc_bool", {"keyword_counts": True}),
        ("kc_empty", {"keyword_counts": {}}),
        ("big", {"nodes": 9, "part_titles": [f"part {i} " + "x" * 60 for i in range(3000)], "keyword_counts": {A: 1}}),
        ("meta_list", [inner]),                     # dict 가 아닌 meta — 훑은 수에는 들고 집계에는 안 든다
        ("meta_str", json.dumps(inner)),            # JSON 글 안의 JSON
        ("meta_int", 5),
        ("meta_float", 2.5),
        ("meta_true", True),
        ("meta_false", False),
        ("meta_jnull_none", None),                  # ORM 에 None 을 그대로 준 꼴 — JSON null 로 들어간다(워커가 산출 파일을 이렇게 넣는다)
        ("meta_jnull_const", JSONB.NULL),
        ("meta_sqlnull_unset", _UNSET),             # SQL NULL — 훑은 수에 안 든다
        ("meta_sqlnull_const", null()),
    ]
    # 행마다 하나뿐인 카드 둘(파일 수 1 — 모두 동률) — 응답 안 차례가 행을 읽은 차례를 그대로 비춘다(차례를 바꾸는 변이를 잡는다)
    for i, (label, meta) in enumerate(rows):
        if label in ROW_MARKED:
            meta.setdefault("keyword_counts", {}).update({f"*SECTION_{T}_R{i:02d}": 1, f"*MAT_{T}_R{i:02d}": 1})
    return rows


async def _insert(db, T: str) -> str:
    u = User(email=f"corpus_{T.lower()}@kooremapper.test", password_hash="x", is_active=True)
    db.add(u)
    await db.flush()
    sid = ulid.new().str
    db.add(Session(id=sid, user_id=u.id, name=f"corpus-{T}", storage_path=f"corpus-test/{sid}"))
    await db.flush()
    for label, meta in _sample(T):
        kw = {} if meta is _UNSET else {"meta": meta}
        db.add(SessionFile(session_id=sid, filename=f"{label}.k", rel_path=f"corpus-test/{sid}/{label}.k", kind="input", size_bytes=1, **kw))
        await db.flush()            # 하나씩 — 넣은 차례가 표본 차례다
    # 둘째 행을 고쳐 새 자리로 보낸다 — 표가 놓인 차례가 id 차례와 달라져, 누가 ORDER BY 를 더하면 동률의 차례가 옛 꼴과 갈린다.
    # 셋째 행부터 다음 페이지로 넘어갔으면 새 자리도 앞 페이지라 차례가 그대로다 — 앞 페이지가 차서 갈릴 때까지 되풀이한다
    for _ in range(64):
        await db.execute(text("update session_files set size_bytes = size_bytes + 1 where session_id = :s and filename = 'bools.k'"), {"s": sid})
        if (await db.execute(text("select array_agg(id order by ctid) <> array_agg(id order by id) from session_files where session_id = :s"), {"s": sid})).scalar():
            break
    return sid


_BARE_META = re.compile(r"session_files\.meta(?!\s*(\[|->))")


def _reads_whole_meta(sql: str) -> bool:
    """고르는 칸 목록에 meta 가 통째로 있는가(WHERE 의 meta IS NOT NULL 은 읽는 양이 아니다 · 경로는 meta[…] 또는 meta -> … 로 나간다)."""
    return bool(_BARE_META.search(sql.split("FROM", 1)[0]))


class _Sql:
    """이 엔진으로 나간 SQL 을 모은다."""

    def __enter__(self):
        self.seen: list[str] = []
        self._fn = lambda conn, cursor, statement, parameters, context, executemany: self.seen.append(statement)
        event.listen(engine.sync_engine, "before_cursor_execute", self._fn)
        return self

    def __exit__(self, *exc):
        event.remove(engine.sync_engine, "before_cursor_execute", self._fn)


async def test_corpus_reads_only_the_keys_and_answers_the_same(db):
    T = uuid.uuid4().hex[:8].upper()
    try:
        await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})     # 한 장면 — 두 쪽 사이에 남이 넣은 행이 끼지 않게
        before = (await svc.corpus_summary(db), await svc.material_usage(db, limit=ALL), await svc.section_contact_usage(db, limit=ALL))
        sid = await _insert(db, T)

        # 표본이 DB 에 어떤 꼴로 들어갔는가 — None 을 준 행은 SQL NULL 이 아니라 JSON null 이다(훑은 수에 든다)
        kinds = dict((await db.execute(text(
            "select coalesce(jsonb_typeof(meta), 'SQL NULL'), count(*) from session_files where session_id = :s group by 1"), {"s": sid})).all())
        assert kinds == {"object": 16, "array": 1, "string": 1, "number": 2, "boolean": 2, "null": 2, "SQL NULL": 2}
        placed = [[r[0] for r in (await db.execute(text(
            f"select filename from session_files where session_id = :s order by {col}"), {"s": sid})).all()] for col in ("ctid", "id")]
        assert placed[0] != placed[1]       # 놓인 차례가 id 차례와 다르다(위 _insert 의 고침 — 새 자리가 앞일지 뒤일지는 DB 가 정한다)

        # ① 같음 — 옛 꼴과 바이트까지(상한 없이 · 기본 상한 · 작은 상한)
        with _Sql() as new_sql:
            summary = await svc.corpus_summary(db)
            mats = await svc.material_usage(db, limit=ALL)
            secs = await svc.section_contact_usage(db, limit=ALL)
        _same(summary, await ref_summary(db))
        _same(mats, await ref_materials(db, limit=ALL))
        _same(secs, await ref_sections(db, limit=ALL))
        for limit in (1, 3, 20, 30):
            _same(await svc.material_usage(db, limit=limit), await ref_materials(db, limit=limit))
            _same(await svc.section_contact_usage(db, limit=limit), await ref_sections(db, limit=limit))
        _same(await svc.material_usage(db), await ref_materials(db))
        _same(await svc.section_contact_usage(db), await ref_sections(db))

        # ② 손으로 센 값 — 두 쪽이 같이 틀리지 않았는가. 표 전체 집계라 넣기 전과의 차이 · 꼬리표 카드로 잰다
        assert summary["files"] - before[0]["files"] == 26 and summary["sessions"] - before[0]["sessions"] == 1
        assert mats["n_files_scanned"] - before[1]["n_files_scanned"] == 24            # SQL NULL 둘만 빠진다(JSON null 둘은 든다)
        assert secs["n_files_scanned"] - before[2]["n_files_scanned"] == 24
        assert mats["n_files_with_material"] - before[1]["n_files_with_material"] == 8  # ROW_MARKED 여덟(나머지 객체 행에는 *MAT_ 가 없다)

        def grew(key):
            b, a = before[0]["mesh_scale"][key], summary["mesh_scale"][key]
            return a["n"] - b["n"], a["total"] - b.get("total", 0)
        assert grew("nodes") == (6, 100 + 1 + 2 + 10 ** 30 + 7 + 9)        # True → 1 · 2.9 → 2 · 글로 된 수 · 음수 · 목록은 안 센다
        assert grew("elements") == (3, 50 + 0 + 10 ** 300)                 # 0.5 → 0(들어간다) · False · 0 은 안 센다
        assert grew("parts") == (3, 3 + 1 + 2 ** 63)

        mine = {m["card"][len(f"*MAT_{T}_"):]: (m["files"], m["occurrences"]) for m in mats["materials"] if m["card"].startswith(f"*MAT_{T}_")}
        assert {k: v for k, v in mine.items() if k.startswith("R")} == {f"R{i:02d}": (1, 1) for i in (0, 1, 2, 3, 4, 5, 6, 15)}
        assert {k: v for k, v in mine.items() if not k.startswith("R")} == {
            "A": (4, 3 + 2 - 2 + 1),    # 2.7 → 2 · 음수도 더한다
            "B": (2, 4 + 1),            # "4" → 4 · True → 1
            "C": (2, 0),                # "x" 는 건너뛰고 None 은 0 을 더한다
            "D": (2, 0),                # [1] 은 건너뛰고 {} 는 0
            "E": (1, 5),                # " 5 "
            "F": (1, 10 ** 20),
            "G": (1, 1)}                # 하나도 못 센 카드는 파일 수로
        sec = [(s["card"][len(f"*SECTION_{T}_"):], s["files"]) for s in secs["sections"] if s["card"].startswith(f"*SECTION_{T}_")]
        assert {k: n for k, n in sec if not k.startswith("R")} == {"S": 2, "T": 1, "U": 1, "V": 1}     # dict 가 아닌 meta 안의 S 는 안 센다
        assert sorted(sec)[:8] == [(f"R{i:02d}", 1) for i in (0, 1, 2, 3, 4, 5, 6, 15)]                  # 행마다 하나뿐인 카드 여덟
        assert [c["files"] for c in secs["contacts"] if c["card"] == f"*CONTACT_{T}_K"] == [2]
        # 동률의 차례 — 같은 행 안은 열쇠 차례(T 가 U 앞). 행 사이는 읽은 차례인데 그것은 위 ① 이 옛 꼴과 견줘 묶는다(DB 가 놓은 차례다)
        tail = [k for k, n in sec if n == 1]
        assert tail.index("T") < tail.index("U")

        # ③ 읽는 양 — 새 함수가 낸 SQL 에는 meta 통째가 없다(견줌 — 옛 꼴의 SQL 은 같은 검사에 걸린다)
        touched = [s for s in new_sql.seen if "session_files.meta" in s]
        assert len(touched) == 3 and not any(_reads_whole_meta(s) for s in touched), touched
        with _Sql() as ref_sql:
            await ref_materials(db)
        assert [_reads_whole_meta(s) for s in ref_sql.seen] == [True], ref_sql.seen
        # 이 표본에서 받아 오는 바이트 — 통째 대 칸(큰 meta 하나가 든 표본이라 차이가 크다)
        whole, kc, three = (await db.execute(text(
            "select sum(octet_length(meta::text)), sum(octet_length((meta -> 'keyword_counts')::text)),"
            " sum(coalesce(octet_length((meta -> 'nodes')::text), 0) + coalesce(octet_length((meta -> 'elements')::text), 0)"
            " + coalesce(octet_length((meta -> 'parts')::text), 0)) from session_files where session_id = :s"), {"s": sid})).one()
        assert whole > 200_000 and kc < 2_000 and three < 1_000, (whole, kc, three)
    finally:
        await db.rollback()
