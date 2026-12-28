# 덱 표(OData)의 정본 — 표마다 열쇠 · 칸 · 꼴 · 설명, 그리고 그것으로 짓는 $metadata(CSDL XML)
"""설계 docs/02-design/features/deck-odata-1222.design.md §2. 파일의 갈래마다 표 묶음(Feed)이 하나다 — 덱(파트 · 재질 · 섹션 · 접촉 · 세트 · 절점 · 요소)과 솔버 내보내기
보고(키워드 · 카드).

칸 하나를 더하려면 여기 한 줄이다 — SQLite 표(store.py) · $metadata · 질의가 받는 칸 이름(query.py)이 모두 이것을 읽는다. 칸 이름은 매뉴얼 카드 칸
이름의 소문자이고, 덱에 그 칸이 비었거나 읽지 못했으면 null 이다. 단위는 덱이 말하지 않으므로 우리도 말하지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from xml.sax.saxutils import quoteattr

INT, NUM, STR, BOOL = "Edm.Int64", "Edm.Double", "Edm.String", "Edm.Boolean"
SQL_TYPE = {INT: "INTEGER", NUM: "REAL", STR: "TEXT", BOOL: "INTEGER"}


@dataclass(frozen=True)
class Col:
    name: str
    type: str
    desc: str


@dataclass(frozen=True)
class EntitySet:
    name: str
    entity: str
    source: str            # 바이너리가 쓴 JSON 의 목록 이름
    key: str               # 한 칸짜리 정수 열쇠 — SQLite 의 rowid 이기도 하다(쪽 이어가기가 이것으로 걷는다)
    desc: str
    cols: tuple[Col, ...]
    big: bool = False      # 덱만큼 큰 표 — 처음 청할 때 따로 짓고(store.py), 차례는 열쇠 칸만 받는다(query.py)

    @cached_property
    def by_name(self) -> dict[str, Col]:
        return {c.name: c for c in self.cols}


_ROW = Col("row", INT, "덱 차례(1부터) — 같은 번호를 두 번 정의한 덱도 줄마다 가릅니다")

PARTS = EntitySet("Parts", "Part", "parts", "pid", "파트 — *PART 카드와 요소가 쓰는 PID 전부. 기하 · 질량은 업로드 때 잰 값입니다", (
    Col("pid", INT, "파트 번호"),
    Col("title", STR, "파트 제목"),
    Col("secid", INT, "섹션 번호"),
    Col("section", STR, "섹션 족 — shell · solid · tshell · beam · discrete · seatbelt · sph · other"),
    Col("t", NUM, "셸 섹션 두께 — 하나로 정할 수 없으면 null(null_why)"),
    Col("mid", INT, "재질 번호"),
    Col("material", STR, "재질 키워드(별표 없이)"),
    Col("n_contacts", INT, "이 파트가 드는 접촉 면의 수"),
    Col("null_why", STR, "섹션 · 두께 · 재질 칸이 null 인 까닭"),
    Col("elem_class", STR, "요소 갈래 — solid · shell · mixed"),
    Col("second_order", BOOL, "2차 솔리드 파트인가"),
    Col("n_elems", INT, "요소 수(솔리드 · 셸 · 두께 셸)"),
    Col("n_nodes", INT, "이 파트의 요소가 쓰는 절점 수"),
    Col("volume", NUM, "부피 — 셸은 0"),
    Col("area_ext", NUM, "겉넓이 — 셸은 한쪽 면"),
    Col("mass", NUM, "질량(부피 × 밀도 · 넓이 × 두께 × 밀도) — 못 구하면 null"),
    Col("mass_reason", STR, "질량이 null 인 까닭"),
    Col("geometry_reason", STR, "기하 값이 null 인 까닭"),
    *(Col(f"bbox_{m}_{a}", NUM, f"요소가 쓰는 절점의 {a} {'최솟값' if m == 'min' else '최댓값'}") for m in ("min", "max") for a in "xyz"),
    *(Col(f"proj_{a}", NUM, f"{a} 방향 정사영 넓이") for a in "xyz"),
    Col("edge_min", NUM, "가장 짧은 모서리"),
    Col("edge_p50", NUM, "모서리 길이 가운데값(어림)"),
    Col("edge_max", NUM, "가장 긴 모서리"),
))

MATERIALS = EntitySet("Materials", "Material", "materials", "row", "재질 카드 — 구조 재질 · 열 재질 · 덧붙임(*MAT_ADD_*). 한 키워드 아래 쌓은 재질은 묶음 길이를 "
                      "아는 꼴만 모두 가릅니다", (
    _ROW,
    Col("kind", STR, "structural 구조 재질 · thermal 열 재질 · add_on 덧붙임"),
    Col("mid", INT, "재질 번호(MID) — 열 재질이면 null"),
    Col("tmid", INT, "열 재질 번호(TMID)"),
    Col("pid", INT, "파트에 덧붙이는 카드의 파트 번호"),
    Col("keyword", STR, "키워드"),
    Col("title", STR, "_TITLE 제목"),
    Col("ro", NUM, "밀도"),
    Col("e", NUM, "영률"),
    Col("pr", NUM, "푸아송비"),
    Col("sigy", NUM, "항복 응력"),
    Col("values_reason", STR, "값 칸이 null 인 까닭 — keyword_not_read 칸 자리를 읽지 않는 재질 꼴 · duplicate_material 두 번 정의 · id_not_read 번호 칸을 정수로 읽지 못함 · value_not_read RO · E · PR 칸을 수로 읽지 못함(풀지 못한 변수) · e_not_known E 를 모름(곡선으로 준 *MAT_027 · GI 가 0 이거나 빈 *MAT_006 · E 가 0 이거나 빈 카드)"),
    Col("n_defs", INT, "덱이 이 번호를 정의한 횟수(구조 재질)"),
    Col("n_parts", INT, "이 재질을 쓰는 파트 수(구조 재질)"),
))

SECTIONS = EntitySet("Sections", "Section", "sections", "row", "섹션 카드", (
    _ROW,
    Col("secid", INT, "섹션 번호"),
    Col("keyword", STR, "키워드"),
    Col("title", STR, "_TITLE 제목"),
    Col("elform", INT, "요소 정식 — SHELL · TSHELL · SOLID · BEAM 만(0 · null 은 LS-DYNA 기본값)"),
    Col("shrf", NUM, "전단 보정 계수(SHELL · TSHELL · BEAM)"),
    Col("nip", INT, "두께 방향 적분점 수(SHELL · TSHELL)"),
    *(Col(f"t{i}", NUM, f"셸 절점 {i} 의 두께(0 · null 은 T1)" if i > 1 else "셸 두께 T1") for i in (1, 2, 3, 4)),
    Col("values_reason", STR, "번호와 칸이 null 인 까닭 — id_not_read 번호 칸을 정수로 읽지 못함"),
    Col("n_defs", INT, "덱이 이 번호를 정의한 횟수"),
    Col("n_parts", INT, "이 섹션을 쓰는 파트 수"),
))

CONTACTS = EntitySet("Contacts", "Contact", "contacts", "row", "접촉 카드 — Card 1 ~ 3 과 SOFT. 있는 카드의 빈 칸은 LS-DYNA 기본값으로 채워 읽습니다", (
    _ROW,
    Col("cid", INT, "접촉 번호(_ID) — 적지 않았으면 null"),
    Col("type", STR, "*CONTACT_ 뒤 형 이름"),
    Col("title", STR, "제목"),
    Col("ssid", INT, "슬레이브(SURFA) 번호"),
    Col("sstyp", INT, "슬레이브 번호의 꼴"),
    Col("ss_kind", STR, "sstyp 의 뜻 — segment_set · shell_set · part_set · part · node_set · all · part_set_exempt · branch"),
    Col("msid", INT, "마스터(SURFB) 번호"),
    Col("mstyp", INT, "마스터 번호의 꼴"),
    Col("ms_kind", STR, "mstyp 의 뜻"),
    Col("fs", NUM, "정지 마찰"), Col("fd", NUM, "운동 마찰"), Col("dc", NUM, "감쇠 계수"), Col("vc", NUM, "점성 마찰"),
    Col("vdc", NUM, "점성 감쇠(%)"), Col("penchk", INT, "작은 침투 검사"), Col("bt", NUM, "시작 시각"), Col("dt", NUM, "끝 시각"),
    Col("sfsa", NUM, "슬레이브 벌칙 배율"), Col("sfsb", NUM, "마스터 벌칙 배율"), Col("sast", NUM, "슬레이브 접촉 두께"),
    Col("sbst", NUM, "마스터 접촉 두께"), Col("sfsat", NUM, "슬레이브 두께 배율"), Col("sfsbt", NUM, "마스터 두께 배율"),
    Col("fsf", NUM, "쿨롱 마찰 배율"), Col("vsf", NUM, "점성 마찰 배율"), Col("soft", INT, "벌칙 강성 꼴 — 선택 카드 A 가 없으면 null"),
    Col("values_reason", STR, "카드 칸이 null 인 까닭 — keyword_not_read 카드 자리가 다른 형(*CONTACT_2D_ · _ENTITY …)"),
))

SETS = EntitySet("Sets", "Set", "sets", "row", "세트 카드 — 멤버는 SetMembers 에 있습니다", (
    _ROW,
    Col("sid", INT, "세트 번호 — 종류마다 따로 셉니다"),
    Col("type", STR, "종류 — PART · NODE · SEGMENT · SHELL · SOLID …"),
    Col("option", STR, "GENERATE · ADD · INTERSECT · COLLECT 같은 옵션"),
    Col("title", STR, "제목"),
    Col("n_members", INT, "푼 멤버 수(ADD · GENERATE 도 푼 뒤) — 못 풀면 null"),
    Col("members_reason", STR, "못 푼 까닭 · 풀면서 뺀 것"),
    Col("n_defs", INT, "같은 종류 · 같은 번호를 정의한 횟수"),
))

NOTES = EntitySet("Notes", "Note", "notes", "row", "이 표들이 덱을 다 담지 못한 까닭 — 비어 있으면 알아챈 것이 없습니다", (
    _ROW, Col("kind", STR, "include 못 본 인클루드 · part 번호를 못 읽은 파트 · material · section 파트가 쓰는데 정의를 못 찾은 것"), Col("text", STR, "까닭"),
))

CONTACT_PAIRS = EntitySet("ContactPairs", "ContactPair", "contact_pairs", "row", "접촉이 잇는 파트 쌍(업로드 때 푼 것) — 접촉 하나가 여러 줄일 수 있고, 덱의 "
                          "접촉마다 적어도 한 줄이 있습니다", (
    _ROW,
    Col("contact", INT, "Contacts 의 row"),
    Col("cid", INT, "접촉 번호(_ID) — 적지 않았으면 null"),
    Col("type", STR, "*CONTACT_ 뒤 형 이름"),
    Col("title", STR, "접촉 제목"),
    Col("kind", STR, "pair 두 파트의 쌍 · single 한 면 접촉에 드는 파트(a 만) · all 모든 파트의 한 면 접촉 · unresolved 파트로 풀지 못한 면 · none 쌍이 없음"),
    Col("a", INT, "파트 번호 — 쌍은 작은 번호가 a 입니다(어느 쪽이 슬레이브인지는 Contacts 를 보십시오)"),
    Col("a_title", STR, "a 의 제목"),
    Col("b", INT, "파트 번호"),
    Col("b_title", STR, "b 의 제목"),
    Col("fs", NUM, "정지 마찰(pair)"),
    Col("side", STR, "풀지 못한 면 — slave · master"),
    Col("sid", INT, "그 면의 번호"),
    Col("styp", INT, "그 번호의 꼴"),
    Col("why", STR, "풀지 못한 까닭 · 쌍이 없는 까닭"),
))

_TYPE = "종류 — SOLID · TSHELL · SHELL · BEAM · DISCRETE"
NODES = EntitySet("Nodes", "Node", "nodes", "nid", "절점 — 큰 표라 처음 청할 때 짓습니다(담지 못한 것은 MeshNotes)", (
    Col("nid", INT, "절점 번호"),
    Col("x", NUM, "x"), Col("y", NUM, "y"), Col("z", NUM, "z"),
    Col("tc", INT, "이동 구속 — 0 이거나 비었으면 null"), Col("rc", INT, "회전 구속 — 0 이거나 비었으면 null"),
), big=True)
ELEMENTS = EntitySet("Elements", "Element", "elements", "row", "요소 — 카드의 칸 그대로입니다. 큰 표라 처음 청할 때 짓습니다(담지 못한 것은 MeshNotes)", (
    Col("row", INT, "덱 차례(1부터) — 솔리드 · 두께 셸 · 셸 뒤에 보 · 이산 · 질량"),
    Col("type", STR, _TYPE + " · MASS · SEATBELT · PLOTEL"),
    Col("eid", INT, "요소 번호 — 종류가 다르면 같은 번호가 있을 수 있습니다"),
    Col("pid", INT, "파트 번호"),
    Col("shape", STR, "겹친 절점을 접은 꼴 — hex8 · wedge6 · pyramid5 · tet4 · tet10 · hex20 · quad4 · quad8 · tri3 · tri6 · line2 · point1 · other"),
    *(Col(f"n{i}", INT, f"절점 {i}" + (" — 보는 방향 절점" if i == 3 else "")) for i in range(1, 21)),
    *(Col(f"thic{i}", NUM, f"요소 카드의 절점 {i} 두께 — 적은 요소만") for i in (1, 2, 3, 4)),
    Col("mass", NUM, "질량 요소의 질량"),
), big=True)
SET_MEMBERS = EntitySet("SetMembers", "SetMember", "set_members", "row", "세트의 멤버(ADD · GENERATE 를 푼 뒤) — 풀지 못한 세트는 Sets 의 members_reason 을 "
                        "보십시오. 큰 표라 처음 청할 때 짓습니다", (
    Col("row", INT, "덱의 세트 차례 · 멤버 번호 차례(1부터)"),
    Col("type", STR, "세트의 종류 — Sets 의 type"),
    Col("sid", INT, "세트 번호 — Sets 의 sid"),
    Col("member", INT, "절점 · 파트 · 요소 번호 — 세그먼트면 null"),
    *(Col(f"n{i}", INT, f"세그먼트의 절점 {i}" + (" — 삼각이면 n3 과 같습니다" if i == 4 else "")) for i in (1, 2, 3, 4)),
), big=True)
MESH_NOTES = EntitySet("MeshNotes", "MeshNote", "notes", "row", "Nodes · Elements · SetMembers 가 덱을 다 담지 못한 까닭 — 비어 있으면 알아챈 것이 없습니다", (
    Col("row", INT, "차례(1부터)"), Col("kind", STR, "node · element · set"), Col("text", STR, "까닭"),
), big=True)

_COUNTS = (Col("exact", INT, "그대로 옮긴 블록 수"), Col("approx", INT, "근사로 옮긴 블록 수"), Col("dropped", INT, "못 옮긴 블록 수"),
           Col("ignored", INT, "대상에 뜻이 없는 블록 수"))
_TARGET = Col("target", STR, "대상 솔버 — abaqus · ansys · gmsh · openradioss")

EXPORT_KEYWORDS = EntitySet("ExportKeywords", "ExportKeyword", "keywords", "row", "솔버 내보내기 — 키워드마다 옮긴 것과 못 옮긴 것", (
    _ROW, _TARGET, Col("keyword", STR, "키워드"), Col("blocks", INT, "덱의 블록 수"), *_COUNTS,
    Col("items", INT, "카드 수"), Col("written", INT, "쓴 수"), Col("in_table", BOOL, "규칙표에 있는 키워드인가"),
    Col("why", STR, "까닭"), Col("source", STR, "대응의 출처"),
))
EXPORT_CARDS = EntitySet("ExportCards", "ExportCard", "cards", "row", "솔버 내보내기 — 덱의 키워드 블록마다 한 줄", (
    _ROW, _TARGET, Col("keyword", STR, "키워드"), Col("file", STR, "적힌 파일"), Col("line", INT, "그 파일의 줄"),
    Col("class", STR, "exact 그대로 · approx 근사 · dropped 못 옮김 · ignored 뜻 없음"),
    Col("items", INT, "카드 수"), Col("written", INT, "쓴 수"), Col("why", STR, "까닭"),
))


@dataclass(frozen=True)
class Feed:
    name: str                       # 이름 공간의 끝 · 컨테이너 이름
    sets: tuple[EntitySet, ...]

    @property
    def by_name(self) -> dict[str, EntitySet]:
        return {s.name: s for s in self.sets}

    def big(self, big: bool) -> tuple[EntitySet, ...]:
        """큰 표이거나(처음 청할 때 짓는다) 나머지 — SQLite 파일이 둘로 갈린다."""
        return tuple(s for s in self.sets if s.big == big)


DECK = Feed("Deck", (PARTS, MATERIALS, SECTIONS, CONTACTS, CONTACT_PAIRS, SETS, NOTES, NODES, ELEMENTS, SET_MEMBERS, MESH_NOTES))
EXPORT = Feed("Export", (EXPORT_KEYWORDS, EXPORT_CARDS))
DECK_SUFFIXES = (".k", ".key", ".dyn", ".dynain", ".inc")


def feed_of(filename: str) -> Feed | None:
    """파일 이름의 끝으로 정한다 — 덱이면 덱 표, .json 이면 솔버 내보내기 보고(내용의 꼴은 지을 때 본다), 그 밖은 표가 없다."""
    low = filename.lower()
    return DECK if low.endswith(DECK_SUFFIXES) else EXPORT if low.endswith(".json") else None


FILTER_FUNCTIONS = ("contains", "startswith", "endswith", "tolower", "toupper", "trim", "length")

_CAP = "Org.OData.Capabilities.V1"
_CORE = "Org.OData.Core.V1.Description"


def _note(text: str) -> str:
    return f'<Annotation Term="{_CORE}" String={quoteattr(text)}/>'


def metadata_xml(feed: Feed) -> str:
    """CSDL XML 4.0. 못 하는 것(펼치기 · 찾기 · 쓰기 · 묶음 요청 · 큰 표의 차례)을 Capabilities 로 적는다 — 받는 쪽이 질의를 거기에 맞춘다. 바깥 어휘 문서의
    주소(edmx:Reference)는 싣지 않는다 — 사내망에서 받는 쪽이 그 주소를 열려다 멈추지 않게."""
    ns = f"DynaForge.{feed.name}"
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<edmx:Edmx Version="4.0" xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx">', "<edmx:DataServices>",
           f'<Schema Namespace="{ns}" xmlns="http://docs.oasis-open.org/odata/ns/edm">']
    for s in feed.sets:
        out.append(f'<EntityType Name="{s.entity}"><Key><PropertyRef Name="{s.key}"/></Key>')
        for c in s.cols:
            nullable = ' Nullable="false"' if c.name == s.key else ""
            out.append(f'<Property Name="{c.name}" Type="{c.type}"{nullable}>{_note(c.desc)}</Property>')
        out.append("</EntityType>")
    out.append(f'<EntityContainer Name="{feed.name}">')
    for s in feed.sets:
        out.append(f'<EntitySet Name="{s.name}" EntityType="{ns}.{s.entity}">{_note(s.desc)}')
        for term, prop in (("ExpandRestrictions", "Expandable"), ("SearchRestrictions", "Searchable"), ("InsertRestrictions", "Insertable"),
                           ("UpdateRestrictions", "Updatable"), ("DeleteRestrictions", "Deletable")):
            out.append(f'<Annotation Term="{_CAP}.{term}"><Record><PropertyValue Property="{prop}" Bool="false"/></Record></Annotation>')
        if s.big:
            out.append(f'<Annotation Term="{_CAP}.SortRestrictions"><Record><PropertyValue Property="NonSortableProperties"><Collection>'
                       + "".join(f"<PropertyPath>{c.name}</PropertyPath>" for c in s.cols if c.name != s.key) + "</Collection></PropertyValue></Record></Annotation>")
        out.append("</EntitySet>")
    out.append(f'<Annotation Term="{_CAP}.ConformanceLevel" EnumMember="{_CAP}.ConformanceLevelType/Minimal"/>')
    out.append(f'<Annotation Term="{_CAP}.BatchSupported" Bool="false"/>')
    out.append(f'<Annotation Term="{_CAP}.FilterFunctions"><Collection>'
               + "".join(f"<String>{f}</String>" for f in FILTER_FUNCTIONS) + "</Collection></Annotation>")
    out += ["</EntityContainer>", "</Schema>", "</edmx:DataServices>", "</edmx:Edmx>"]
    return "\n".join(out) + "\n"
