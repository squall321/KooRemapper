# 덱 하나의 요지 — 올릴 때 잰 메타만 읽어 질량 · 크기 · 시간 간격 · 해석 설정 · 눈에 띄는 것을 사람이 읽을 말로 낸다
"""덱을 다시 열지 않는다(계획 docs/01-plan/features/console-insight-1226.plan.md). 콘솔의 개요 탭과 MCP 가 같은 답을 읽는다.

여기 적힌 것은 사실과 어림이다. 합격 · 불합격을 가르지 않는다. 시간 간격은 LS-DYNA 이론서 26장의 식(요소 길이 ÷ 재질의 음속 × 0.9)으로 센 처음 값의
어림이다 — 부피 점성 · 접촉 강성 · 변형은 셈에 없다. 단위는 밀도의 크기로 짐작하고 그렇게 말한다.
"""
from __future__ import annotations

import math
import re

from app.modules.campaigns.angles import label_of
from app.modules.sessions.deck_compare import METAL, KG_M3, SOUND_MAX, SOUND_MIN, SYSTEMS, Deck, amount, density_unit, grams, whole_counts

TOP = 8                    # 목록마다 싣는 줄
G = 9.80665
SAFETY = 0.9               # TSSFAC 의 기본값
OUTLIER = 3.0              # 몇 파트만 풀어 이 배 넘게 빨라지면 말한다
LIGHT = 0.01               # 질량의 합이 제품의 이만큼이 안 되는 파트들은 「가벼운 묶음」 으로 본다
BULK = 3.0                 # 남은 파트를 다 합친 것보다 이 배 넘게 무겁고
BULK_FACE = 1.5            # 남은 파트의 상자 밖에 있는 강체이거나, 상자의 넓은 면이 남은 파트의 이 배를 넘으면 제품이 아니라 바닥판 따위로 보고 제품의 질량 · 크기에서 뺀다
PLOTS = 20                 # *DATABASE_BINARY_D3PLOT 이 없으면 LS-DYNA 가 종료 시간의 20분의 1마다 쓴다(Vol_I 16-32)
FEW_FRAMES = 10            # 이보다 적은 d3plot 은 충격의 봉우리를 놓치기 쉽다
MANY_FRAMES = 1000
POISSON = 0.3              # 푸아송비를 못 읽은 재질
LEVELS = ("error", "warn", "info")
RIGID = re.compile(r"MAT_(?:RIGID|0?20)$")
NULLS = re.compile(r"MAT_(?:NULL|0*9)$")
ELASTIC = re.compile(r"MAT_(?:ELASTIC|0*1|ORTHOTROPIC_ELASTIC|0*2)$")
MOTION = re.compile(r"\*(?:INITIAL_VELOCITY|LOAD_|BOUNDARY_PRESCRIBED|PART_INERTIA|AIRBAG|INITIAL_STRESS|INITIAL_FOAM|RIGIDWALL_\w*MO(?:VING|TION))")
SPEED = re.compile(r"\*(?:INITIAL_VELOCITY(?:_NODE|_RIGID_BODY|_GENERATION)?|PART_INERTIA)(?:_ID|_TITLE)?$")      # modelmeta 가 값을 읽는 속도 카드 — 0 이면 움직이지 않는다


def _title(p: dict) -> str:
    return f"{p['pid']}번 {p['title']}" if p["title"] else f"{p['pid']}번"


def _names(parts: dict, pids, n: int = 4) -> str:
    pids = sorted(pids)
    return ", ".join(_title(parts[i]) if i in parts else f"{i}번" for i in pids[:n]) + (f" 외 {len(pids) - n}개" if len(pids) > n else "")


def _speed(p: dict) -> tuple[float | None, bool]:
    """덱 단위의 음속과 푸아송비를 지어냈나 — 층 파트는 두께로 평균한 탄성계수와 밀도로."""
    rows = [(m["thickness"] or 0.0, m["modulus"], m["density"], m["poisson"]) for m in p["layers"]] or [(1.0, p["modulus"], p["density"], p["poisson"])]
    rows = [r for r in rows if r[0] > 0]
    if not rows or any(not e or not rho for _, e, rho, _ in rows):
        return None, False
    t = sum(r[0] for r in rows)
    e, rho = sum(r[0] * r[1] for r in rows) / t, sum(r[0] * r[2] for r in rows) / t
    known = [r[3] for r in rows if r[3] is not None]
    nu = sum(known) / len(known) if known else POISSON
    if not -1 < nu < 0.5 or e <= 0 or rho <= 0:
        return None, False
    stiff = 1 / (1 - nu * nu) if p["type"] == "shell" else (1 - nu) / ((1 + nu) * (1 - 2 * nu))
    return math.sqrt(e * stiff / rho), not known


