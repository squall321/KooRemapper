# 바이너리 소스의 D12 아는 키 표를 op 마다 읽어 내고 카탈로그 키 표 · 편집기 키 나무와 견주는 도우미(test_catalog_key_tables 가 쓴다)
"""바이너리의 아는 키 표(D12 · include/util/YamlUnknownKey.h 를 쓰는 표들)를 소스에서 정적으로 읽는다.

읽는 꼴(2026-12-04 판의 모든 표 — 꼴이 새로 생기면 여기에 더한다. 시험은 표가 0 개로 읽힌 op 을 빨갛게 본다).
  · YamlKeyGuard <var>("<op>", {"k", ...})       — 그 변수의 .add({...}) 도 같은 op
  · standaloneKeys("<op>", {...})                — 단독 op 열셋 · 공통 머리(standaloneKeys 정의의 g(tag, {...}))를 더한다
  · <var>.known.emplace_back(<TABLE>[i].name)    — database 의 ascii · binary 카드 이름(DB_ASCII · DB_BINARY 의 첫 칸)
  · 구역 표(std::map) — battery batteryKnownKeys · generate-var checkKeys(known · zone) · tetremesh secKeys
  · cnrb2spring CG_KEYS[]
이 표들은 들여쓰기 · 자리와 무관하게 키 글자를 견준다(단독 op 은 줄마다 키를 읽는다) — 그래서 대조는 잎 이름으로 한다
(카탈로그 경로의 마디 하나라도 그 이름이면 있다).
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(REPO, "src")
CATALOG = os.path.join(REPO, "platform", "core", "kooremapper_core", "catalog_data.json")

# D12 키 표가 없는 op — if-else 로 읽어 모르는 키를 「무시한다」 로 경고하거나 거절한다(키 표는 손으로 채운다 · 대조에서 뺀다)
NO_TABLE_OPS = ("linkage-fit", "foldsurface", "stackwrap", "applyfold", "refshell", "section", "surfview", "stackdiagram",
                "cleanup-nodes", "extract-parts", "id_floor", "rebind_entities_after_remesh", "cad_solid_merge_to_deck",
                "apply_carryover_plan", "deck_variants", "relaxbundle", "relaxjudge", "statetransfer")
# YAML 설정이 없는 op — 자리 인자 · 플래그로 부르거나(map …) 다른 클러스터에서 돈다(external)
NON_YAML_OPS = ("map", "shellmap", "unfold", "strain", "prestress", "info", "extract-surface", "neutralaxis", "postprocess",
                "stcx_fullangle_drop")

STR = re.compile(r'"((?:[^"\\]|\\.)*)"')


def _strip_comments(text):
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _brace_body(text, start):
    """text[start] == '{' — 짝 맞는 '}' 까지의 안쪽"""
    depth, i = 0, start
    while i < len(text):
        if text[i] == '"':
            j = i + 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
        i += 1
    raise ValueError("짝 없는 {")


def _strings(body):
    return [s for s in STR.findall(body)]


def binary_key_tables():
    """{op: set(키)} — 소스의 모든 D12 표"""
    tables = {}

    def add(op, keys):
        # 구역 표의 이름은 「materials.al_cc」 처럼 점으로 이은 자리다 — 마디마다 잎 이름이다
        tables.setdefault(op, set()).update(seg for k in keys for seg in k.split(".") if seg)

    files = []
    for dp, _, fs in os.walk(SRC):
        files += [os.path.join(dp, f) for f in fs if f.endswith(".cpp")]
    for path in sorted(files):
        raw = open(path, encoding="utf-8", errors="replace").read()
        if "YamlKeyGuard" not in raw and "yamlUnknownKeyMessage" not in raw and "CG_KEYS" not in raw:
            continue
        text = _strip_comments(raw)
        var_tag = {}
        # 단독 op 공통 머리
        base = []
        m = re.search(r"YamlKeyGuard\s+standaloneKeys\s*\([^)]*\)\s*\{\s*(?:KooRemapper::)?YamlKeyGuard\s+g\s*\(\s*tag\s*,\s*\{", text)
        if m:
            base = _strings(_brace_body(text, m.end() - 1))
        for m in re.finditer(r"YamlKeyGuard\s+(\w+)\s*\(\s*\"([\w-]+)\"\s*,\s*\{", text):
            var, tag = m.group(1), m.group(2)
            var_tag[var] = tag
            add(tag, _strings(_brace_body(text, m.end() - 1)))
        for m in re.finditer(r"(?:auto|KooRemapper::YamlKeyGuard|YamlKeyGuard)\s+(\w+)\s*=\s*standaloneKeys\s*\(\s*\"([\w-]+)\"\s*,\s*\{", text):
            var_tag[m.group(1)] = m.group(2)
            add(m.group(2), base + _strings(_brace_body(text, m.end() - 1)))
        for m in re.finditer(r"\b(\w+)\.add\s*\(\s*\{", text):
            if m.group(1) in var_tag:
                add(var_tag[m.group(1)], _strings(_brace_body(text, m.end() - 1)))
        for m in re.finditer(r"\b(\w+)\.known\.emplace_back\s*\(\s*(\w+)\[\w+\]\.name\s*\)", text):
            var, table = m.group(1), m.group(2)
            t = re.search(r"\b" + table + r"\s*\[\s*\]\s*=\s*\{", text)
            if var in var_tag and t:
                body = _brace_body(text, t.end() - 1)
                add(var_tag[var], [STR.findall(rec)[0] for rec in re.findall(r"\{([^{}]*)\}", body) if STR.findall(rec)])
        # 구역 표(std::map) — 이름이 정해진 셋
        if path.endswith(os.path.join("commands", "battery.cpp")):
            m = re.search(r"batteryKnownKeys\s*\(\)\s*\{[^{]*?std::map<[^>]*>>\s*k\s*=\s*\{", text)
            add("battery", _strings(_brace_body(text, m.end() - 1)))
        if path.endswith(os.path.join("generator", "YamlConfigReader.cpp")):
            for name in ("zone", "known"):
                m = re.search(r"\b" + name + r"\s*=\s*\{", text)
                add("generate-var", _strings(_brace_body(text, m.end() - 1)))
        if path.endswith(os.path.join("commands", "tetremesh.cpp")):
            m = re.search(r"\bsecKeys\s*=\s*\{", text)
            add("tetremesh", _strings(_brace_body(text, m.end() - 1)))
        if path.endswith(os.path.join("commands", "cnrb2spring.cpp")):
            m = re.search(r"CG_KEYS\s*\[\s*\]\s*=\s*\{", text)
            add("cnrb2spring", _strings(_brace_body(text, m.end() - 1)))
    return tables


def standalone_tables():
    """{op: set(키)} — standaloneKeys("<op>", {...}) 한 표(공통 머리 + op 키)만. 하위 구역 표(restack 층 · iga targets · warpage
    data_bbox)는 그 구역 아래에서만 받으므로 뺀다 — 맨 위에 늘어놓아 바이너리로 대조할 때 쓴다"""
    path = os.path.join(SRC, "commands", "standalone_ops.cpp")
    text = _strip_comments(open(path, encoding="utf-8", errors="replace").read())
    m = re.search(r"YamlKeyGuard\s+standaloneKeys\s*\([^)]*\)\s*\{\s*(?:KooRemapper::)?YamlKeyGuard\s+g\s*\(\s*tag\s*,\s*\{", text)
    base = _strings(_brace_body(text, m.end() - 1))
    out = {}
    for m in re.finditer(r"=\s*standaloneKeys\s*\(\s*\"([\w-]+)\"\s*,\s*\{", text):
        out[m.group(1)] = set(base + _strings(_brace_body(text, m.end() - 1)))
    return out


def load_catalog(path=CATALOG):
    return {o["name"]: o for o in json.load(open(path, encoding="utf-8"))["operations"]}


def catalog_paths(op):
    """카탈로그가 적은 YAML 자리 — 키 표(keys[].path)와 구조 설정 인자의 자리(params[].yaml_path · argbuild 가 그 자리에 쓴다)"""
    out = [k["path"] for k in op.get("keys") or []]
    out += [p["yaml_path"] for p in op.get("params") or [] if p.get("yaml_path")]
    return out


def catalog_leaves(op):
    """카탈로그 op 의 키 경로 마디 이름 전부('contacts[].slave.pid' → contacts · slave · pid)"""
    out = set()
    for path in catalog_paths(op):
        for seg in path.replace("[]", "").split("."):
            if seg:
                out.add(seg)
    return out


# ── 편집기(콘솔 opeditor schema.ts · yamlLint.ts)의 키 나무와 모르는 키 셈 — 예제 관문에 쓴다 ────────────────────────
def split_path(path):
    out = []
    for s in path.split("."):
        m = re.match(r"^(.*?)((?:\[\])*)$", s)
        if m.group(1):
            out.append(m.group(1))
        out += ["[]"] * (len(m.group(2)) // 2)
    return out


def new_node():
    return {"def": None, "children": {}, "item": None}


def build_key_tree(keys):
    """schema.ts buildKeyTree 그대로 — 'X[]' 의 정의는 X 에 따로 정의가 없으면 목록 자체, 있으면 항목"""
    root = new_node()
    root["def"] = {"path": ""}
    allp = {k["path"] for k in keys or []}
    for k in keys or []:
        segs = split_path(k["path"])
        cur, parent = root, None
        for s in segs:
            parent = cur
            if s == "[]":
                if cur["item"] is None:
                    cur["item"] = new_node()
                cur = cur["item"]
            else:
                cur = cur["children"].setdefault(s, new_node())
        target = cur
        if segs and segs[-1] == "[]" and parent is not None and k["path"][:-2] not in allp:
            target = parent
        if target["def"] is None:
            target["def"] = k
    return root


def resolve(root, segs):
    cur = root
    for s in segs:
        if cur is None:
            return None
        cur = cur["item"] if s == "[]" else cur["children"].get(s)
    return cur


def doc_roots(op):
    """opModel 그대로 — config 꼴 인자는 키 표 전체, 목록 · 묶음 인자는 그 yaml_path 자리. {인자 이름: 뿌리}"""
    root = build_key_tree(op.get("keys"))
    out = {}
    for p in op.get("params") or []:
        if p.get("type") == "config" or p.get("role") == "config":
            out[p["name"]] = root if root["children"] else None
        elif p.get("type") in ("array", "object"):
            at = resolve(root, split_path(p.get("yaml_path") or p["name"]))
            out[p["name"]] = at
    return out


def unknown_keys(value, node, where=""):
    """yamlLint.ts walk 그대로 — 정한 자식이 있는 묶음(닫힌 자리)에서만 모르는 키를 센다. [(자리, 키)]"""
    out = []
    if node is None:
        return out
    if isinstance(value, dict):
        closed = bool(node["children"])
        for k, v in value.items():
            child = node["children"].get(k)
            if child is None:
                if closed:
                    out.append((where, k))
                continue
            out += unknown_keys(v, child, (where + "." if where else "") + k)
    elif isinstance(value, list) and node["item"] is not None:
        for v in value:
            out += unknown_keys(v, node["item"], where + "[]")
    return out


def example_unknown_keys(op):
    """op 예제의 인자를 편집기처럼 견준다 → [(인자, 자리, 키)]"""
    args = (op.get("example") or {}).get("args") or {}
    roots = doc_roots(op)
    out = []
    for name, root in roots.items():
        if name in args and root is not None:
            out += [(name, w, k) for w, k in unknown_keys(args[name], root)]
    return out
