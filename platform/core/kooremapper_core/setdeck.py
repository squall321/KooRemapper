# 켠 자리만 상세로 바뀌는 덱 — 구성(setconfig/1)과 묶음(setdetail/1)을 읽어 place_fragment 인자를 짓고, 켠 덱의 기록(setdeck/1)을 짓고 잇는다
"""규격의 정본은 HWAXPortal `docs/forge-cad/contract.md` 다(0.3.9 — 3절 decks · 4절 · 7절). DB 와 파일 자리는 백엔드 `modules/sessions/setdeck.py` 가 맡는다.

- 덱은 늘 원본에서 짓고, 자리는 `path` 의 글자 순서로 넣는다. 같은 고름이면 같은 덱이다.
- 덱에 넣지 못한 자리는 셋으로 가른다. `cad_only`(조각이 없거나 고름이 다르거나 놓을 자리를 모름 — 원래 메시로 두고 까닭을 적는다),
  `refit`(다시 맞추거나 사람이 확인해야 함 — CAD 도 원래 모양이다), 그리고 거절(`SetDeckError` — 덱을 만들지 않는다).
- 사람이 골라야 하는 것(파트 번호 · 모델 수준 · 덱의 단위 · 번호를 나눠 쓰는 자리가 없다는 확인)은 짐작하지 않고 `Plan.needs` 로 돌려준다.
- 자리를 견주는 열쇠는 `rel`(과제 이름을 뺀 경로)이다. 과제 이름을 바꾸면 `slot` 의 맨 앞이 바뀐다. 자리를 모르는 기록(부품 앱이 파일로 받은 형상을 넣은 덱)은
  `slot` 과 `rel` 이 모두 None 이고 `app` 과 `item` 이 열쇠다.
- 모르는 값은 None 이다.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import zipfile
from dataclasses import dataclass, field

CONFIG, DETAIL, RECORD = "setconfig/1", "setdetail/1", "setdeck/1"
UNITS = {"ton-mm-s": "t-mm-s", "kg-mm-ms": "kg-mm-ms", "g-mm-ms": "g-mm-ms", "kg-m-s": "kg-m-s"}     # 규격의 이름 → place_fragment 의 이름
GRAMS = {"t-mm-s": 1e6, "kg-mm-ms": 1e3, "g-mm-ms": 1.0, "kg-m-s": 1e3}                              # 그 단위계의 질량 1 을 g 로
ON, HOLD = ("ok", "waiting"), ("refit", "moved")
DOC_MAX = 8 * 1024 * 1024                 # setdetail.json 하나의 상한(몸체 5,000개에 모델 수준 넷이면 3 MB 쯤이다) — 잘 눌리는 글이라 zip 의 크기로는 막지 못한다(빈 목록만 적은 16 MB 가 메모리 400 MB 였다)
DOCS_MAX = 16 * 1024 * 1024               # 한 요청의 setdetail.json 을 모두 더한 상한
SLOTS_MAX, BODIES_MAX, DECKS_MAX = 2000, 5000, 200
ROWS_MAX = 20_000                         # 켠 자리마다의 몸체를 모두 더한 상한 — 기록에 한 줄씩 적힌다
ENTRIES_MAX = 1000                        # zip 하나에 든 파일 수
RIGID_TOL = 1e-4
IDENTITY = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


class SetDeckError(Exception):
    """덱을 만들지 않는 까닭 — 낱말 · 사람이 읽을 글 · 덧붙일 칸."""

    def __init__(self, error: str, detail: str, **extra):
        super().__init__(detail)
        self.error, self.detail, self.extra = error, detail, extra


def canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _json(raw: bytes, what: str, schema: str) -> dict:
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise SetDeckError("unreadable", f"{what}을 JSON 으로 읽지 못했습니다({type(exc).__name__})") from None
    if not isinstance(doc, dict) or doc.get("schema") != schema:
        got = doc.get("schema") if isinstance(doc, dict) else None
        raise SetDeckError("unreadable", f"{what}의 schema 가 {schema} 가 아닙니다({got!r})")
    return doc


def _text(v, what: str, most: int = 500) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > most or any(ord(c) < 32 for c in v):
        raise SetDeckError("unreadable", f"{what} — 1 ~ {most}자의 글이어야 합니다({str(v)[:60]!r})")
    return v


def _label(v) -> str | None:
    """보이기만 하는 글 — 꼴이 틀리면 버린다."""
    return v if isinstance(v, str) and v.strip() and len(v) <= 300 and not any(ord(c) < 32 for c in v) else None


def _words(v, what: str) -> list[str]:
    if not isinstance(v, list) or any(not isinstance(x, str) for x in v) or len(v) > 500:
        raise SetDeckError("unreadable", f"{what} — 글자 목록이어야 합니다")
    return v


def _pids(v, what: str) -> list[int]:
    if not isinstance(v, list) or any(not isinstance(x, int) or isinstance(x, bool) or x <= 0 for x in v):
        raise SetDeckError("unreadable", f"{what} — 파트 번호(양의 정수) 목록이어야 합니다")
    return sorted(set(v))


# ── 자리의 행렬(행 차례 16개 · mm) ─────────────────────────────────────────────

def matrix(v, what: str) -> list[float] | None:
    """옮김과 돌림만 담은 4×4 — 거울 · 크기가 바뀐 것 · 꼴이 틀린 것은 거절한다."""
    if v is None:
        return None
    if not isinstance(v, list) or len(v) != 16 or any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) for x in v):
        raise SetDeckError("bad_placement", f"{what} — 자리는 수 16개(행 차례)여야 합니다")
    m = [float(x) for x in v]
    r = [m[0:3], m[4:7], m[8:11]]
    det = (r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1]) - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
           + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0]))
    if det < 0:
        raise SetDeckError("mirrored", f"{what} — 거울로 뒤집힌 자리입니다. 돌려서 맞춘 자리를 주십시오")
    off = max(abs(sum(r[i][k] * r[j][k] for k in range(3)) - (i == j)) for i in range(3) for j in range(3))
    if off > RIGID_TOL or max(abs(a - b) for a, b in zip(m[12:], (0, 0, 0, 1))) > 1e-9:
        raise SetDeckError("bad_placement", f"{what} — 옮김과 돌림만 담은 행렬이 아닙니다(크기나 각이 바뀝니다)")
    return m


def product(a: list[float], b: list[float]) -> list[float]:
    return [sum(a[4 * i + k] * b[4 * k + j] for k in range(4)) for i in range(4) for j in range(4)]


def inverse(m: list[float]) -> list[float]:
    t = (m[3], m[7], m[11])
    out = list(IDENTITY)
    for i in range(3):
        for j in range(3):
            out[4 * i + j] = m[4 * j + i]
        out[4 * i + 3] = -sum(m[4 * k + i] * t[k] for k in range(3))
    return out


def pose(m: list[float], scale: float = 1.0) -> dict:
    """행렬 → place_fragment 의 at · axis · angle(도). scale 은 mm 를 덱의 길이 단위로."""
    clean = lambda x, n: round(x, n) + 0.0                         # -0.0 을 남기지 않는다
    out: dict = {"at": [clean(m[k] * scale, 9) for k in (3, 7, 11)]}
    v = (m[9] - m[6], m[2] - m[8], m[4] - m[1])
    sin2, cos2 = math.hypot(*v), m[0] + m[5] + m[10] - 1.0
    angle = math.atan2(sin2, cos2)
    if angle < 1e-9:
        return out
    if sin2 > 1e-6:
        axis = [x / sin2 for x in v]
    else:                                                          # 반 바퀴 — 뒤집히는 성분이 없어 대각에서 읽는다
        k = max(range(3), key=lambda i: m[5 * i])
        axis = [(m[4 * k + j] + m[4 * j + k]) / 2 + (1.0 if j == k else 0.0) for j in range(3)]
        size = math.hypot(*axis)
        axis = [x / size for x in axis]
    return {**out, "axis": [clean(x, 12) for x in axis], "angle": clean(math.degrees(angle), 10)}


# ── 구성 setconfig/1 ────────────────────────────────────────────────────

def read_config(raw: bytes) -> dict:
    """쓰는 칸만 옮긴다 — {id, project, revision, name, choice_key, deck_sha256, slots: [{slot, rel, use, status, deck_pids, why, shared, detail}]}."""
    doc = _json(raw, "구성", CONFIG)
    rows, seen = doc.get("slots"), set()
    if not isinstance(rows, list) or len(rows) > SLOTS_MAX:
        raise SetDeckError("unreadable", f"구성의 slots 는 {SLOTS_MAX}줄까지의 목록이어야 합니다")
    slots = []
    for row in rows:
        if not isinstance(row, dict):
            raise SetDeckError("unreadable", "구성의 slots 에 객체가 아닌 줄이 있습니다")
        path = _text(row.get("slot"), "구성의 slot")
        if path in seen:
            raise SetDeckError("unreadable", f"구성에 같은 자리가 두 번 있습니다 — {path}")
        seen.add(path)
        use, status = row.get("use"), row.get("status") or "ok"
        if use not in ("original", "detail"):
            raise SetDeckError("unreadable", f"{path} — use 는 original 이나 detail 이어야 합니다({use!r})")
        if use == "detail" and status not in ON + HOLD:
            raise SetDeckError("unreadable", f"{path} — 모르는 status 입니다({status!r})")
        shared = row.get("deck_pids_shared_with")
        out = {"slot": path, "rel": _label(row.get("rel")), "use": use, "status": status, "deck_pids": _pids(row.get("deck_pids") or [], f"{path} 의 deck_pids"),
               "why": _label(row.get("deck_pids_why")), "shared": None if shared is None else _words(shared, f"{path} 의 deck_pids_shared_with")}
        if use == "detail":
            d = row.get("detail")
            if not isinstance(d, dict):
                raise SetDeckError("unreadable", f"{path} — 켠 자리에 detail 이 없습니다")
            out["detail"] = {"app": _text(d.get("app"), f"{path} 의 app", 80), "item": _text(str(d.get("item") or ""), f"{path} 의 item", 200),
                             "version": d.get("version") if isinstance(d.get("version"), (int, str)) else None,
                             "sha256": str(d.get("sha256") or "").lower(), "groups": _words(d.get("groups") or [], f"{path} 의 groups"),
                             "placement": matrix(d.get("placement"), path)}
        slots.append(out)
    sha = doc.get("deck_sha256")
    return {**{k: _label(doc.get(k)) for k in ("id", "project", "revision", "name", "choice_key")},
            "deck_sha256": sha.lower() if isinstance(sha, str) and sha else None,
            "slots": slots}


def place_key(row: dict) -> str:
    return row.get("rel") or row["slot"] or f"{row['app']} · {row['item']}"


# ── 묶음 setdetail/1 ────────────────────────────────────────────────────

@dataclass
class Bundle:
    sha256: str                                       # setdetail.json 바이트의 지문
    doc: dict
    archive: zipfile.ZipFile
    name: str = ""
    size: int = 0                                     # setdetail.json 의 바이트 수

    def of(self, detail: dict) -> bool:
        part = self.doc["part"]
        return part.get("item") == detail["item"] and part.get("version") == detail["version"]


def _file_name(v, what: str) -> str:
    v = _text(v, what, 200)
    if v in (".", "..") or any(c in v for c in "/\\:") or v.startswith("."):
        raise SetDeckError("unreadable", f"{what} — 폴더 없는 파일 이름이어야 합니다({v!r})")
    return v


def read_bundle(fileobj, name: str = "") -> Bundle:
    what = f"묶음 {name}".strip()
    if not hasattr(fileobj, "seekable"):                # 파이썬 3.10 의 SpooledTemporaryFile(올린 파일) — zipfile 은 그 속의 파일을 받아야 읽는다
        fileobj = getattr(fileobj, "_file", fileobj)
    try:
        z = zipfile.ZipFile(fileobj)
        if len(z.infolist()) > ENTRIES_MAX:
            raise SetDeckError("too_large", f"{what} — zip 에 든 파일이 {ENTRIES_MAX}개를 넘습니다")
        info = z.getinfo("setdetail.json")
        if info.file_size > DOC_MAX:
            raise SetDeckError("too_large", f"{what} — setdetail.json 이 {DOC_MAX // 1024 ** 2} MB 를 넘습니다")
        raw = z.read(info)
    except KeyError:
        raise SetDeckError("unreadable", f"{what} 에 setdetail.json 이 없습니다") from None
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
        raise SetDeckError("unreadable", f"{what} 을 zip 으로 읽지 못했습니다({type(exc).__name__})") from None
    doc = _json(raw, f"{what} 의 setdetail.json", DETAIL)
    part = doc.get("part") if isinstance(doc.get("part"), dict) else {}
    doc["part"] = {"item": str(part.get("item") or ""), "version": part.get("version"), "name": _label(part.get("name"))}
    if doc.get("units") not in (None, "mm"):
        raise SetDeckError("bad_units", f"{what} — 단위가 mm 가 아닙니다({doc.get('units')!r})")
    if doc.get("state") != "installed":
        raise SetDeckError("not_installed", f"{what} — 조립된 모양이 아닙니다(state {doc.get('state')!r}). 부품 앱에서 굽히거나 눌러 놓은 모양으로 다시 내십시오")
    if doc.get("frame") not in ("world", "own"):
        raise SetDeckError("unreadable", f"{what} — frame 은 world 나 own 이어야 합니다")
    bodies, decks = doc.get("bodies") or [], doc.get("decks") or []
    if not isinstance(bodies, list) or len(bodies) > BODIES_MAX or any(not isinstance(b, dict) for b in bodies):
        raise SetDeckError("unreadable", f"{what} — bodies 는 {BODIES_MAX}줄까지의 목록이어야 합니다")
    if not isinstance(decks, list) or len(decks) > DECKS_MAX or any(not isinstance(d, dict) for d in decks):
        raise SetDeckError("unreadable", f"{what} — decks 는 {DECKS_MAX}줄까지의 목록이어야 합니다")
    slot = doc.get("slot") if isinstance(doc.get("slot"), dict) else {}
    # 쓰는 칸만 들고 있는다 — 묶음 여럿을 한 요청에 받는다
    uid = {_label(b.get("name")): _label(b.get("body_uid")) for b in bodies}
    kept = {"part": doc["part"], "frame": doc["frame"],
            "slot": {"part": _label(slot.get("part")), "placement": matrix(slot.get("placement"), f"{what} 의 slot")}, "decks": [_deck_row(d, what, uid) for d in decks]}
    return Bundle(hashlib.sha256(raw).hexdigest(), kept, z, name, len(raw))


def _deck_row(d: dict, what: str, uid: dict) -> dict:
    level = _text(d.get("level"), f"{what} 의 level", 80)
    if not isinstance(d.get("units"), str) or d["units"] not in UNITS:
        raise SetDeckError("bad_units", f"{what} 의 덱 {level} — 단위는 {' · '.join(UNITS)} 가운데 하나여야 합니다({d.get('units')!r})")
    if d.get("frame") not in ("world", "own"):
        raise SetDeckError("unreadable", f"{what} 의 덱 {level} — frame 은 world 나 own 이어야 합니다")
    extra = d.get("extra_file")
    parts = d.get("parts") or []
    if not isinstance(parts, list) or len(parts) > ROWS_MAX:            # (파트, 몸체)마다 한 줄이라 몸체의 수보다 많을 수 있다
        raise SetDeckError("unreadable", f"{what} 의 덱 {level} — parts 는 {ROWS_MAX}줄까지의 목록이어야 합니다")
    parts = [(p["pid"], _label(p.get("body"))) for p in parts if isinstance(p, dict) and isinstance(p.get("pid"), int)]
    if extra and extra == d.get("file"):
        raise SetDeckError("unreadable", f"{what} 의 덱 {level} — file 과 extra_file 이 같은 파일입니다")
    if extra and not d.get("extra_sha256"):
        raise SetDeckError("unreadable", f"{what} 의 덱 {level} — extra_file 의 지문(extra_sha256)이 없습니다")
    bodies: dict[str, list[dict]] = {}                    # 파트 하나가 몸체 여럿일 수 있다(적층 셸 · 등가 판)
    for pid, body in dict.fromkeys(parts):
        bodies.setdefault(str(pid), []).append({"body": body, "body_uid": uid.get(body) if body else None})
    return {"level": level, "file": _file_name(d.get("file"), f"{what} 의 덱 {level} file"),
            "extra_file": _file_name(extra, f"{what} 의 덱 {level} extra_file") if extra else None,
            "sha256": str(d.get("sha256") or "").lower(), "extra_sha256": str(d["extra_sha256"]).lower() if extra else None, "units": UNITS[d["units"]], "frame": d["frame"],
            "groups": _words(d.get("groups") or [], f"{what} 의 덱 {level} groups"), "placement": matrix(d.get("placement"), f"{what} 의 덱 {level}"),
            "bodies": bodies}


def stand(detail: dict, doc: dict, deck: dict) -> list[float] | None:
    """덱 조각의 좌표 → 세트 좌표. 자리를 모르면 None.

    `detail.placement` 는 묶음의 STEP 을, `decks[].placement` 는 덱 조각을 STEP 의 좌표로 옮긴다. 덱의 행렬이 없으면 두 좌표의 이름과 부품을
    줄 때의 자리(`slot.placement`)로 안다."""
    seat = doc["slot"]["placement"]
    step = detail["placement"] or (IDENTITY if doc["frame"] == "world" else seat)
    if step is None:
        return None
    if deck["placement"]:
        return product(step, deck["placement"])
    if deck["frame"] == doc["frame"]:
        return step
    if seat is None:
        return None
    return product(step, seat if deck["frame"] == "own" else inverse(seat))


# ── 자리마다의 판정 ───────────────────────────────────────────────────────

@dataclass
class Plan:
    on: list[dict] = field(default_factory=list)              # 덱에 넣을 자리 — key s1, s2 …(path 순서)
    cad_only: list[dict] = field(default_factory=list)
    refit: list[dict] = field(default_factory=list)           # {slot, status}
    needs: list[dict] = field(default_factory=list)           # 사람이 골라야 하는 것
    deck_units: str | None = None


def make_plan(config: dict, bundles: list[Bundle], *, base_sha: str, base_parts: dict[int, str] | None, deck_units: str | None = None,
              choices: dict | None = None, remembered: dict | None = None) -> Plan:
    """구성의 자리마다 덱에 넣을지 정한다.

    choices 는 이번에 고른 것 {slot: {pids, level, alone}}, remembered 는 앞서 고른 것 {place_key: 같은 꼴}이다. 이번 것을 먼저 쓴다. alone 은 그 번호를
    다른 자리와 나눠 쓰지 않는다고 사람이 확인한 것이다. base_parts 는 원본 덱의 {PID: 이름}(모르면 None). 구성의 번호는 그 덱에서 읽은 것일 때만 쓴다."""
    choices, remembered, plan, missing = choices or {}, remembered or {}, Plan(deck_units=deck_units), []
    here = config["deck_sha256"] in (None, base_sha)
    known = {s["slot"]: s["deck_pids"] if here else [] for s in config["slots"]}
    strange = sorted(set(choices) - set(known))
    if strange:
        raise SetDeckError("bad_choice", f"구성에 없는 자리를 골랐습니다 — {', '.join(strange[:5])}")
    for s in sorted((s for s in config["slots"] if s["use"] == "detail"), key=lambda s: s["slot"]):
        path, d = s["slot"], s["detail"]
        if s["status"] in HOLD:
            plan.refit.append({"slot": path, "status": s["status"]})
            continue
        found = next((b for b in bundles if b.sha256 == d["sha256"]), None)
        if found is None:
            other = next((b for b in bundles if b.of(d)), None)
            missing.append({"slot": path, "app": d["app"], "item": d["item"], "version": d["version"], "why": "sha256" if other else "missing"})
            continue
        doc, asked = found.doc, choices.get(path) or {}
        before = remembered.get(place_key(s)) or {}
        fits = [x for x in doc["decks"] if set(x["groups"]) == set(d["groups"])]
        out = lambda why: plan.cad_only.append({"slot": path, "groups": sorted(d["groups"]), "why": why})
        if not fits:
            have = " / ".join(sorted({", ".join(sorted(x["groups"])) or "없음" for x in doc["decks"]})[:5])[:300]
            out(f"고른 묶음으로 낸 덱 조각이 없습니다(있는 것은 {have}). 부품 앱에서 이 고름으로 덱을 다시 내십시오" if doc["decks"]
                else "부품 앱이 덱 조각을 내지 않았습니다")
            continue
        levels = [x["level"] for x in fits]
        if asked.get("level") is not None and asked["level"] not in levels:
            raise SetDeckError("bad_choice", f"{path} — 모델 수준 {asked['level']!r} 이 이 묶음에 없습니다. 있는 것은 {', '.join(levels)} 입니다")
        level = asked.get("level") or (before.get("level") if before.get("level") in levels else None) or (levels[0] if len(levels) == 1 else None)
        told = _pids(asked.get("pids") or [], f"{path} 의 고른 번호")
        pids = told or known[path] or before.get("pids") or []
        gone = [p for p in pids if base_parts is not None and p not in base_parts]
        if gone:
            raise SetDeckError("bad_choice", f"{path} — 원본 덱에 없는 파트입니다({', '.join(map(str, gone[:5]))})", slot=path, pids=gone)
        if level is None:
            plan.needs.append({"slot": path, "what": "level", "why": "부품 앱이 모델 수준을 여럿 냈습니다", "options": levels})
        if not pids:
            why = ("구성의 파트 번호는 다른 덱에서 읽은 것이라 쓰지 않았습니다" if s["deck_pids"] and not here
                   else s["why"] or "이 자리가 원본 덱의 어느 파트인지 구성에 없습니다")
            plan.needs.append({"slot": path, "what": "pids", "why": why, "options": None})
        # 나눠 쓰는 자리 — 구성이 말한 것은 구성의 번호에 대한 것이다. 모르거나 일부만 찾았으면 사람이 확인하기 전에는 켜지 않는다
        sure = pids == known[path] and s["shared"] is not None and not s["why"] or asked.get("alone") is True or (before.get("alone") is True and before.get("pids") == pids)
        if pids and not sure:
            plan.needs.append({"slot": path, "what": "alone", "options": None, "pids": pids,
                               "why": s["why"] or "이 번호를 다른 자리와 나눠 쓰는지 구성이 말하지 않았습니다. 나눠 쓰면 이웃 자리의 메시까지 비워집니다"})
        if level is None or not pids:
            continue
        deck = fits[levels.index(level)]
        where = stand(d, doc, deck)
        if where is None:
            out("조각이 부품 앱의 좌표로 되어 있는데 놓을 자리를 모릅니다. StepForge 에서 자리를 정하십시오")
            continue
        # 구성이 말한 나눠 쓰기는 사람이 번호를 더하거나 빼도 그대로다 — 어느 번호를 나눠 쓰는지는 구성이 가르지 않는다
        mates = sorted({*(s["shared"] or [] if set(pids) & set(known[path]) else []), *(p for p, got in known.items() if p != path and set(got) & set(pids))})
        if mates:
            raise SetDeckError("pid_shared", f"{path} — 원본 덱에서 다른 자리와 파트 번호를 나눠 씁니다({', '.join(mates[:5])}). 이 자리만 바꿀 수 없으므로 "
                                             "원본 덱에서 두 자리의 파트를 나눈 뒤 다시 지으십시오", slot=path, pids=pids, shared_with=mates)
        plan.on.append({"slot": path, "rel": s["rel"], "alone": asked.get("alone") is True or before.get("alone") is True, "app": d["app"], "item": d["item"], "version": d["version"], "level": level, "groups": sorted(d["groups"]),
                        "pids": pids, "deck": deck, "bundle": found, "where": where, "bodies": deck["bodies"]})
    if missing:
        text = ", ".join(f"{m['slot']}({'지문이 다름' if m['why'] == 'sha256' else '묶음이 없음'})" for m in missing[:5])
        raise SetDeckError("bundle_mismatch", f"켠 자리의 묶음이 구성과 맞지 않습니다 — {text}", bundles=missing)
    if (rows := sum(len(b) for s in plan.on for b in s["bodies"].values())) > ROWS_MAX:
        raise SetDeckError("too_large", f"켠 자리의 몸체를 모두 더하면 {rows:,}개입니다. {ROWS_MAX:,}개까지 한 덱에 켤 수 있습니다")
    taken: dict[int, str] = {}
    for s in plan.on:
        if both := [p for p in s["pids"] if p in taken]:
            raise SetDeckError("pid_shared", f"두 자리가 파트 {both[0]} 하나를 나눠 씁니다({taken[both[0]]} · {s['slot']}). 한 자리만 바꿀 수 없습니다",
                               slot=s["slot"], pids=both, shared_with=[taken[both[0]]])
        taken.update({p: s["slot"] for p in s["pids"]})
    if plan.on and deck_units is None:
        plan.needs.append({"slot": None, "what": "deck_units", "why": "원본 덱의 단위를 밀도의 크기로 가리지 못했습니다", "options": list(GRAMS)})
    for n, s in enumerate(plan.on, 1):
        s["key"] = f"s{n}"
        s["fragment"] = f"s{n}_{s['deck']['file']}"
        s["fragment_extra"] = f"s{n}_{s['deck']['extra_file']}" if s["deck"]["extra_file"] else None
        s["pose"] = pose(s["where"], 1e-3 if deck_units == "kg-m-s" else 1.0)
    return plan


def slot_args(plan: Plan, folder: str) -> list[dict]:
    """place_fragment 의 slots — 자리의 이름은 s1, s2 … 로 준다(StepForge 의 path 는 `/` 로 시작해 파일 경로로 읽힌다)."""
    return [{"slot": s["key"], "fragment": f"{folder}/{s['fragment']}", **({"fragment_extra": f"{folder}/{s['fragment_extra']}"} if s["fragment_extra"] else {}),
             "target_pids": s["pids"], **s["pose"], "fragment_units": s["deck"]["units"]} for s in plan.on]


def notes(plan: Plan) -> dict:
    """잡이 끝난 뒤 기록을 지을 때 쓸 것 — 세션 폴더에 둔다."""
    cells = ("key", "slot", "rel", "app", "item", "version", "level", "groups", "pids", "alone", "bodies")
    return {"deck_units": plan.deck_units, "cad_only": plan.cad_only, "refit": [r["slot"] for r in plan.refit],
            "slots": [{**{k: s[k] for k in cells}, "deck_sha256": s["deck"]["sha256"]} for s in plan.on]}


# ── 기록 setdeck/1 ──────────────────────────────────────────────────────

def _cards(refs: list[dict], prefix: str) -> list[dict]:
    out = []
    for r in refs:
        row = {"id": r.get("id"), "title": r.get("title"), "keyword": r.get("keyword")}
        if str(r.get("keyword") or "").startswith(prefix) and row not in out:
            out.append(row)
    return out


def build_record(note: dict, report: dict, *, base: list[tuple[str, str]], deck: list[tuple[str, str]], config: dict, commit: str | None) -> dict:
    """place_fragment 의 보고서 → setdeck/1. base · deck 은 [(파일, 지문)] — 주 덱이 처음이다."""
    results = {r["slot"]: r["result"] for r in report["slots"]}
    gram, rows = GRAMS.get(note["deck_units"]), []
    for s in note["slots"]:
        got = results[s["key"]]
        came, went = got["new_parts"], got["removed_parts"]
        bodies = lambda p: s["bodies"].get(str(p["fragment_pid"])) or [{"body": None, "body_uid": None}]
        whole = gram is not None and all(isinstance(p.get("mass"), (int, float)) for p in came + went)
        rows.append({**{k: s[k] for k in ("slot", "rel", "app", "item", "version", "level", "groups", "deck_sha256")},
                     "pids_out": [{"pid": p["pid"], "name": p["title"]} for p in went],
                     "pids_in": [{"pid": p["pid"], "name": p["title"], **b} for p in came for b in bodies(p)],
                     "contacts": _cards(got["references"], "*CONTACT"), "sets": _cards(got["references"], "*SET_"),
                     "mass_delta_g": float(f"{(sum(p['mass'] for p in came) - sum(p['mass'] for p in went)) * gram:.6g}") if whole else None})
    return {"schema": RECORD, "made_by": {"app": "dynaforge", "commit": commit}, "base": files_block(base), "deck": files_block(deck),
            "config": {k: config.get(k) for k in ("id", "project", "revision", "name", "choice_key")}, "slots": rows,
            "cad_only": note["cad_only"], "refit": note["refit"], "later": []}


def files_block(files: list[tuple[str, str]]) -> dict:
    return {"files": [{"file": name, "sha256": sha} for name, sha in files]}


def dump_record(record: dict) -> bytes:
    return (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def read_record(raw: bytes) -> dict | None:
    """읽을 수 있는 setdeck/1 이면 그것 — 쓰는 칸의 꼴까지 본다(부품 앱이 올린 파일이기도 하다)."""
    try:
        doc = json.loads(raw)
        if doc["schema"] != RECORD or not doc["deck"]["files"] or not isinstance(doc["slots"], list):
            return None
        for side in ("base", "deck"):
            [(f["file"] + "", f["sha256"] + "") for f in doc[side]["files"]]
        doc.update({k: list(doc.get(k) or []) for k in ("cad_only", "refit", "later")})
        for s in doc["slots"]:
            place_key(s) + ""
            if not s["slot"] and not s.get("rel"):
                s["app"] + s["item"] + ""
            s.update({k: list(s.get(k) or []) for k in ("groups", "pids_out", "contacts", "sets")})
            [(p["pid"] + 0, (p.get("name") or "") + "") for p in s["pids_out"]]
            [(p["pid"] + 0, (p.get("name") or "") + "", (p.get("body") or "") + "") for p in s["pids_in"]]
        [(c["slot"] + "", c["why"] + "") for c in doc["cad_only"]]
        return doc
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def tells(record: dict | None, files: list[tuple[str, str]]) -> bool:
    """이 기록이 그 덱의 것인가 — 주 덱과 부르는 파일의 지문이 모두 같다(이름은 보지 않는다 — 다른 세션으로 옮기면 바뀐다)."""
    return record is not None and [f["sha256"].lower() for f in record["deck"]["files"]] == [sha.lower() for _, sha in files]


def lost_parts(record: dict, parts: dict[int, str]) -> list[dict]:
    """기록의 켠 부품 가운데 이 덱에 번호와 이름까지 남아 있지 않은 것 — 몸체가 여럿인 파트도 한 줄이다."""
    def same(a: str | None, b: str | None) -> bool:
        a, b = (a or "").strip(), (b or "").strip()
        # UTF-8 이 아닌 제목은 보고서와 덱의 표가 다르게 푼다(깨진 글자 · Latin-1) — 그때는 ASCII 글자만 견준다
        return a == b or "\ufffd" in b and _ascii(a) == _ascii(b)
    return list({p["pid"]: p for s in record["slots"] for p in s["pids_in"] if p["pid"] not in parts or not same(parts[p["pid"]], p.get("name"))}.values())


def _ascii(v: str) -> str:
    return re.sub(r"[^\x20-\x7e]+", "?", v)


def carry_record(record: dict, files: list[tuple[str, str]], *, tool: str, commit: str | None) -> dict:
    """덱을 더 고친 도구가 기록을 잇는다 — 지문을 새로 적고 한 줄을 더한다."""
    return {**record, "deck": files_block(files),
            "later": [*(record.get("later") or []), {"tool": tool, "commit": commit, "from_sha256": record["deck"]["files"][0]["sha256"]}]}


def body_pids(record: dict | None, uids: dict[str, str], stale: str | None = None) -> tuple[dict[str, list[int]], list[dict]]:
    """설치 정보(setinstall/1)에 있는 상세의 몸체가 켠 덱의 어느 파트인가 — ({path: 파트 번호}, 알릴 것 [{field, text}]).

    uids 는 {path: body_uid}(body_uid 가 있는 부품만), stale 은 이 덱과 맞지 않는 기록 파일의 이름이다. 지은 과제의 몸체는 `<자리 path>/<몸체 이름>` 이고
    맨 앞의 과제 이름이 원본과 다르다. 그래서 rel 과 몸체 이름으로 path 의 끝을 맞추고, 여럿이 맞으면 rel 이 가장 긴 것을 쓴다."""
    if not uids:
        return {}, []
    if record is None:
        return {}, [{"field": "setdeck", "text": f"덱 옆의 기록({stale})이 이 덱과 맞지 않아 상세의 몸체가 어느 파트인지 읽지 않았습니다." if stale
                     else f"설치 정보에는 켠 상세의 몸체가 {len(uids)}개 있는데 이 덱에는 상세를 켠 기록이 없습니다. CAD 와 덱에서 켠 자리가 같은지 보십시오."}]
    inside, outside, head = {}, {}, None
    for s in record["slots"]:
        if rel := s.get("rel"):
            head = s["slot"][:-len(rel)] if head is None and s["slot"].endswith(rel) else head
            for p in s["pids_in"]:
                if p.get("body"):
                    inside.setdefault(f"{rel.strip('/')}/{p['body']}", ([], p.get("body_uid")))[0].append(p["pid"])
    for c in record.get("cad_only") or []:
        if head and c["slot"].startswith(head):
            outside[c["slot"][len(head):].strip("/")] = c["why"]
    found, lost = {}, {}
    for path, uid in uids.items():
        why = "이 덱에 없는 몸체입니다. CAD 와 덱에서 켠 자리나 묶음이 다릅니다"
        for tail in (path[i + 1:] for i, c in enumerate(path) if c == "/"):          # 긴 끝부터
            pids, mark = inside.get(tail, (None, None))
            if pids and mark in (None, uid):
                found[path] = pids
                break
            if pids or (slot := tail.rpartition("/")[0]) in outside:
                why = "덱에 든 것과 이름은 같고 번호(body_uid)가 다른 몸체입니다" if pids else f"덱에는 원래 메시로 들어간 자리입니다({outside[slot]})"
                break
        if path not in found:
            lost.setdefault(why, []).append(path)
    return found, [{"field": "setdeck", "text": f"{why} — {', '.join(rows[:5])}{f' 외 {len(rows) - 5}개' if len(rows) > 5 else ''}"} for why, rows in lost.items()]


def off_record(files: list[tuple[str, str]], commit: str | None) -> dict:
    """모두 끈 덱(원본)을 뒤에 고칠 때의 바탕 — 자리가 비어 있다."""
    return {"schema": RECORD, "made_by": {"app": "dynaforge", "commit": commit}, "base": files_block(files), "deck": files_block(files), "config": None,
            "slots": [], "cad_only": [], "refit": [], "later": []}


# ── 견주기 ─────────────────────────────────────────────────────────────

def same_parts(a: dict | None, b: dict | None) -> dict[int, int]:
    """두 켠 덱에서 같은 상세의 부품 — {a 의 PID: b 의 PID}. 자리(rel)가 같고 몸체 이름으로 이어지는 파트다(번호는 구성마다 달라진다). 몸체 이름이 없으면 제목으로 본다.

    같은 조각을 넣었으면 적힌 차례가 곧 짝이다. 조각이 다르면 한 파트에 몸체가 여럿이고 한 몸체가 파트 여럿에 들 수 있다(적층 셸). 여럿이 이어지면 제목까지 모두 맞을
    때만 짝짓는다 — 모델 수준이 달라 한 파트가 저쪽의 여러 파트이면 짝이 없다. 짝은 늘 일대일이다(둘이 하나로 가면 견주는 쪽에서 파트 하나가 사라진다)."""
    def index(r: dict | None) -> dict:
        places: dict = {}                                                # 자리 → (조각의 지문들, {PID: (제목, 몸체 이름들)})
        for s in (r or {}).get("slots") or []:
            marks, parts = places.setdefault(place_key(s), ([], {}))
            marks.append(s.get("deck_sha256"))
            for p in s["pids_in"]:
                parts.setdefault(p["pid"], (p.get("name") or "", set()))[1].add(p.get("body") or p.get("name"))
        return places
    x, y, out = index(a), index(b), {}
    for place in (k for k in x if k in y):
        (marks_a, left), (marks_b, right) = x[place], y[place]
        if marks_a == marks_b and None not in marks_a and [n for n, _ in left.values()] == [n for n, _ in right.values()]:
            out.update(zip(left, right))
            continue
        for i, j in _joined(left, right):
            i, j = sorted(i, key=lambda n: left[n][0]), sorted(j, key=lambda n: right[n][0])
            names = [left[n][0] for n in i]
            if len(i) == len(j) == 1 or len(set(names)) == len(names) and names == [right[n][0] for n in j]:
                out.update(zip(i, j))
    return out


def _joined(left: dict, right: dict) -> list[tuple[list[int], list[int]]]:
    """몸체 이름으로 이어진 파트의 묶음마다 (왼쪽 PID, 오른쪽 PID) — 적힌 차례대로."""
    holds: dict = {}
    order = [(side, pid) for side, parts in enumerate((left, right)) for pid in parts]
    for side, pid in order:
        for body in (left, right)[side][pid][1] - {None}:
            holds.setdefault(body, []).append((side, pid))
    rank, seen, out = {at: n for n, at in enumerate(order)}, set(), []
    for first in order[:len(left)]:
        todo, got = [first], []
        while todo:
            if (at := todo.pop()) not in seen:
                seen.add(at)
                got.append(at)
                for body in (left, right)[at[0]][at[1]][1]:
                    todo += holds.pop(body, [])                      # 한 몸체는 한 번만 따라간다
        got.sort(key=rank.__getitem__)
        out.append(([pid for side, pid in got if side == 0], [pid for side, pid in got if side == 1]))
    return [row for row in out if row[0] and row[1]]


def pairing(a: dict | None, b: dict | None) -> tuple[dict[int, int], set[int], set[int]]:
    """덱 비교에 줄 것 — (같은 부품의 짝, a 에서 켠 PID, b 에서 켠 PID)."""
    on = lambda r: {p["pid"] for s in (r or {}).get("slots") or [] for p in s["pids_in"]}
    return same_parts(a, b), on(a), on(b)


def same_base(a: dict | None, b: dict | None) -> bool | None:
    """두 켠 덱의 원본이 같은 파일들인가 — 기록이 한쪽뿐이면 None."""
    marks = lambda r: [f["sha256"].lower() for f in r["base"]["files"]]
    return marks(a) == marks(b) if a and b else None


def slot_table(a: dict | None, b: dict | None) -> list[dict]:
    """자리마다 두 덱이 고른 것 — [{slot, replaced, a, b, same}](slot 은 rel, 없으면 path, 자리를 모르면 None. replaced 는 원본에서 빠진 부품의 이름). 켜지 않은 쪽은 None."""
    cells = ("app", "item", "version", "level", "groups", "deck_sha256", "mass_delta_g")

    def index(r: dict | None) -> dict:
        out, seen = {}, {}
        for s in (r or {}).get("slots") or []:
            k = place_key(s)
            seen[k] = seen.get(k, 0) + 1                      # 자리를 모르는 같은 항목이 둘이면 적힌 차례로 짝짓는다
            out[k, seen[k]] = s
        return out
    x, y = index(a), index(b)
    pick = lambda s: {k: s.get(k) for k in cells} if s else None
    return [{"slot": s.get("rel") or s["slot"], "replaced": [p.get("name") or str(p["pid"]) for p in s["pids_out"]], "a": pick(x.get(k)), "b": pick(y.get(k)),
             "same": pick(x.get(k)) == pick(y.get(k))} for k in sorted({*x, *y}) for s in [x.get(k) or y[k]]]