def _steps(d: Deck, seconds: float | None) -> dict:
    """파트마다의 시간 간격 어림 — 작은 차례."""
    raw = {int(p["pid"]): p for p in d.mm.get("parts") or [] if isinstance(p, dict) and "pid" in p}
    rows, rigid, unknown, guessed, short = [], [], [], 0, False
    for pid, p in d.parts.items():
        if RIGID.search(p["material"] or ""):
            rigid.append(pid)
            continue
        got, edge = raw[pid].get("dt_len"), raw[pid].get("edge_len")
        length, eid = (got.get("min"), got.get("eid")) if isinstance(got, dict) else (None, None)
        if length is None and "dt_len" not in raw[pid] and isinstance(edge, dict):       # dt_len 을 재기 전 판이 올린 파일
            length, short = edge.get("min"), True
        c, made = _speed(p)
        if NULLS.search(p["material"] or "") or not length or not c:
            unknown.append(pid)
            continue
        guessed += made
        dt = SAFETY * length / c
        rows.append({"pid": pid, "title": p["title"], "dt": dt, "seconds": dt * seconds if seconds else None, "length": length, "element": eid,
                     "speed": c, "material": p["material"]})
    rows.sort(key=lambda r: r["dt"])
    return {"rows": rows, "rigid": sorted(rigid), "unknown": sorted(unknown), "poisson_assumed": guessed, "basis": "edge" if short else "element"}


def seconds_text(x: float | None) -> str:
    return amount(x, ((1.0, "s"), (1e-3, "ms"), (1e-6, "µs"), (1e-9, "ns")))


def _direction(v: list[float]) -> str:
    """속도가 향하는 덱의 축 — 26 방향 가운데 가장 가까운 것의 이름(캠페인 표와 같은 이름)."""
    size = math.sqrt(sum(x * x for x in v))
    return label_of((v[0] / size, v[1] / size, v[2] / size))[0]


def _face(box) -> float:
    """상자의 가장 넓은 면."""
    a, b = sorted(q - p for p, q in zip(*box))[1:]
    return a * b


def _within(box, rest) -> bool:
    """box 가 rest 안에 있나 — 살짝(rest 의 긴 변의 1%) 나온 것은 안으로 본다."""
    slack = 0.01 * max(q - p for p, q in zip(*rest))
    return all(rest[0][k] - slack <= box[0][k] and box[1][k] <= rest[1][k] + slack for k in range(3))


def _bulk(d: Deck) -> set[int]:
    """제품이 아닌 무거운 파트(바닥판 · 지그) — 파트 둘은 남긴다. 이것까지 합치면 휴대폰의 부품이 모두 「1% 도 안 되는 가벼운 파트」 가 된다. 무겁기만 한 파트(제품과
    크기가 같은 하우징)와 제품 안에 든 강체(내부 부품을 대신한 덩어리)는 제품이다. 바닥이 여러 장일 수 있어 무거운 차례로 몇 개를 함께 본다."""
    rows = sorted(((p["mass"], i) for i, p in d.parts.items() if p["mass"]), reverse=True)
    for n in range(min(len(rows) - 2, 8), 0, -1):
        out, rest = {i for _, i in rows[:n]}, d.box({i for _, i in rows[n:]})
        apart = lambda p: bool(RIGID.search(p["material"] or "") if not rest or not p["bbox"] else
                               not _within(p["bbox"], rest) and (RIGID.search(p["material"] or "") or _face(p["bbox"]) > BULK_FACE * _face(rest)))
        if rows[n - 1][0] > BULK * sum(m for m, _ in rows[n:]) and all(apart(d.parts[i]) for i in out):
            return out
    return set()


def _count(meta) -> tuple[dict, bool]:
    """이 파일의 키워드 수와, 그것이 덱의 다인가(인클루드를 부르면 다가 아니다)."""
    got = meta.get("keyword_counts") if isinstance(meta, dict) else None
    return got if isinstance(got, dict) else {}, whole_counts(meta) is not None and not meta.get("includes")


