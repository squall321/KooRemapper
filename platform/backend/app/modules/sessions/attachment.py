# 부착 검토 — 이웃이 바뀌었는데 그대로 둔 덱 전용 부품을 사람이 정할 때까지 자동 해석에서 멈추고, 옮긴 안을 지어 견준다
"""이월 계획은 CAD 원천이 없는 파트(질량 · 접착층)를 그대로 두고, 닿은 이웃이 바뀌면 그 줄에 `touches_changed` 를 적는다. 함께 옮길지는 사람이
정한다(계획 docs/01-plan/features/codex-carryover-1226.plan.md).

- 사람이 정한 것은 고른 세션의 `derived_from.review` {deck_sha256, note, at} 하나다. 지금 덱의 지문과 다르면 다시 본다. 고른 사람은 로그에만 남긴다.
- 여기서 지은 옮긴 안은 `derived_from.moves` [{pid, leader, offset_mm, with}] 를 단 이월 파생이다. 고르기 전에는 자동 해석의 원천도 계보의 머리도
  아니다(auto/services.unchosen).
- 같은 앞 세션 · 같은 새 판에서 지은 안들이 한 무리다. 하나를 정하면 다른 안에 남긴 결정은 풀린다.
- 이어 지은 세션(다음 개정 · 일괄 후보 · 부품 앱이 돌려준 덱)은 앞 덱에 남은 검토를 물려받는다. 이월 계획은 그 판에서 바뀐 이웃만 적으므로 앞 판에서
  벌어진 자리는 다시 적히지 않는다. 앞 덱을 지우면 그때 남아 있던 줄을 이어 지은 세션의 `derived_from.left` {rows, lost} 에 옮겨 둔다(hand_down). 그
  칸이 없으면 무엇이 남았는지 모르는 것이라 멈춘다 — 지웠다고 풀리지 않는다.
- `faces` 의 수는 덱의 기하에서 센 것이다. 솔버로 확인하지 않았다.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from sqlalchemy import and_, func, select, update

from app.models import Session, SessionFile, User
from app.modules.auto import services as auto_svc
from app.modules.sessions import derive as D
from app.modules.sessions.derive import DeriveError
from app.shared import storage
from kooremapper_core import tied_faces, tied_pose          # 공유 코어의 경로는 derive 가 부르는 카탈로그가 연다
from kooremapper_core.attachment_plan import follow_document, review_rows

logger = logging.getLogger(__name__)
CANDIDATES_MAX = 20                       # 한 무리에서 보이는 안(가장 늦은 것부터)
DECK_MAX = 64 * 1024 * 1024               # 이보다 큰 덱은 화면에서 재지 않는다(파이썬으로 읽는다)
DRAWN_MAX = 3000                          # 이보다 많은 절점은 그리지 않는다(수만 싣는다)
NIDS_MAX = 20                             # 벗어난 절점의 번호를 싣는 수
SEARCH_STEPS = 10_000_000                 # 더 나은 자리 찾기의 셈 수 상한(1초 남짓)
_ONE = asyncio.Semaphore(1)               # 덱을 읽는 셈은 한 번에 하나만
_ODD = (KeyError, TypeError, AttributeError, IndexError)   # 꼴이 어긋난 계획 · 메타


@dataclass
class Plan:
    """한 세션의 계획이 말하는 것. built_from 은 이 세션의 덱을 지은 앞 덱의 지문들(적힌 것이 없으면 빈 집합)."""
    doc: dict | None = None
    rows: list[dict] = field(default_factory=list)          # 그대로 둔 줄
    moves: list[dict] = field(default_factory=list)         # 여기서 지은 이동
    deleted: set[int] = field(default_factory=set)
    unread: bool = False
    built_from: set[str] = field(default_factory=set)


@dataclass
class Look:
    plan: Plan
    deck: SessionFile | None
    inherited: list[dict]                                    # 앞 덱에 남은 줄 — {session_id, pid, with}
    lost: str | None                                         # 앞 덱에 무엇이 남았는지 모르는 까닭
    review: dict | None
    decks: int = 1                                           # 입력 덱의 수 — 하나가 아니면 deck 이 없다

    @property
    def unread(self) -> bool:
        """이 세션이나 앞 세션의 계획을 읽지 못했다."""
        return self.plan.unread or self.lost is not None

    @property
    def asks(self) -> bool:
        return bool(self.plan.rows or self.plan.moves or self.inherited or self.unread)

    @property
    def only_inherited(self) -> bool:
        """제 계획에는 정할 것이 없고 앞 덱에서 넘어온 것만 있다."""
        return bool(self.inherited) and not (self.plan.rows or self.plan.moves or self.unread)

    @property
    def chosen(self) -> bool:
        return bool(self.review and self.deck and self.review.get("deck_sha256") == auto_svc.file_sha256(self.deck))

    @property
    def pending(self) -> bool:
        return self.asks and not self.chosen


def _origin(s: Session) -> dict:
    return s.derived_from if isinstance(s.derived_from, dict) else {}


async def _deck(db, s: Session) -> tuple[SessionFile | None, int]:
    """낼 덱(입력 덱이 딱 하나일 때만)과 입력 덱의 수."""
    decks = [f for f in await auto_svc.session_inputs(db, s) if auto_svc.is_deck(f.filename)]
    return decks[0] if len(decks) == 1 else None, len(decks)


async def _plan(db, s: Session) -> Plan:
    d = _origin(s)
    if not d:
        return Plan()
    if d.get("kind") in ("app", "setdeck"):
        return Plan(built_from={f["sha256"] for f in d.get("files") or []})
    name, moves = f"{D.KIND}/{d.get('plan_key')}/{D.PLAN_NAME}", d.get("moves") or []
    doc = await D._session_json(db, s, name)
    if doc is None:
        job = await D.apply_job(db, s)                       # 일괄 후보를 올린 세션에는 이월 계획이 없다
        return Plan(moves=moves, unread=d.get("kind") == D.KIND or job is not None and (job.args or {}).get("plan") == name)
    try:
        return Plan(doc, review_rows(doc), moves, {p["pid"] for p in doc["parts"] if p["action"] == "delete"}, False,
                    {doc["deck"]["sha256"].lower()})
    except _ODD:
        return Plan(moves=moves, unread=True)


async def look(db, s: Session) -> Look:
    """이 세션에 남은 부착 검토 — 제 계획의 줄과, 앞 덱에서 정하지 않고 넘어온 줄."""
    plan = await _plan(db, s)
    deck, n = await _deck(db, s)
    out = Look(plan, deck, [], None, _origin(s).get("review"), n)
    cur, deleted, seen = s, set(plan.deleted), {s.id}
    while (up := _origin(cur).get("session_id")) and up not in seen:
        seen.add(up)
        parent = await db.get(Session, up)
        if parent is None:                                   # 지운 앞 세션 — 지울 때 적어 둔 것만 안다
            left = _origin(cur).get("left")
            out.lost = out.lost or (left["lost"] if left else "앞 세션이 지워져")
            out.inherited += [r for r in left["rows"] if r["pid"] not in deleted] if left else []
            break
        if review := _origin(parent).get("review"):
            built = plan.built_from
            if not built and (deck := (await _deck(db, parent))[0]):      # 어느 덱에서 지었는지 적히지 않았으면 앞 세션의 지금 덱으로 본다
                built = {auto_svc.file_sha256(deck)}
            if review.get("deck_sha256") in built:
                break                                        # 사람이 그 덱을 보고 정했다 — 더 앞의 것도 그때 함께 보았다
        cur, plan = parent, await _plan(db, parent)
        out.lost = out.lost or ("이월 계획을 읽지 못해" if plan.unread else None)
        out.inherited += [{"session_id": up, "pid": pid, "with": others} for pid, others in _pairs(plan) if pid not in deleted]
        deleted |= plan.deleted
    return out


async def hand_down(db, s: Session) -> None:
    """세션을 지우는 트랜잭션이 부른다 — 이어 지은 세션마다 앞 덱에서 넘겨받은 것을 그 세션에 적어 둔다. 적지 못한 세션은 멈춘 채로 남는다(look)."""
    for kid in (await db.execute(select(Session).where(Session.derived_from["session_id"].astext == s.id).order_by(Session.id).with_for_update()
                                 .execution_options(populate_existing=True))).scalars().all():
        try:
            got = await look(db, kid)
        except (OSError, ValueError, *_ODD):
            logger.exception("앞 세션 %s 를 지우며 %s 에 남은 부착 검토를 옮기지 못했다", s.id, kid.id)
            continue
        await db.execute(update(Session).where(Session.id == kid.id).values(          # 고친 때는 그대로 둔다 — 덱이 바뀐 것이 아니다
            derived_from={**kid.derived_from, "left": {"rows": got.inherited, "lost": got.lost}}, updated_at=Session.updated_at))


def _pairs(plan: Plan) -> list[tuple[int, list[int]]]:
    return [(r["pid"], [w["pid"] for w in r["with"]]) for r in plan.rows] + [(m["pid"], m["with"]) for m in plan.moves]


def why(got: Look) -> str:
    pairs = dict.fromkeys(f"PID {a} ↔ PID {b}" for a, others in _pairs(got.plan) + [(r["pid"], r["with"]) for r in got.inherited] for b in others)
    if not pairs:
        return f"{got.lost or '이월 계획을 읽지 못해'} 부착 검토가 남았는지 알 수 없습니다"
    more = f" 외 {len(pairs) - 3}쌍" if len(pairs) > 3 else ""
    return f"부착 검토가 남았습니다 — {' · '.join(list(pairs)[:3])}{more}"


async def hold(db, s: Session) -> dict | None:
    """자동 해석의 확인(auto/drop.check)이 부른다 — 사람이 정하지 않았으면 빠진 것 한 줄."""
    got = await look(db, s)
    if not got.pending:
        return None
    return {"kind": "human_input", "name": "touches_changed",
            "why": f"{why(got)}. 세션 주인이 DynaForge 세션 화면의 「개정 따라가기」 에서 쓸 덱을 정하면 풀립니다"}


# ── 무리 · 보기 ───────────────────────────────────────────────────────────

def _group(s: Session):
    """같은 앞 세션 · 같은 새 판에서 지은 이월 안들. 일괄 후보나 앱이 돌려준 덱은 저 혼자다."""
    d, col = _origin(s), Session.derived_from
    if d.get("kind") in ("variant", "app", "setdeck") or not d:
        return Session.id == s.id
    project = col["step_forge_project"].astext
    return and_(Session.user_id == s.user_id, col["session_id"].astext == d["session_id"],
                project.is_not_distinct_from(d.get("step_forge_project")), col["kind"].astext.is_distinct_from("variant"),
                col["kind"].astext.is_distinct_from("app"), col["kind"].astext.is_distinct_from("setdeck"))


def move_text(moves: list[dict]) -> str:
    """옮긴 안의 이름표 — 「PID 8 — PID 3 따라 · X +0.5 mm」."""
    out = []
    for m in moves:
        how = [f"PID {m['leader']} 따라"] if m.get("leader") is not None else []
        shift = " ".join(f"{axis} {v:+g}" for axis, v in zip("XYZ", m.get("offset_mm") or ()) if v)
        out.append(f"PID {m['pid']} — " + " · ".join(how + ([f"{shift} mm"] if shift else [])))
    return " / ".join(out)


async def _candidates(db, user: User, s: Session, got: Look) -> list[tuple[Session, Look]]:
    """무리에서 부른 사람이 볼 수 있고 정할 것이 있는 안 — 지은 차례. 부른 세션은 늘 든다."""
    rows = (await db.execute(select(Session).where(_group(s), Session.id != s.id)
                             .order_by(Session.created_at.desc(), Session.id.desc()).limit(CANDIDATES_MAX - 1))).scalars().all()
    out = [(s, got)]
    for c in rows:
        if await D._viewable(db, user, c):
            deck, n = await _deck(db, c)                     # 앞 덱에서 넘어온 줄은 무리가 함께 쓴다
            out.append((c, Look(await _plan(db, c), deck, got.inherited, got.lost, _origin(c).get("review"), n)))
    return sorted((x for x in out if x[1].asks), key=lambda x: (x[0].created_at, x[0].id))


def _review_out(got: Look) -> dict | None:
    return {**{k: got.review.get(k) for k in ("note", "at")}, "stale": not got.chosen} if got.review else None


async def review(db, user: User, s: Session) -> dict:
    """남은 줄 · 고를 안 · 정한 것. 이메일은 싣지 않고, 볼 수 없는 앞 세션은 id 를 비운다."""
    got = await look(db, s)
    inherited = [{**r, "session_id": r["session_id"] if await D._viewable(db, user, await db.get(Session, r["session_id"])) else None}
                 for r in got.inherited]
    rows = []
    for c, view in await _candidates(db, user, s, got):
        deck = view.deck
        rows.append({"session_id": c.id, "name": c.name, "label": move_text(view.plan.moves) or "그대로 둔 안", "moves": view.plan.moves,
                     "stay": [r["pid"] for r in view.plan.rows], "job": D.job_view(await D.derive_job(db, c)),
                     "deck": deck and {"file_id": deck.id, "filename": deck.filename, "sha256": auto_svc.file_sha256(deck)}, "decks": view.decks,
                     "chosen": view.chosen, "review": _review_out(view)})
    return {"session_id": s.id, "status": "chosen" if got.chosen and got.asks else "pending" if got.asks else "none",
            "why": why(got) if got.pending else None, "unread": got.unread, "rows": got.plan.rows, "inherited": inherited,
            "can_choose": s.user_id == user.id and not auto_svc.is_service(user), "candidates": rows}


# ── 고르기 · 옮긴 안 짓기 ───────────────────────────────────────────────────

async def choose(db, user: User, s: Session, deck_sha256: str, note: str) -> dict:
    """이 세션의 지금 덱을 쓰기로 정한다 — 무리의 다른 안에 남긴 결정은 풀고, 이 세션을 바뀐 것 목록의 맨 뒤로 보낸다(접어 읽는 쪽은 마지막 줄을 쓴다)."""
    if auto_svc.is_service(user):
        raise DeriveError(403, "human_only", "부착 검토는 사람이 정합니다. 세션 주인의 계정으로 정하십시오")
    # 둘이 한꺼번에 정해도 하나만 남게 — 무리의 행을 id 차례로 잠그고 새로 읽는다
    group = (await db.execute(select(Session).where(_group(s)).order_by(Session.id).with_for_update()
                              .execution_options(populate_existing=True))).scalars().all()
    got = await look(db, s)
    if got.deck is None or auto_svc.file_sha256(got.deck) != deck_sha256:
        raise DeriveError(409, "deck_changed", "화면을 연 뒤에 이 안의 덱이 바뀌었거나 아직 서지 않았습니다. 다시 불러와 확인하십시오")
    if not got.asks:
        raise DeriveError(409, "nothing_to_review", "이 세션에는 정할 부착 검토가 없습니다")
    for g in group:
        if g.id != s.id and "review" in _origin(g):
            g.derived_from = {k: v for k, v in g.derived_from.items() if k != "review"}
    s.derived_from = {**s.derived_from, "review": {"deck_sha256": deck_sha256, "note": note, "at": D.now_iso()}}
    s.updated_at = func.clock_timestamp()                    # 결정을 푼 안(트랜잭션이 시작한 때)보다 뒤
    await db.commit()
    await db.refresh(s, ["updated_at"])
    logger.info("부착 검토를 정했다 — session=%s deck=%s by=%s", s.id, deck_sha256[:12], user.email)
    return await review(db, user, s)


async def follow(db, user: User, s: Session, moves: list[dict]) -> dict:
    """이 세션의 계획에서 부착 줄을 옮긴 계획을 지어, 같은 앞 세션에서 파생한다(이월과 같은 길 · 같은 이동이면 처음 지은 세션)."""
    plan = await _plan(db, s)
    if plan.doc is None:
        raise DeriveError(409, "plan_unreadable", "이 세션의 이월 계획을 읽지 못해 옮긴 안을 지을 수 없습니다")
    try:
        doc = follow_document(plan.doc, moves)
    except _ODD:
        raise DeriveError(409, "plan_unreadable", "이 세션의 이월 계획이 읽는 꼴과 달라 옮긴 안을 지을 수 없습니다") from None
    except ValueError as exc:
        raise DeriveError(422, "bad_move", str(exc)) from None
    touched = {r["pid"]: [w["pid"] for w in r["with"]] for r in plan.rows}
    marks = [{"pid": m["pid"], "leader": m.get("leader"), "offset_mm": m.get("offset_mm") or [0., 0., 0.], "with": touched[m["pid"]]} for m in moves]
    raw = (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode()     # tools/revision_candidate.py 와 같은 바이트
    job, opened = await D.apply_job(db, s), []
    folder = storage.abs_path(s.storage_path) / D.KIND / s.derived_from["plan_key"]
    try:
        for name in doc["files"]:
            path = storage.resolve_within(folder, name)
            if not path.is_file():
                raise DeriveError(409, "bundle_mismatch", f"이월 묶음의 파일이 없습니다 — {name}")
            opened.append(D.Part(name, path.stat().st_size, path.open("rb")))
        return await D.derive(db, user, s.derived_from["session_id"], D.Part(D.PLAN_NAME, len(raw), BytesIO(raw)), opened,
                              linked_cad=s.linked_cad, dev_rev=s.dev_rev, name=f"{s.name} · {move_text(marks)}",
                              options=job.args if job is not None else None, moves=plan.moves + marks)
    finally:
        for p in opened:
            p.fileobj.close()


# ── 맞닿은 자리 견주기 ───────────────────────────────────────────────────────

def _bytes(path: Path) -> bytes:
    if not path.is_file():
        raise tied_faces.NotEvaluated("덱 파일이 없습니다")
    if path.stat().st_size > DECK_MAX:
        raise tied_faces.NotEvaluated(f"덱이 {DECK_MAX >> 20} MB 를 넘어 화면에서는 재지 않습니다")
    return path.read_bytes()


def _counts(deck: dict, source: dict) -> dict:
    row = tied_faces.summarize(deck, source)
    return {**row, "outside": len(row["outside"]), "lost": len(row["lost"]), "moved": len(row["moved"]),
            "outside_nids": row["outside"][:NIDS_MAX], "lost_nids": row["lost"][:NIDS_MAX]}


def _drawing(deck: dict) -> dict | None:
    """위에서 본 그림 — 기준 면과 종속 부품의 윤곽, 절점의 자리와 떨어진 거리. mm · 소수 넷째 자리."""
    if len(deck["nodes"]) > DRAWN_MAX:
        return None
    loops = {k: [[[round(v, 4) for v in p] for p in loop] for loop in tied_faces.outline(deck[k].values())] for k in ("faces", "own")}
    return {**loops, "nodes": [[n, round(r["xyz"][0], 4), round(r["xyz"][1], 4), None if r["gap_mm"] is None else round(r["gap_mm"], 4)]
                               for n, r in deck["nodes"].items()]}


def _preview(raw: bytes, plan: dict, pid: int, leader: int, slave: int, masters: list[int], source: dict) -> dict:
    """덱을 짓기 전에 미리 센 것 — leader 를 따라 옮긴 자리와, 거기서 X · Y 로 더 옮겨 벗어난 절점을 줄인 자리."""
    out = {"leader": None, "counts": None, "suggestion": None, "reason": None}
    try:
        rows = follow_document(plan, [{"pid": pid, "leader": leader}])["parts"]
        matrix = next(p["transform"] for p in rows if p["pid"] == pid)
    except (ValueError, *_ODD):                              # 따라갈 강체 이동이 없다(형상이 바뀐 이웃) — 지금 자리에서 찾는다
        matrix = None
    try:
        here = tied_faces.interface(raw, slave, masters, source, {pid: matrix} if matrix else None)
        if matrix:
            out.update(leader=leader, counts=_counts(here, source))
        if slave != pid:
            raise tied_faces.NotEvaluated(f"PID {pid} 는 접촉의 기준(마스터) 쪽이라 더 나은 자리를 찾지 않습니다")
        pose = tied_pose.search(here, rotate=False, steps=SEARCH_STEPS)
        if pose:
            out["suggestion"] = {"offset_mm": pose["offset_mm"], "outside": len(pose["outside"]), "max_gap_mm": pose["max_gap_mm"],
                                 "max_shift_mm": pose["max_shift_mm"], "budget_reached": pose["budget_reached"]}
    except tied_faces.NotEvaluated as exc:
        out["reason"] = str(exc)
    return out


def _measure(recipe: dict | None, source: Path, decks: list[tuple[str, Path]], keep: tuple[Path, dict] | None, pid: int, leader: int) -> dict:
    out = {"pid": pid, "leader": leader, "solver_verified": False, "tie_ratio": tied_faces.TIE_RATIO, "tie": None, "notes": [], "reason": None,
           "source": None, "decks": [], "preview": None}
    try:
        if not recipe:
            raise tied_faces.NotEvaluated("이 덱의 접촉을 읽은 기록이 없습니다")
        tie = tied_faces.tie_between(recipe, pid, leader)
        out["notes"] = tie["notes"]
        slave, masters = tied_faces.tied_sides(tie, pid, leader)
        out["tie"] = {"contact": tie["ties"][0]["contact"], "type": tie["ties"][0]["type"], "slave": slave, "masters": masters}
        base = tied_faces.interface(_bytes(source), slave, masters)
    except tied_faces.NotEvaluated as exc:
        return {**out, "reason": str(exc)}
    except _ODD:
        return {**out, "reason": "이 덱의 접촉 기록이 읽는 꼴과 다릅니다"}
    out["source"] = {"counts": _counts(base, base), "drawing": _drawing(base)}
    for sid, path in decks:
        row = {"session_id": sid, "counts": None, "drawing": None, "reason": None}
        try:
            deck = tied_faces.interface(_bytes(path), slave, masters, base)
            row.update(counts=_counts(deck, base), drawing=_drawing(deck))
        except tied_faces.NotEvaluated as exc:
            row["reason"] = str(exc)
        out["decks"].append(row)
    if keep is not None:
        try:
            out["preview"] = _preview(_bytes(keep[0]), keep[1], pid, leader, slave, masters, base)
        except tied_faces.NotEvaluated:
            pass                                             # 그 덱을 재지 못한 까닭은 위의 줄에 있다
    return out


async def faces(db, user: User, s: Session, pid: int, leader: int) -> dict:
    """두 부품을 묶는 TIED 접촉과, 원본 · 안마다 묶일 자리의 절점 · 겹친 넓이. 재지 못하면 reason 에 까닭."""
    got = await look(db, s)
    if leader not in dict(_pairs(got.plan)).get(pid, ()):
        raise DeriveError(404, "not_found", f"이 세션의 부착 검토에 PID {pid} ↔ PID {leader} 가 없습니다")
    job = await D.apply_job(db, s)
    prior = (await db.execute(select(SessionFile).where(SessionFile.session_id == s.id,
                                                        SessionFile.filename == (job.args or {}).get("model")))).scalar_one_or_none() if job else None
    if prior is None:
        raise DeriveError(409, "deck_not_found", "앞 덱의 사본이 이 세션에 없어 견줄 수 없습니다")
    path = lambda f: storage.abs_path(f.rel_path)
    decks = [(c.id, path(view.deck)) for c, view in await _candidates(db, user, s, got) if view.deck is not None]
    keep = (path(got.deck), got.plan.doc) if got.deck is not None and pid in {r["pid"] for r in got.plan.rows} else None
    # 산출 덱은 지금 바이너리가 쟀다 — 오래전에 올린 앞 덱에는 접촉 기록이 없을 수 있다
    recipe = next((r for f in (got.deck, prior) if f and (r := ((f.meta or {}).get("modelmeta") or {}).get("modeling_recipe"))), None)
    await db.commit()                                        # 덱을 읽는 동안 트랜잭션을 열어 두지 않는다
    async with _ONE:
        return await asyncio.to_thread(_measure, recipe, path(prior), decks, keep, pid, leader)
