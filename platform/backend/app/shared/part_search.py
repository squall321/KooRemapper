# 파트 찾기 — 부품 사전(한글 ↔ 영문 · 약어) · 흐린 일치 · (설정이 있으면) LLM 보조로 덱의 파트 표에서 질의에 맞는 파트를 고른다
"""사용자 결정 12-02 「사전 + LLM 보조」(계획 docs/01-plan/features/group-view-1202.plan.md §2 D).

CAE 덱의 파트 이름은 약어 · 코드가 많다(`BKT_CAM_L` · `BATT_CELL` · `SUS_PLATE_02`). 그래서 뜻 찾기의 첫 길은 임베딩이 아니라 사전이다 —
「카메라 브라켓」 을 `CAM` · `BKT` 로 펼쳐 이름의 낱말과 맞춘다. 질의는 **단위**(사전 개념 하나 또는 낱말 하나)로 쪼개고, 파트가 단위를
몇 개 채우는가로 점수를 낸다(둘 다 채운 파트가 하나만 채운 파트보다 위). 사전으로 다 채우는 파트가 없을 때만 LLM 에 파트 목록을 주고
뜻으로 고르게 한다 — 목록 밖 PID 는 버리고, 닿지 않거나 늦으면 사전 결과만 돌려준다(그렇다고 말한다).
"""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass, field