def overview(meta: dict | None, *, missing: list[str] | None = None, cards: dict | None = None, whole: bool = True) -> dict:
    """덱의 요지 — {measured, purpose, unit, facts, mass_parts, materials, time_step, run, ready, findings, headline}. purpose 는 무엇을 푸는 덱인지 한 문장.

    missing 은 덱이 부르는데 세션에 없는 파일, cards 는 덱과 그 인클루드에 든 키워드의 수, whole 은 그 수가 다인가(끝까지 세지 않은 파일이 있으면
    거짓). cards 를 주지 않으면 이 덱의 것만 본다. 다 보지 못한 덱에서는 있는 것만 있다고 하고 나머지는 모른다고 한다."""
    if cards is None:
        cards, whole = _count(meta)
    whole = whole and not missing
    d = Deck(meta)
    findings: list[dict] = []

    def say(level: str, code: str, title: str, detail: str = "", pids=(), op: str | None = None) -> None:
        findings.append({"level": level, "code": code, "title": title, "detail": detail, "pids": sorted(pids)[:30], "op": op})

    if missing:
        say("error", "include_missing", f"덱이 부르는 파일 {len(missing)}개가 세션에 없습니다",
            f"{', '.join(missing[:5])}. 덱에 적힌 이름 그대로 올리십시오. 이대로 돌리면 LS-DYNA 가 멈춥니다.")
    if not d.measured:
        return {"measured": False, "why": d.why_not(), "purpose": None, "unit": None, "facts": None, "mass_parts": [], "materials": [], "time_step": None, "run": None,
                "ready": [], "findings": _ranked(findings), "headline": "파트 표를 재지 못한 파일입니다."}

    parts, mm = d.parts, d.mm
    # ── 단위 — 재질마다의 밀도 크기로 본 것 가운데 가장 많은 것
    seen = d.units()
    unit = max(seen, key=lambda u: len(seen[u])) if seen else None
    to_g, to_mm, to_s, system = SYSTEMS.get(unit, (None, None, None, None))
    odd = {u: ids for u, ids in seen.items() if u != unit}
    for u, ids in odd.items():
        say("warn", "density_unit", f"밀도의 크기가 다른 파트와 어긋납니다 — {_names(parts, ids)}",
            f"이 파트의 밀도는 {u} 크기이고 나머지는 {unit} 크기입니다. 단위를 잘못 적으면 질량이 1,000배씩 어긋납니다.", ids, "matswap")

    # ── 사실
    bulk = _bulk(d)
    box = d.box(set(parts) - bulk)
    size = [q - p for p, q in zip(*box)] if box else None
    mass, unknown = d.mass()
    core = d.mass(set(parts) - bulk)[0]                       # 제품의 질량 — 바닥판 따위를 뺐다
    weigh = lambda m: grams(m * to_g) if to_g else f"{m:.3g}"
    by_type: dict[str, int] = {}
    for p in parts.values():
        by_type[p["type"] or "other"] = by_type.get(p["type"] or "other", 0) + (p["elements"] or 0)
    contacts = d.contacts
    ties = [c for c in contacts or [] if "TIED" in str(c["type"]) or "TIEBREAK" in str(c["type"])]
    facts = {"parts": len(parts), "elements": (meta or {}).get("elements"), "nodes": (meta or {}).get("nodes"), "elements_by_type": by_type,
             "materials": len({(p["material"], tuple(p["cards"] or ())) for p in parts.values()}), "contacts": len(contacts) if contacts is not None else None,
             "ties": len(ties) if contacts is not None else None, "mass": mass if mass else None, "mass_g": mass * to_g if mass and to_g else None,
             "mass_unknown": len(unknown), "size": size, "size_mm": [v * to_mm for v in size] if size and to_mm else None,
             "bulk": [{"pid": i, "title": parts[i]["title"], "mass": parts[i]["mass"], "grams": parts[i]["mass"] * to_g if to_g else None} for i in sorted(bulk)],
             "core_mass": core if mass else None, "core_mass_g": core * to_g if mass and to_g else None}
    ranked = sorted(((p["mass"], i) for i, p in parts.items() if p["mass"] and i not in bulk), reverse=True)
    mass_parts = [{"pid": i, "title": parts[i]["title"], "mass": m, "grams": m * to_g if to_g else None, "share": m / core} for m, i in ranked[:TOP]]
    kinds: dict[str, dict] = {}
    for p in parts.values():
        name = "적층" if p["layers"] else p["material"]
        row = kinds.setdefault(name or "재질 모름", {"material": name, "parts": 0, "mass": 0.0})
        row["parts"] += 1
        row["mass"] += p["mass"] or 0.0
    materials = sorted(({**k, "share": k.pop("mass") / mass if mass else None} for k in kinds.values()), key=lambda k: (-(k["share"] or 0), -k["parts"]))[:TOP]

    # ── 물성
    deformable = {i for i, p in parts.items() if not RIGID.search(p["material"] or "") and not NULLS.search(p["material"] or "")}
    fast, slow = set(), set()
    for i in deformable:
        for m in parts[i]["layers"] or [parts[i]]:
            u, scale = density_unit(m["density"]) if m["density"] else (None, None)
            if not (m["modulus"] and scale):
                continue
            c = math.sqrt(m["modulus"] / m["density"]) * scale
            if c > SOUND_MAX:
                fast.add(i)
            elif c < SOUND_MIN and m["density"] >= METAL * KG_M3[u]:
                slow.add(i)
    if fast:
        say("warn", "modulus_unit", f"탄성계수가 밀도에 견줘 너무 큽니다 — {_names(parts, fast)}", "Pa 값을 MPa 자리에 적지 않았는지 확인하십시오. 시간 간격도 그만큼 작아집니다.", fast, "matswap")
    if slow:
        say("warn", "modulus_unit", f"금속의 밀도인데 너무 무릅니다 — {_names(parts, slow)}", "GPa 값을 MPa 자리에 적지 않았는지 확인하십시오.", slow, "matswap")

    cards = {k.rstrip("+-%"): n for k, n in cards.items()}
    has = lambda *names: True if any(k.startswith(names) for k in cards) else False if whole else None
    run = mm.get("run") if isinstance(mm.get("run"), dict) else None
    val = lambda k: float(run[k]) if run and isinstance(run.get(k), (int, float)) else None
    # 암시 해석은 요소 크기가 시간 간격을 정하지 않는다. 동적 이완 카드가 함께 있으면 예하중만 암시로 풀고 본 해석은 양해다(IDRFLG 5).
    # IMFLAG 가 0 · 2 · 6 이면 카드가 있어도 양해로 푼다(2 는 끝난 뒤에만 암시, 6 은 푸는 사이에 고유값을 뽑는다 — Vol_I 12-319)
    explicit = val("imflag") in (0.0, 2.0, 6.0)
    implicit = has("*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_EIGENVALUE") is True and not has("*CONTROL_DYNAMIC_RELAXATION") and not explicit

    # ── 시간 간격
    steps = _steps(d, to_s)
    rows = steps["rows"]
    end, plot = val("endtim"), val("d3plot_dt")
    lasts = end if end and end > 0 else None               # 푸는 시간 — 0 이나 음수는 적지 않은 것과 같다
    factor = val("tssfac") or SAFETY
    floor = factor * abs(val("dt2ms") or 0.0)              # 질량 스케일링이 잡아 주는 아래 끝(Vol_I 12-579 DT2MS)
    time_step = None
    if rows and not implicit:
        natural = rows[0]["dt"] * factor / SAFETY
        used = max(natural, floor)
        gain = rows[1]["dt"] / rows[0]["dt"] if len(rows) > 1 else None
        cycles = lasts / used if lasts else None
        # 가벼운데 시간 간격을 붙잡는 파트들 — 작은 것부터 질량의 합이 제품의 1% 에 닿기 전까지. 질량을 모르는 파트에서 멈춘다
        light, held = 0, 0.0
        for r in rows[:-1]:
            m = parts[r["pid"]]["mass"]
            if not m or not core or held + m > LIGHT * core:
                break
            light, held = light + 1, held + m
        group = {"count": light, "pids": [r["pid"] for r in rows[:light]][:200], "share": held / core, "gain": rows[light]["dt"] / rows[0]["dt"],
                 "dt": rows[light]["dt"], "seconds": rows[light]["seconds"]} if light else None
        time_step = {"dt": used, "seconds": used * to_s if to_s else None, "natural": natural, "scaled": floor > natural, "governing": rows[0],
                     "gain": gain, "light": group, "parts": rows[:TOP], "after": rows[light:light + 3] if light > 0 else [], "cycles": cycles, "per_ms": 1e-3 / (used * to_s) if to_s else None,
                     **{k: steps[k] for k in ("rigid", "unknown", "poisson_assumed", "basis")}}
        if not time_step["scaled"] and rows[0]["pid"] not in fast.union(*odd.values()):      # 단위가 틀린 파트면 메시 탓이 아니다
            r = rows[0]
            of = "제품의" if bulk else "전체의"
            smallest = f"가장 작은 요소는 {_title(r)}의 {str(r['element']) + '번' if r['element'] else '것'}(길이 {r['length']:.3g})입니다. "
            if group and group["gain"] >= OUTLIER:
                who = f"{_title(r)} 하나가" if light == 1 else f"가벼운 파트 {light}개가"
                say("warn", "small_element", f"{who} 시간 간격을 붙잡고 있습니다 — {'이 파트' if light == 1 else '이 파트들'}만 풀면 {group['gain']:.3g}배 빨라집니다",
                    f"질량은 모두 합쳐 {of} {100 * group['share']:.2g}%입니다. {smallest}메시를 키우거나, 가벼우니 그 파트에만 질량 스케일링을 거는 것을 따져 보십시오.", group["pids"], "explicit")
            elif gain and gain >= OUTLIER:
                m = parts[r["pid"]]["mass"]
                heavy = "메시를 키울 수 있는지 보십시오." if not m or r["pid"] in bulk else f"질량이 {of} {100 * m / core:.2g}%라 질량 스케일링을 걸면 움직임이 달라질 수 있습니다. 메시를 키우는 쪽을 먼저 보십시오."
                say("warn", "small_element", f"{_title(r)} 하나가 시간 간격을 붙잡고 있습니다 — 이 파트만 풀면 {gain:.3g}배 빨라집니다", smallest + heavy, [r["pid"]])

    # ── 해석 설정
    velocity = run.get("velocity") if run else None
    speed = math.sqrt(sum(float(x) ** 2 for x in velocity["vector"])) if isinstance(velocity, dict) else None
    ms = speed * to_mm / 1e3 / to_s if speed and to_mm and to_s else None
    curve, wanted, plotted = val("d3plot_lcdt"), val("d3plot_npltc"), has("*DATABASE_BINARY_D3PLOT")
    # NPLTC 가 있으면 DT 대신 종료 시간 ÷ NPLTC, 간격을 곡선(LCDT)으로 주면 장 수를 셈하지 않는다(Vol_I 16-35)
    frames = None if curve else round(wanted) if wanted else round(lasts / plot) if lasts and plot else PLOTS if lasts and plotted is False else None
    setting = {"end": end, "end_s": lasts * to_s if lasts and to_s else None, "frames": frames, "plot": plot, "plot_s": plot * to_s if plot and to_s else None,
               "velocity": {"vector": velocity["vector"], "speed": speed, "m_s": ms, "drop_height_m": ms * ms / (2 * G) if ms else None,
                            "direction": _direction([float(x) for x in velocity["vector"]]), "local": bool(velocity.get("local")), "mixed": bool(velocity.get("mixed"))} if speed else None,
               "mass_scaling": floor > 0, "implicit": implicit, "unread": (run or {}).get("unread") or []}

    ready = []

    def check(key: str, state: bool | None, yes: str, no: str, op: str | None = None, dont_know: str | None = None) -> None:
        ready.append({"key": key, "state": "unknown" if state is None else "ok" if state else "missing", "op": op if state is False else None,
                      "text": yes if state else no if state is False else dont_know or
                      ("덱이 부르는 파일이 빠져 있어 알 수 없습니다" if missing else "카드를 다 세지 못해 알 수 없습니다")})

    steps_only = val("endcyc")
    garbled = next((t for u in setting["unread"] if (t := str(u).partition("*CONTROL_TERMINATION ENDTIM ")[2]) and "&" not in t), None)      # &변수 는 읽지 못해도 값이 있는 것이다
    terminated = True if lasts else None if garbled else has("*CONTROL_TERMINATION") if end is None else None if steps_only else False
    check("end", terminated, f"종료 시간 {seconds_text(setting['end_s']) if setting['end_s'] else end or '있음'}" + (f", 약 {time_step['cycles']:,.0f}단계" if time_step and time_step["cycles"] else ""),
          "종료 시간(*CONTROL_TERMINATION)이 없습니다" if end is None else f"종료 시간이 {end:.3g} 입니다", "explicit",
          f"종료 시간 칸의 글({garbled})을 수로 읽지 못했습니다. 칸의 자리와 너비를 확인하십시오" if garbled else f"종료 시간이 0 이고 종료 단계(ENDCYC)만 {steps_only:,.0f} 입니다. LS-DYNA 매뉴얼은 종료 시간을 꼭 적으라고 합니다" if steps_only and end == 0 else None)
    # 속도 카드가 있어도 값이 모두 0 이면 움직이지 않는다 — 값을 읽지 못한 칸(&변수)이 있거나 값을 재지 않은 옛 측정이면 카드로만 본다
    still = run is not None and not any(SPEED.match(str(u).split(" ")[0]) for u in setting["unread"])
    moving = True if speed or (run or {}).get("spin") or any(MOTION.match(k) and not (still and SPEED.match(k)) for k in cards) else False if whole else None
    modal = False if explicit else has("*CONTROL_IMPLICIT_EIGENVALUE")
    mixed = bool(speed) and setting["velocity"]["mixed"]      # 방향이 다른 속도가 함께 있다 — 가장 빠른 것 하나로 덱의 움직임을 말하지 않는다
    check("motion", True if modal else moving, (f"가장 빠른 속도가 {setting['velocity']['direction']} 방향 {ms:.3g} m/s 이고, 방향이 다른 속도도 있습니다" if ms and mixed and not setting["velocity"]["local"]
                                                else f"{setting['velocity']['direction']} 방향 {ms:.3g} m/s, {setting['velocity']['drop_height_m']:.3g} m 낙하에 해당합니다" if ms and not setting["velocity"]["local"]
                                                else "움직이게 하는 카드가 있습니다" if moving else "고유값 해석이라 하중이 없어도 됩니다"),
          "움직이게 하는 것(초기 속도, 하중, 강제 변위)이 없습니다" + (". 초기 속도 카드의 값은 모두 0 입니다" if any(k.startswith("*INITIAL_VELOCITY") for k in cards) else ""), "load")
    lone = len(parts) < 2
    check("contact", True if contacts or lone else None if contacts is None or missing or d.unread else False,
          f"접촉 {len(contacts or [])}개, 그중 묶는 접촉 {len(ties)}개" if contacts else "파트가 하나라 접촉이 필요 없습니다", "파트가 여럿인데 접촉이 없습니다", "contact",
          "접촉 표가 없는 옛 측정입니다. 덱을 다시 올리십시오" if contacts is None else None if missing else "따라가 읽지 않은 파일이 있어 알 수 없습니다")
    check("output", None if plot == 0 and not curve and not wanted else True if plot is not None or plotted is False else plotted,
          f"결과 그림(d3plot) 간격을 적지 않아 LS-DYNA 가 종료 시간의 {PLOTS}분의 1마다 씁니다" if plotted is False else f"결과 그림(d3plot) 간격을 곡선 {curve:.0f}번으로 줍니다" if curve
          else f"결과 그림(d3plot) {frames:,}장" if frames else "결과 그림(d3plot) 출력이 있습니다", "", None, "결과 그림(d3plot) 간격이 0 이라 몇 장이 나오는지 알 수 없습니다" if plot == 0 else None)
    check("files", not missing, "덱이 부르는 파일이 모두 있습니다" if (meta or {}).get("includes") else "부르는 파일이 없는 한 파일 덱입니다", f"부르는 파일 {len(missing or [])}개가 없습니다")

    # ── 덱이 깨진 표지
    if d.mesh_errors and not missing:
        top = "; ".join((d.meta.get("mesh_errors") or {}).get("top") or [])
        say("error", "mesh_invalid", f"없는 절점을 가리키는 요소가 {d.mesh_errors}개 있습니다", top)
    ref = d.meta.get("ref_dangling") or {}
    if ref.get("count") or ref.get("damaged"):
        sure = ref.get("grade") == "certain" and not missing
        top = "; ".join(f"{t.get('line')}행 {t.get('keyword')} {t.get('what')}" for t in (ref.get("top") or [])[:3])
        n = (ref.get("count") or 0) + (ref.get("damaged") or 0)
        say("error" if sure else "info", "ref_dangling", f"정의가 없는 것을 가리키는 카드가 {n}건 있습니다", top + (". LS-DYNA 가 그 자리에서 멈출 수 있습니다." if sure else ". 읽지 못한 파일 안에 있을 수 있습니다."))
    if n := mm.get("element_id_collisions"):
        say("error", "element_collision", f"같은 번호를 쓰는 요소가 {n:,}개 있습니다", "뒤의 정의가 앞의 것을 덮어 그 요소가 빠집니다. 번호를 옮기십시오.")
    if twice := [int(i) for i in mm.get("duplicate_parts") or [] if isinstance(i, int)]:
        say("error", "part_duplicate", f"같은 번호의 *PART 가 두 장 넘게 있습니다 — {_names(parts, twice)}", "두 부품이 한 파트로 섞입니다.", twice)
    if d.repeats:
        say("error", "include_repeated", f"같은 파일을 두 번 넘게 부릅니다 — {', '.join(d.repeats[:5])}", "그 안의 절점과 요소가 겹쳐 정의됩니다.")
    if d.unread:
        say("info", "include_not_read", f"따라가 읽지 않은 파일이 {len(d.unread)}개 있습니다 — {', '.join(n for _, n in d.unread[:4])}", "그 안의 파트와 접촉은 아래 값에 없습니다.")
    for (cid, side), pid in sorted(d.absent.items(), key=str)[:4]:
        say("warn", "contact_side_empty", f"접촉 {cid}번의 한쪽이 덱에 없는 파트 {pid}번을 가리킵니다", "그 접촉은 아무것도 잡지 않습니다.", op="contact")

    # ── 빠진 물성과 이어지지 않은 파트
    if lost := set(unknown) - set(steps["rigid"]):
        why = next((w for i in sorted(lost) if (w := parts[i]["mass_why"])), None)
        say("warn" if len(lost) < len(parts) else "info", "mass_unknown", f"질량을 세지 못한 파트가 {len(lost)}개 있습니다 — {_names(parts, lost)}", (why or "") + (". " if why else "") + "합계에는 들어 있지 않습니다.", lost)
    if d.recipe and contacts:
        shares = {int(p["pid"]): p.get("shares_nodes_with") for p in mm.get("parts") or [] if isinstance(p, dict) and "pid" in p}
        alone = {i for i in deformable if i not in d.joined and not shares.get(i)}
        told = all(shares.get(i) is not None for i in alone)          # 절점을 함께 쓰는지 재지 않은 옛 측정이면 단정하지 않는다
        if alone:
            say("warn" if told else "info", "part_alone", f"접촉에도 연결에도 들지 않은 파트가 {len(alone)}개 있습니다 — {_names(parts, alone)}",
                "이웃과 절점도 함께 쓰지 않습니다. 다른 파트를 뚫고 지나갑니다." if told else "이웃과 절점을 함께 쓰는 파트면 정상입니다. 덱을 다시 올리면 그것까지 가립니다.", alone, "contact")
    elastic = {i for i in deformable if ELASTIC.search(parts[i]["material"] or "") and not parts[i]["yield"]}
    if len(deformable) >= 3 and len(elastic) >= 0.8 * len(deformable) and (speed or terminated) and not modal:
        say("info", "all_elastic", f"변형하는 파트 {len(deformable)}개" + ("가 모두" if len(elastic) == len(deformable) else f" 가운데 {len(elastic)}개가") + " 탄성 재질입니다", "항복과 파손이 없어 응력이 실제보다 크게 나옵니다. 값의 크기보다 자리와 차례를 보십시오.", op="matdb")
    if facts["size_mm"] and not 0.5 <= max(facts["size_mm"]) <= 2e4:
        say("warn", "size_odd", f"모델의 가장 긴 변이 {max(facts['size_mm']):.3g} mm 입니다", f"밀도로 본 단위계는 {system} 입니다. 길이가 그 단위인지 확인하십시오.")
    if setting["frames"] and setting["frames"] < FEW_FRAMES and speed:
        say("warn", "few_frames", f"결과 그림이 {setting['frames']}장뿐입니다", "충격의 봉우리를 놓치기 쉽습니다. d3plot 간격을 줄이십시오.", op="database")
    elif setting["frames"] and setting["frames"] > MANY_FRAMES:
        say("info", "many_frames", f"결과 그림이 {setting['frames']:,}장입니다", "결과 파일이 매우 커집니다. d3plot 간격을 늘려도 되는지 보십시오.", op="database")
    if n := mm.get("orphan_nodes"):
        say("info", "orphan_nodes", f"요소가 쓰지 않는 절점이 {n:,}개 있습니다", "풀이에는 영향이 없습니다. 정리하면 덱이 가벼워집니다.", op="cleanup-nodes")
    if setting["unread"]:
        say("info", "run_unread", "해석 설정에 수로 읽지 못한 칸이 있습니다", " · ".join(setting["unread"][:3]))

    # ── 한 줄 요지
    apart = f"{_names(parts, bulk, 2)} {weigh(mass - core)} 빼고 " if bulk else ""
    what = [f"파트 {len(parts):,}개"] + ([apart + grams(facts["core_mass_g"])] if facts["mass_g"] else []) + (["×".join(f"{v:,.3g}" for v in facts["size_mm"]) + " mm"] if facts["size_mm"] else [])
    does = ""
    if ms and mixed:
        does = "서로 다른 방향의 초기 속도로 " + (f"{seconds_text(setting['end_s'])} 동안 푸는 덱입니다." if setting["end_s"] else "움직이는 덱입니다.")
    elif ms and not setting["velocity"]["local"]:
        does = f"{setting['velocity']['direction']} 방향 {ms:.3g} m/s({setting['velocity']['drop_height_m']:.2g} m 낙하)로 " + (f"{seconds_text(setting['end_s'])} 동안 푸는 덱입니다." if setting["end_s"] else "움직이는 덱입니다.")
    elif modal:
        does = "고유진동을 구하는 덱입니다."
    elif not terminated and terminated is not None and moving is False:
        does = "해석 설정이 없는 모델입니다."
    elif setting["end_s"]:
        does = f"{seconds_text(setting['end_s'])} 동안 {'암시 해석으로 ' if implicit else ''}푸는 덱입니다."
    return {"measured": True, "why": None, "purpose": does or None, "unit": {"density": unit, "system": system, "mixed": bool(odd)}, "facts": facts, "mass_parts": mass_parts, "materials": materials,
            "time_step": time_step, "run": setting, "ready": ready, "findings": _ranked(findings), "headline": " · ".join(what) + "." + (f" {does}" if does else "")}