# (개념, 한글 낱말, 영문 낱말 · 약어). 영문은 소문자 낱말로 맞추고(파트 이름을 낱말로 쪼갠 뒤), 한글은 질의 안의 부분 글자로 찾는다.
LEXICON: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    # 기기 부품
    ("battery", ("배터리", "전지", "파우치", "셀"), ("battery", "batt", "bat", "cell", "pouch", "lib")),
    ("display", ("디스플레이", "화면", "액정", "패널"), ("display", "disp", "lcd", "oled", "amoled", "panel", "dsp")),
    ("glass", ("유리", "커버유리", "윈도우", "강화유리"), ("glass", "window", "cg", "ctg", "wdw", "gls")),
    ("front", ("전면", "앞면", "프론트"), ("front", "fr", "frt", "fc")),
    ("rear", ("후면", "뒷면", "배면", "뒷판", "백커버"), ("rear", "back", "bc", "rr", "bcover")),
    ("cover", ("커버", "덮개", "뚜껑"), ("cover", "cvr", "cov", "lid", "cap")),
    ("camera", ("카메라", "렌즈"), ("camera", "cam", "cmr", "lens", "cma")),
    ("deco", ("데코", "장식"), ("deco", "decoration", "trim", "ring")),
    ("bracket", ("브라켓", "브래킷", "받침", "지지대"), ("bracket", "bkt", "brkt", "brk", "holder", "support")),
    ("frame", ("프레임", "하우징", "케이스", "몸체", "본체", "중간판"), ("frame", "housing", "case", "body", "chassis", "mid", "midframe", "hsg", "frm")),
    ("pcb", ("기판", "회로기판", "메인보드", "보드"), ("pcb", "pba", "board", "mlb", "mainboard", "pcba", "subpcb", "subpba")),
    ("fpcb", ("연성기판", "연성", "플렉스"), ("fpcb", "fpc", "flex", "ffc")),
    ("connector", ("커넥터", "단자", "포트", "잭"), ("connector", "conn", "con", "cnt", "b2b", "usb", "port", "jack", "receptacle")),
    ("shield", ("쉴드", "쉴드캔", "차폐"), ("shield", "shieldcan", "sc", "emi")),
    ("speaker", ("스피커", "리시버"), ("speaker", "spk", "receiver", "rcv", "rec")),
    ("mic", ("마이크",), ("mic", "microphone")),
    ("motor", ("모터", "진동", "진동자"), ("motor", "vib", "vibrator", "haptic", "lra")),
    ("button", ("버튼", "키", "전원키", "볼륨"), ("button", "btn", "key", "sidekey", "power", "volume", "vol")),
    ("antenna", ("안테나",), ("antenna", "ant", "lds")),
    ("tape", ("테이프", "접착", "접착제", "본드"), ("tape", "adhesive", "adh", "bond", "glue", "psa", "dst", "oca")),
    ("foam", ("폼", "쿠션", "완충", "완충재", "스폰지", "패드", "흡수재"), ("foam", "cushion", "buffer", "sponge", "poron", "pad")),
    ("screw", ("나사", "스크류", "볼트"), ("screw", "scr", "bolt", "fastener")),
    ("chip", ("칩", "패키지", "반도체", "프로세서", "메모리"), ("chip", "pkg", "package", "ic", "ap", "soc", "bga", "dram", "ufs", "pmic", "subpkg")),
    ("solder", ("솔더", "납", "범프"), ("solder", "sb", "bump", "ball", "joint")),
    ("underfill", ("언더필",), ("underfill", "uf")),
    ("thermal", ("방열", "열", "냉각", "베이퍼챔버"), ("heat", "thermal", "vc", "vapor", "tim", "heatsink", "spreader", "graphite")),
    ("sim", ("심트레이", "유심", "트레이"), ("sim", "tray", "simtray")),
    ("hinge", ("힌지", "경첩"), ("hinge", "hng")),
    ("pen", ("펜", "스타일러스"), ("pen", "spen", "stylus")),
    ("insulator", ("절연", "절연체", "절연시트"), ("insulator", "insulation", "mylar", "kapton")),
    ("stiffener", ("보강판", "보강", "스티프너"), ("stiffener", "stf", "reinforce", "rib")),
    ("plate", ("판", "플레이트", "시트"), ("plate", "plt", "sheet", "sht")),
    # 배터리 셀 안
    ("cathode", ("양극", "양극재"), ("cathode", "positive", "pos", "nmc", "ncm", "lco", "lfp", "nca")),
    ("anode", ("음극", "음극재"), ("anode", "negative", "neg", "graphite", "gr", "si")),
    ("separator", ("분리막", "세퍼레이터"), ("separator", "sep", "pe", "pp")),
    ("collector", ("집전체", "집전박", "포일"), ("cc", "collector", "foil")),
    ("electrolyte", ("전해질", "전해액"), ("electrolyte", "elyte")),
    ("tab", ("탭", "리드"), ("tab", "lead")),
    ("pcm", ("보호회로", "보호회로모듈"), ("pcm", "pcb", "bms")),
    # 해석 소품
    ("impactor", ("임팩터", "충격체", "충돌체", "추", "공"), ("impactor", "striker", "ball", "sphere", "indenter", "hammer", "punch", "rod")),
    ("ground", ("바닥", "지면", "낙하판", "벽", "강체판"), ("ground", "floor", "wall", "rigid", "rigidwall", "base", "table")),
    # 재질(파트 이름과 재질 이름 모두에서 찾는다)
    ("aluminum", ("알루미늄", "알미늄"), ("al", "aluminum", "aluminium", "al6061", "al7075", "a6061", "a7075")),
    ("stainless", ("스테인리스", "스테인레스", "서스"), ("sus", "stainless", "sts", "sus304", "sus316")),
    ("copper", ("구리", "동"), ("cu", "copper")),
    ("plastic", ("플라스틱", "수지", "사출"), ("plastic", "resin", "pc", "abs", "pa", "pbt", "pom", "lcp", "ppa")),
    ("rubber", ("고무", "실리콘"), ("rubber", "silicone", "elastomer", "tpu", "epdm")),
    ("magnesium", ("마그네슘",), ("mg", "magnesium", "az91")),
    ("titanium", ("티타늄",), ("ti", "titanium")),
    ("steel", ("강", "철", "강철"), ("steel", "st", "spcc", "sk")),
)

_SPLIT = re.compile(r"[^0-9a-z가-힣]+")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
_ALNUM = re.compile(r"(?<=[a-z])(?=[0-9])|(?<=[0-9])(?=[a-z])")

# 파트를 넣는 점수 문턱 — 단위 하나라도 채우면 넣고(0.55 이상), 다 채우면 0.95 다. 흐린 일치는 그보다 낮게 친다.
INCLUDE_AT = 0.45
FULL_AT = 0.9


def norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "")


def tokens(s: str) -> list[str]:
    """이름을 낱말로 — 밑줄 · 기호 · 낙타 꼴(BktCam) · 글자와 숫자 사이(PCB2)에서 자른다. 소문자."""
    s = _CAMEL.sub(" ", norm(s)).lower()
    out: list[str] = []
    for w in _SPLIT.split(s):
        out.extend(x for x in _ALNUM.sub(" ", w).split() if x)
    return out


@dataclass
class Unit:
    """질의의 단위 — 사전 개념 하나(낱말 여럿 중 하나면 채운다) 또는 사전에 없는 낱말 하나."""
    label: str                     # 사람에게 보일 이름(질의에 적힌 꼴)
    terms: frozenset[str]          # 맞으면 채우는 낱말(소문자) — 한글 낱말은 부분 글자로 본다
    concept: str | None = None
    typed: str | None = None       # 사람이 친 영문 낱말 그대로 — 그 낱말로 맞으면 사전으로 넓혀 맞은 것보다 위


def parse_query(q: str) -> list[Unit]:
    """질의를 단위로 — 한글은 사전 낱말을 부분 글자로 찾아 떼어 내고(「카메라브라켓」 도), 영문은 낱말마다 사전에 있으면 개념으로."""
    text = norm(q).lower().strip()
    units: list[Unit] = []
    rest = text
    # 한글 — 긴 낱말부터 떼어 낸다(「커버유리」 가 「커버」 · 「유리」 보다 먼저)
    ko_terms = sorted(((k, c, ko, en) for c, ko, en in LEXICON for k in ko), key=lambda x: -len(x[0]))
    seen: set[str] = set()
    for k, c, ko, en in ko_terms:
        if len(k) < 2 and k not in rest.split():   # 한 글자(셀 · 키 · 판 · 공 · 동 · 강 · 열 · 납 · 추)는 따로 쓴 낱말일 때만
            continue
        if k in rest:
            rest = rest.replace(k, " ")
            if c not in seen:
                seen.add(c)
                units.append(Unit(label=k, terms=frozenset(en) | frozenset(ko), concept=c))
    for w in tokens(rest):
        hit = next(((c, ko, en) for c, ko, en in LEXICON if w in en), None)
        if hit:
            if hit[0] not in seen:
                seen.add(hit[0])
                units.append(Unit(label=w, terms=frozenset(hit[2]) | frozenset(hit[1]), concept=hit[0], typed=w))
        elif re.search(r"[가-힣]", w):
            units.append(Unit(label=w, terms=frozenset({w})))
        else:
            # 사전 낱말의 오타(camra → camera) — 네 글자 이상이고 아주 닮았을 때만 개념으로 푼다
            near = max(((difflib.SequenceMatcher(None, w, t).ratio(), c, ko, en, t) for c, ko, en in LEXICON for t in en if len(t) >= 4),
                       default=None) if len(w) >= 4 else None
            if near and near[0] >= 0.85 and near[1] not in seen:
                seen.add(near[1])
                units.append(Unit(label=f"{w}→{near[4]}", terms=frozenset(near[3]) | frozenset(near[2]), concept=near[1]))
            else:
                units.append(Unit(label=w, terms=frozenset({w})))
    return units