def _ranked(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: LEVELS.index(r["level"]))


def brief(o: dict) -> dict:
    """목록 한 줄에 싣는 칸."""
    f, t = o["facts"] or {}, o["time_step"] or {}
    return {"parts": f.get("parts"), "mass_g": f.get("core_mass_g"), "bulk": len(f.get("bulk") or []), "size_mm": f.get("size_mm"), "dt_s": t.get("seconds"), "contacts": f.get("contacts"),
            "ready": sum(r["state"] == "ok" for r in o["ready"]), "ready_total": len(o["ready"]),
            "errors": sum(r["level"] == "error" for r in o["findings"]), "warnings": sum(r["level"] == "warn" for r in o["findings"]),
            "top": o["findings"][0]["title"] if o["findings"] and o["findings"][0]["level"] != "info" else None}


def deck_files(svc, files, f) -> list:
    """덱과 그 인클루드의 파일 — 덱이 먼저다. 바이너리가 못 찾은 이름은 이름이 같은 파일이 있어도 덱의 것이 아니다."""
    scope = svc.pulled_in(files, f.filename, skip=svc.unfound_includes(f.meta))
    return [f, *(x for x in files if x.id != f.id and x.filename in scope)]


def closure(svc, files, f) -> tuple[list[str], dict[str, int], bool]:
    """덱 f 와 그 인클루드가 부르는데 세션에 없는 파일, 거기 든 키워드의 수, 그 수가 다인가(끝까지 세지 않은 파일이 있으면 거짓)."""
    have, inside = {x.filename for x in files}, deck_files(svc, files, f)
    lost = list(dict.fromkeys(n for x in inside for n in svc.split_includes(x, have, unread=True, top=x.id == f.id)[0]))
    total: dict[str, int] = {}
    for x in inside:
        for k, n in ((x.meta or {}).get("keyword_counts") or {}).items():
            total[k] = total.get(k, 0) + n
    return lost, total, all(whole_counts(x.meta) is not None for x in inside)