def _part_text(p: dict) -> tuple[list[str], list[str], str]:
    """(이름 낱말, 재질 낱말, 이름 원문 소문자)."""
    title = str(p.get("title") or "")
    m = p.get("material") or {}
    mats = " ".join(str(x) for x in (((m.get("kfile") or {}).get("name")), ((m.get("db") or {}).get("name")),
                                    ((m.get("db") or {}).get("category"))) if x)
    return tokens(title), tokens(mats), norm(title).lower()


def _unit_hit(u: Unit, title_toks: list[str], mat_toks: list[str], title_raw: str) -> tuple[float, str] | None:
    """단위 하나를 이 파트가 채우나 — (무게, 까닭). 친 낱말 그대로 1.0 · 사전으로 넓혀 0.9 · 재질 0.7 · 흐린 낱말 0.75."""
    if u.typed and u.typed in title_toks:
        return 1.0, f"이름에 {u.typed.upper()}"
    for t in u.terms:
        if re.search(r"[가-힣]", t):
            if t in title_raw:
                return 1.0, f"이름에 「{t}」"
            continue
        if t in title_toks:
            return (0.9, f"사전 {u.label}→{t.upper()}") if u.concept else (1.0, f"이름에 {t.upper()}")
    for t in u.terms:
        if not re.search(r"[가-힣]", t) and t in mat_toks:
            return 0.7, f"재질 {t.upper()}" + (f"({u.label})" if t != u.label else "")
    if not u.concept and len(u.label) >= 3 and not re.search(r"[가-힣]", u.label):
        best = max((difflib.SequenceMatcher(None, u.label, w).ratio() for w in title_toks if len(w) >= 3), default=0.0)
        if best >= 0.8:
            return 0.75, f"비슷한 이름({u.label})"
    return None


@dataclass
class Hit:
    pid: int
    title: str
    score: float
    how: str
    why: list[str] = field(default_factory=list)

    def out(self) -> dict:
        return {"pid": self.pid, "title": self.title, "score": round(self.score, 3), "how": self.how, "why": self.why}


def search_lexicon(parts: list[dict], q: str) -> list[Hit]:
    """사전 · 흐린 일치. 점수 = 0.55 + 0.4 × (채운 단위 무게 합 ÷ 단위 수). PID 를 숫자로 주면 그 파트가 맨 위."""
    q = (q or "").strip()
    if not q:
        return []
    hits: dict[int, Hit] = {}
    if q.isdigit():
        for p in parts:
            if int(p.get("pid", -1)) == int(q):
                hits[p["pid"]] = Hit(p["pid"], str(p.get("title") or ""), 1.0, "pid", [f"PID {q}"])
    units = parse_query(q)
    if units:
        for p in parts:
            tt, mt, raw = _part_text(p)
            got = [h for h in (_unit_hit(u, tt, mt, raw) for u in units) if h]
            if not got:
                continue
            cover = sum(w for w, _ in got) / len(units)
            score = 0.55 + 0.4 * cover
            how = "lexicon" if any(u.concept for u in units) else ("fuzzy" if any("비슷한" in y for _, y in got) else "name")
            if score >= INCLUDE_AT and (p["pid"] not in hits or hits[p["pid"]].score < score):
                hits[p["pid"]] = Hit(p["pid"], str(p.get("title") or ""), score, how, [y for _, y in got])
    # 단위 없이도 질의 전체가 이름과 흐리게 닮았으면(오타) — 낮게
    ql = norm(q).lower()
    if len(ql) >= 4 and not re.search(r"[가-힣]", ql):
        for p in parts:
            if p["pid"] in hits:
                continue
            r = difflib.SequenceMatcher(None, ql, norm(str(p.get("title") or "")).lower()).ratio()
            if r >= 0.75:
                hits[p["pid"]] = Hit(p["pid"], str(p.get("title") or ""), 0.4 + 0.2 * r, "fuzzy", ["비슷한 이름"])
    return sorted(hits.values(), key=lambda h: (-h.score, h.pid))


# ── LLM 보조(OpenAI 꼴 /v1/chat/completions) ──
_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_CACHE_MAX = 256
LLM_MAX_PARTS = 4000


def _llm_prompt(parts: list[dict], q: str) -> list[dict]:
    lines = []
    for p in parts[:LLM_MAX_PARTS]:
        m = p.get("material") or {}
        mat = (m.get("db") or {}).get("name") or (m.get("kfile") or {}).get("name") or ""
        lines.append(f"{p['pid']}: {p.get('title') or ''}" + (f" [{mat}]" if mat else ""))
    sys_msg = ("You match parts of an LS-DYNA finite-element model to a user's search query. Part names are often abbreviations or "
               "codes (BKT=bracket, CAM=camera, BATT=battery, FPCB=flexible PCB, SUS=stainless steel, PKG=chip package). The query may "
               "be Korean or English. Reply with JSON only: {\"pids\": [<pid>, ...], \"why\": \"<one short Korean sentence>\"}. "
               "Pick only pids from the list, best first, at most 20. If nothing fits, reply {\"pids\": [], \"why\": \"...\"}.")
    return [{"role": "system", "content": sys_msg},
            {"role": "user", "content": f"검색어: {q}\n\n파트 목록(pid: 이름 [재질]):\n" + "\n".join(lines)}]


def _parse_llm(text: str, valid: set[int]) -> tuple[list[int], str, int]:
    """답에서 첫 JSON 객체를 꺼내 목록 안의 PID 만 남긴다 — (pids, why, 버린 수). 꼴이 틀리면 ValueError."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("JSON 이 없습니다")
    d = json.loads(m.group(0))
    raw = d.get("pids")
    if not isinstance(raw, list):
        raise ValueError("pids 가 목록이 아닙니다")
    pids, dropped = [], 0
    for x in raw:
        try:
            v = int(x)
        except (TypeError, ValueError):
            dropped += 1
            continue
        if v in valid and v not in pids:
            pids.append(v)
        else:
            dropped += 1
    return pids[:20], str(d.get("why") or "")[:200], dropped


async def ask_llm(parts: list[dict], q: str, *, base_url: str, model: str, api_key: str, timeout_s: float,
                  cache_key: str) -> dict:
    """LLM 에 뜻으로 고르게 한다. 돌려주는 것 — {state: ok|error, pids, why, dropped, note}. 예외를 내지 않는다."""
    import httpx
    key = (cache_key, norm(q).lower(), model)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return {**_CACHE[key], "cached": True}
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    body = {"model": model, "messages": _llm_prompt(parts, q), "temperature": 0, "max_tokens": 600}
    try:
        async with httpx.AsyncClient(timeout=timeout_s, trust_env=False) as c:
            r = await c.post(url, json=body, headers=headers)
        if r.status_code != 200:
            return {"state": "error", "pids": [], "why": "", "dropped": 0, "note": f"LLM 이 HTTP {r.status_code} 로 답했습니다"}
        text = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        pids, why, dropped = _parse_llm(text, {int(p["pid"]) for p in parts})
    except httpx.TimeoutException:
        return {"state": "error", "pids": [], "why": "", "dropped": 0, "note": f"LLM 이 {timeout_s:g}초 안에 답하지 않았습니다"}
    except httpx.HTTPError as e:
        return {"state": "error", "pids": [], "why": "", "dropped": 0, "note": f"LLM 에 닿지 못했습니다({type(e).__name__})"}
    except (ValueError, KeyError, IndexError, AttributeError, TypeError) as e:
        return {"state": "error", "pids": [], "why": "", "dropped": 0, "note": f"LLM 답의 꼴이 틀렸습니다({e})"}
    res = {"state": "ok", "pids": pids, "why": why, "dropped": dropped,
           "note": f"목록 밖 PID {dropped}개를 버렸습니다" if dropped else ""}
    _CACHE[key] = res
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return res
