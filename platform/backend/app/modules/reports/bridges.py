# 해석 객체(cae_*) → 코어 온톨로지 다리(core-link SRC-08) — 정확 일치만 규칙 선, 나머지는 후보, 사람 선은 다시 붙여도 남는다
"""사용자 결정 — 포털 결정 기록 CK-2 · Q-5(11-09, 다리 셋 다 · 정확 일치만) · 이름 · 권한(11-10). 계획
`docs/01-plan/features/corelink-src08-11.plan.md`, 계약 HWAXPortal `docs/core-link/design.md` §8.

다리 셋은 자체 정의(`platform/core/ontology/dynaforge-core.json`)의 관계다 — 끝 타입 · 카디널리티는 그 파일에서 읽는다(코드에
두 벌을 두지 않는다). 코드가 정하는 것은 **해석 객체를 부르는 칸**(`NAME_PROP`) 하나다(소견은 칸 둘의 차례 — 아래).
  ★`maps_to` 는 StepForge 와 **같은 정의**다(사용자 결정 11-11) — 두 앱이 같은 블록을 바이트 그대로 싣는다(출발 `part_role` · `cae_part` ·
  `cad_part` — ST-25 11-26, 근거 층 human · other · rule — other 는 StepForge 의 값이라 우리는 쓰지 않는다 · 맞은 칸 label_en 은 그쪽 규칙 선의 값). 그 설명은 앱 중립이라 **우리 쪽 규칙은 여기(아래)와
  MCP `report_cae` 설명에 둔다** — 정확 일치만 규칙 선 · 후보 · 사람 선은 다시 붙여도 남는다 · 끊긴 사람 선 · 이름 바뀐 사람 선.
  - 파트(cae_part)는 이름(`name` — 덱 *PART 제목).
  - 소견(cae_finding)은 고장 종류(`failure_mode` — 해석 어휘 0.6 부터 선택 칸, 코어 고장모드의 이름이나 별칭)가 있으면 그것, 없으면
    제목(`title` — 판정 문장이라 대개 파트 이름 · 수치를 품어 규칙 선이 드물다). 고장 종류가 있는데 안 맞으면 제목으로 다시 견주지
    않는다(그 글로 후보 · 못 붙임이다 — 사용자 결정 「고장 종류 칸까지 넣어 0.6」 · 코어 다리 규칙 선도 이 칸을 읽는다).
  - 캠페인(cae_campaign)은 해석 종류(`scenario_kind` — drop_all_angle · impact_all_position · single_run).

**정확**은 앞뒤 공백만 걷고 글자 그대로 견주는 것이다(대소문자 · 구분기호 그대로 — 과제 잇기 `ontology.services.resolve_task` 와
같은 견줌). 견주는 **칸은 과제 잇기와 다르다**(예전 머리말은 「같은 규칙 — 앱 안에 정확이 하나」 라 했다, SRC-09 다시 검토 11-12).
  - 코어 다리 — 거울 행(허브가 준 것 · 사라지지 않은 것)의 key · 이름(label) · 허브 별칭(`properties.aliases`) · 허브가 바꾼 옛 key
    (`onto_previous_keys`)와 우리 별칭 표(`onto_aliases`, 그 코어 타입). **이름도 온전한 칸이다** — 이름 하나만 맞아도 선이 된다.
  - 과제 잇기 — 과제명(key) · 과제코드 · 허브 별칭 · 옛 과제명 · 우리 별칭. 이름(label)은 엇갈림을 알리는 데만 쓰고 이름만으로는 잇지
    않는다.
  - 둘 다 — 맞은 칸이 모두 객체 하나를 가리켜야 하고(아니면 후보) 살아 있는 객체가 먼저다(사용자 결정 11-12).
    다만 판정까지 같지는 않다(검토 3차 11-14 결함 5 · F-04 · F-05). 우리 별칭이 그만 쓴 객체를 가리키는데 살아 있는 객체가 글자로
    맞으면 다리는 긋지 않고 후보로 내고(아래 ★) 과제 잇기는 살아 있는 과제로 잇는다. 어느 쪽으로 맞출지는 정하지 않았다. 우리 별칭의
    끝은 둘이 같다(사용자 결정 D10 ① — 아래 ★).
  ★이 칸들이 모두 **코어 객체 하나**로 모일 때만 규칙 선이다. 칸끼리 엇갈리면(우리 별칭은 X 인데 다른 객체 Y 의 key · 이름 ·
  허브 별칭이 같은 글) 어느 쪽도 정하지 않고 둘 다 후보로 낸다 — 예전에는 우리 별칭이 먼저라 X 로 그었다(검토 11-11 — 과제 잇기도
  같은 규칙으로 바뀐다). 여러 칸이 같은 객체를 가리키면 맞은 칸(`matched_by`)은 우리 별칭 > key > 이름 > 허브 별칭 > 옛 key 차례로
  하나를 적는다.
  ★우리 별칭의 끝은 따라간다(사용자 결정 D10 ① — 과제 잇기의 별칭과 같다) — 허브가 key 를 바꿨으면 지금 key, 합쳤으면 합친 곳(끝까지).
  따라갈 곳이 없으면(허브에서 지워짐 · 받은 적 없음 · 다른 타입으로 옮김 · 합친 곳도 살아 있지 않음) 엇갈림이다 — 사람이 그 글을 그 객체로
  정했다는 기록이라, 다른 칸이 한 객체로 맞아도 규칙 선을 긋지 않는다(예전에는 그런 별칭을 조용히 건너뛰어 다른 객체로 그었다 — 검토 2차
  11-11 항목 9). 그 끝은 **까닭 · 처지(`dst_state` — 과제 `task_state` 와 같은 낱말로 그 끝의 처지다. 합쳐졌으면 merged 이고 까닭이 합친
  곳과 그 처지를 댄다)와 함께 후보 맨 앞**에 나온다 — 확정은 거울에 살아 있는 것에만 되므로(422) 사람은 별칭을 고치거나 살아 있는 객체로
  확정한다. 예전에는 그 끝을 후보로 내지 않아, 그 별칭 혼자 맞거나 그만 쓴 객체만 맞으면 까닭 없이 못 붙임이었다(검토 3차 11-14 결함
  13a · 13b).
  ★**살아 있는 객체가 정한다**(사용자 결정 11-12). 견주기는 살아 있는 객체(그만 씀 deprecated 가 아닌 것)로 한다 — 그만 쓴 객체는
  살아 있는 맞음을 막지 못하고(같은 이름의 그만 쓴 객체가 있어도 살아 있는 하나로 긋는다) 후보로도 나오지 않는다(10-30 결정).
  살아 있는 객체가 하나도 안 맞을 때만(글자 그대로도 후보로도) 그만 쓴 객체가 센다 — 글자 그대로 하나면 규칙 선을 긋고 보기에서 그
  끝을 그만 씀으로 표시한다(선의 `dst_deprecated`), 여럿이면 못 붙임. 우리 별칭이 그만 쓴 객체를 가리키는데 살아 있는 객체가 글자로
  맞으면 엇갈림이다 — 살아 있는 객체를 후보로 내고 까닭에 별칭의 끝이 그만 썼다고 적는다. 예전에는 그만 쓴 객체도 한 표라 살아 있는
  객체와 이름이 같으면 「여럿이 맞음」 으로 선이 막히고 살아 있는 것만 후보로 남았다(검토 2차 11-11).

**후보**(짐작 — 선이 아니다)는 과제 후보(`task_candidates`)와 같은 정규화(`normalize` — 대소문자 · 공백 · 구분기호를 지운다)로 본다.
  ① 글자 그대로 맞는 코어 객체가 여럿 ② 정규화하면 같다 ③ 정규화한 한쪽이 다른 쪽을 품는다(짧은 쪽이 두 글자 이상).
  객체마다 가까운 것부터 다섯까지 낸다. 그만 씀(deprecated)인 코어 객체는 후보에 넣지 않는다(새로 고르는 목록 — 10-30 결정 · 위의
  「살아 있는 객체가 정한다」).

**선은 리포트에 묶인다**(`report_id`) — 리포트를 지우면 함께 사라지고 읽기는 리포트 가시성을 따른다(10-31 결정 — 리포트 행은
전사 보기에 내지 않는다). 규칙 선(`basis: rule`)은 다시 지을 때마다 걷고 다시 긋는다. 사람 선(`basis: human`)은 다시 붙여도
지우지 않는다(`attach_ontology` 가 사람 선만 남기고 리포트의 선을 걷는다). 가리키던 해석 객체가 다시 반입에서 사라지면 지우지 않고
「끊긴 사람 선」(stale)으로 보인다. 같은 key 인데 **부르는 이름**(위의 칸 — 파트 name · 소견 failure_mode(없으면 title) · 캠페인
scenario_kind. 객체 이름 label 이 아니다 — 캠페인 이름만 바뀌고 종류가 그대로면 같은 다리다)이 바뀌어 다시 반입되면(확정 때 남긴
`src_label` 과 다르면 — 제목으로 확정한 소견에 고장 종류가 새로 실려도 그렇다)
사람 선은 그대로 남고 이기지만 조용히 따라가지 않는다 — 셈 `renamed` · 보기 `drift.renamed` 로 보인다(검토 11-11 P7 · 2차 항목 8).
같은 짝을 다시 확정하면 남긴 이름을 지금 것으로 맞춰 그 표시가 풀린다. 다대일 다리(파트 · 캠페인)는 사람 선이
있으면 규칙이 그 객체를 건너뛴다(사람이 이긴다).
다대다 다리(소견)는 사람 선과 규칙 선이 함께 선다 — 다만 여럿이 맞아 갈리지 않은 것은 사람이 하나를 골랐어도 규칙이 나머지를 긋지 않는다.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.orm.attributes import set_committed_value

from app.models import SOURCE_HUB, SOURCE_SELF, ImpactReport, OntoAlias, OntoObject, OntoRelation
from app.modules.ontology.services import (STATE_SAID, dead_end_said, hub_aliases, hub_state, keyed_now, normalize, renamed_keys,
                                           renames)
from app.reports.onto_package import VOCAB_DIR
from app.shared.errors import short_error  # noqa: F401 — 재수출(app/shared/errors.py 로 옮겼다 — 부르는 쪽은 bridges.short_error 그대로)

logger = logging.getLogger("koorm.reports")

CORE_DEFS = "dynaforge-core.json"
# 해석 객체를 부르는 칸 — 정의 파일에는 없는, 코드가 정하는 단 하나(위 머리말). 차례대로 보아 처음으로 빈 글이 아닌 칸이 부르는 글이다
# (소견 — 고장 종류가 있으면 그것, 없으면 제목). 마지막 칸은 모든 받아들인 어휘 판에 있다(시험이 본다)
NAME_PROP = {"cae_campaign": ("scenario_kind",), "cae_part": ("name",), "cae_finding": ("failure_mode", "title")}
RULE, HUMAN = "rule", "human"
# 규칙 선의 부른 칸(`matched_from` — 부르는 글을 해석 객체의 어느 칸에서 가져왔나)은 부르는 칸이 여럿인 다리에만 적는다 — 지금은 소견
# (indicates: failure_mode · title). 칸이 하나인 다리(파트 · 캠페인)는 늘 그 칸이라 적지 않는다(공유 블록 maps_to 에는 그 칸이 없다).
# 정의 파일의 그 관계가 같은 값 목록으로 칸을 적는다(시험이 본다)
_FROM_FIELD = "matched_from"
CANDIDATES_PER_OBJECT = 5
MIN_CONTAINED = 2           # 품는 쪽 후보 — 짧은 쪽이 이보다 짧으면 아무 글에나 걸린다
RULE_TEXT = ("규칙 선 = 해석 쪽 이름(파트 name · 소견 failure_mode — 없으면 title · 캠페인 scenario_kind)이 살아 있는 코어 객체의 "
             "key · 이름 · 허브 별칭 · 옛 key · 우리 별칭과 글자 그대로(앞뒤 공백만 걷고) 같고 그 칸들이 모두 객체 하나를 가리킬 때. "
             "그만 쓴(deprecated) 객체는 살아 있는 객체가 하나도 안 맞을 때만 셉니다 — 글자 그대로 하나면 규칙 선(그 끝에 "
             "dst_deprecated), 여럿이면 못 붙임. 우리 별칭의 끝은 따라갑니다(허브가 바꾼 key → 지금 key · 합쳐짐 → 합친 곳). 따라갈 곳이 "
             "없으면(지워짐 · 받은 적 없음 · 옮김) 그 글로는 규칙 선을 긋지 않고 그 끝을 까닭 · dst_state 와 함께 후보 맨 앞에 냅니다(확정할 "
             "수 없습니다 — 별칭을 고치십시오). "
             "후보 = 여럿이 맞음(칸끼리 엇갈림 · 끝이 거울에 없거나 그만 쓴 객체인 우리 별칭 포함) · 구분기호와 대소문자만 다름 · 한쪽이 "
             "다른 쪽을 품음 — 선이 아니고 사람이 고릅니다(그만 쓴 객체는 후보로 안 냅니다). "
             "사람 선은 다시 붙여도 남고, 가리키던 해석 객체가 사라지면 stale, 그 해석 쪽 이름이 바뀌면 drift.renamed 로 보입니다(같은 짝을 "
             "다시 확정하면 지금 이름으로 맞춥니다). 코어 끝의 key 가 바뀌면 그 이름 바뀜을 받기 전에 확정한 사람 선은 허브 받기가 새 "
             "key 로 옮기고(허브가 옛 key 를 다시 쓴 뒤 그 key 로 확정한 선은 다시 쓴 객체의 것으로 남습니다), 끝이 지워지거나 "
             "합쳐지거나 옮겨지면 선은 남고 dst_state 가 그 처지를 말합니다. counts 는 지금 거울로 센 것입니다 — 저장된 규칙 선과 다르면 "
             "drift 가 말합니다(다시 붙이면 맞춰집니다).")

_WHY_SAME = {"key": "key 가 구분기호 · 대소문자만 다릅니다", "label": "이름이 구분기호 · 대소문자만 다릅니다",
             "hub_alias": "허브 별칭이 구분기호 · 대소문자만 다릅니다", "alias": "우리 별칭이 구분기호 · 대소문자만 다릅니다"}
_WHY_HOLDS = {"key": "해석 쪽 글이 코어 key 를 품고 있습니다", "label": "해석 쪽 글이 코어 이름을 품고 있습니다",
              "hub_alias": "해석 쪽 글이 허브 별칭을 품고 있습니다", "alias": "해석 쪽 글이 우리 별칭을 품고 있습니다"}
_WHY_HELD = {"key": "코어 key 가 해석 쪽 글을 품고 있습니다", "label": "코어 이름이 해석 쪽 글을 품고 있습니다",
             "hub_alias": "허브 별칭이 해석 쪽 글을 품고 있습니다", "alias": "우리 별칭이 해석 쪽 글을 품고 있습니다"}
_WHY_MANY = "글자 그대로 맞는 코어 객체가 여럿입니다"
_WHY_STRAY = "글자 그대로 맞지만 우리 별칭은 거울에 없는 {key!r} 를 가리킵니다"
_WHY_DEAD_END = "우리 별칭이 가리키는 {key!r} 는 {said} — 확정할 수 없습니다(별칭을 고치거나 살아 있는 객체로 확정하십시오)"
_WHY_GONE_ALIAS = "글자 그대로 맞지만 우리 별칭은 그만 쓴(deprecated) {key!r} 를 가리킵니다"
# 정확 일치의 칸 — 같은 객체를 여러 칸이 가리키면 맞은 칸은 이 차례로 하나를 적고, 여럿이 맞으면 후보 까닭에 칸 이름을 단다
_EXACT_ORDER = ("alias", "key", "label", "hub_alias", "previous_key")
_FIELD = {"alias": "우리 별칭", "key": "key", "label": "이름", "hub_alias": "허브 별칭", "previous_key": "옛 key"}


@dataclass(frozen=True)
class Bridge:
    relation: str
    src_type: str
    dst_type: str
    cardinality: str
    name_props: tuple[str, ...]          # 부르는 칸의 차례(`NAME_PROP`)

    @property
    def single(self) -> bool:
        """한 해석 객체에 선 하나 — 사람 선이 있으면 규칙은 그 객체를 건너뛴다."""
        return self.cardinality in ("many_to_one", "one_to_one")


class ReportGone(Exception):
    """잠그려던 리포트 행이 없다 — 그사이 지워졌다(지우기가 굳은 뒤 차례가 왔다). 부르는 쪽은 404 로 말한다(검토 2차 11-11 항목 3)."""


@lru_cache(maxsize=1)
def bridges() -> dict[str, Bridge]:
    """해석 타입 → 다리. 정의 파일의 관계 가운데 출발에 `NAME_PROP` 의 타입이 든 것(어긋나면 시험이 잡는다).

    공유 정의(`maps_to` — StepForge 와 같은 블록, 11-11)는 출발이 여럿이다(StepForge `part_role` · `cad_part`(ST-25, 11-26) · 우리
    `cae_part`) — 우리 타입만 다리다. 그쪽 출발의 선은 내지도 받지도 않는다.
    """
    doc = json.loads((VOCAB_DIR / CORE_DEFS).read_text(encoding="utf-8"))
    out: dict[str, Bridge] = {}
    for r in doc.get("relation_types") or []:
        dst = r.get("dst_type_slugs") or []
        if len(dst) != 1:
            continue
        for src in r.get("src_type_slugs") or []:
            if src in NAME_PROP:
                out[src] = Bridge(r["slug"], src, dst[0], r.get("cardinality") or "many_to_many", NAME_PROP[src])
    return {t: out[t] for t in NAME_PROP if t in out}


def relations() -> list[str]:
    return [b.relation for b in bridges().values()]


def keep_on_reattach():
    """다시 붙일 때 남기는 선 — 다리의 사람 선. 리포트의 나머지 선(꾸러미 선 · 규칙 선)은 걷는다.

    ★붙이기의 본 트랜잭션 안에서 불린다 — 다리 정의 파일을 못 읽어도 붙이기를 깨지 않는다. 그때는 사람 표시(`basis: human`)만으로
    남기고(사람 선을 잃지 않는다), 다리는 다시 짓기에서 따로 깨져 `bridges.error` 로 말한다(검토 11-11).
    """
    human = func.coalesce(OntoRelation.properties["basis"].astext, "") == HUMAN
    try:
        rels = relations()
    except Exception:                       # noqa: BLE001 — 정의 파일 하나가 꾸러미 싣기를 막으면 안 된다
        logger.exception("다리 정의를 못 읽었다 — 다시 붙일 때 사람 표시만으로 사람 선을 남긴다")
        return human
    return and_(OntoRelation.relation.in_(rels), human)


def _basis(e: OntoRelation) -> str:
    return str((e.properties or {}).get("basis") or "")


def _rel(rid: str, key: str) -> str:
    """`<리포트 id>/part/3` → `part/3` — 리포트 보기의 다른 칸과 같은 상대 키."""
    pre = f"{rid}/"
    return key[len(pre):] if isinstance(key, str) and key.startswith(pre) else key


def _natural(key: str) -> list:
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", key or "")]


def _name(o: OntoObject, b: Bridge) -> str:
    """해석 객체를 부르는 글 — 규칙이 견주는 칸(`NAME_PROP` 차례로 처음 빈 글이 아닌 것 — 소견은 고장 종류, 없으면 제목) 그대로, 앞뒤
    공백만 걷는다(`match` 의 「정확」 과 같다). 사람 선의 `src_label` 은 확정 때의 이 글이다 — 다시 반입해 이 글이 달라지면 renamed
    다(객체 이름 label 이 아니다, 검토 2차 항목 8). 소견에 고장 종류가 새로 실리면 부르는 글이 제목에서 그것으로 바뀌어 renamed 다."""
    return _called(o, b)[0]


def _called(o: OntoObject, b: Bridge) -> tuple[str, str | None]:
    """(부르는 글, 그 글을 가져온 칸) — 칸이 다 비면 `("", None)`. 칸은 규칙 선의 `matched_from` 이다(`_FROM_FIELD`)."""
    for k in b.name_props:
        v = (o.properties or {}).get(k)
        if isinstance(v, str) and v.strip():
            return v.strip(), k
    return "", None


def _order(o: OntoObject) -> tuple:
    return list(NAME_PROP).index(o.type_slug) if o.type_slug in NAME_PROP else 9, _natural(o.key)


# ── 거울 한 타입 — 정확 색인 · 후보용 정규화 이름 ─────────────────────────────────────────────

@dataclass
class _Pool:
    exact: dict[str, dict[str, set[str]]] = field(default_factory=dict)    # 글 → {코어 key: 맞은 칸들}
    ours: dict[str, str] = field(default_factory=dict)                 # 우리 별칭 → 코어 key(거울에 살아 있는 것만)
    names: list[tuple[str, str, str]] = field(default_factory=list)    # (코어 key, 정규화 글, 어디서) — 후보용
    labels: dict[str, str] = field(default_factory=dict)               # 살아 있는 코어 key → 이름
    stray: dict[str, str] = field(default_factory=dict)                # 끝이 거울에 없는 우리 별칭 → 그 key — 엇갈림(후보)으로 센다
    quiet: set[str] = field(default_factory=set)                       # 그만 씀(deprecated) — 살아 있는 것이 하나도 안 맞을 때만 센다
    # 그 끝 key → (그 끝의 이름, 그 끝의 처지 낱말 `hub_state` — dst_state, 까닭 글 `dead_end_said` — 합친 곳까지의 줄)
    ends: dict[str, tuple[str, str, str]] = field(default_factory=dict)


async def _pool(db, dst_type: str) -> _Pool:
    pool = _Pool()
    quiet = pool.quiet
    rows = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == dst_type, OntoObject.report_id.is_(None), OntoObject.source == SOURCE_HUB,
        OntoObject.deleted.is_(False)))).scalars().all()
    for o in rows:
        pool.labels[o.key] = o.label or ""
        if o.status == "deprecated":
            quiet.add(o.key)        # 그만 씀 — 살아 있는 맞음을 막지 못하고 후보에도 안 나온다(match — 사용자 결정 11-12)
        for how, text in (("key", o.key), ("label", o.label or ""), *(("hub_alias", a) for a in hub_aliases(o))):
            if not text:
                continue
            pool.exact.setdefault(text, {}).setdefault(o.key, set()).add(how)
            if o.key not in quiet and normalize(text):
                pool.names.append((o.key, normalize(text), how))
    renamed = await renamed_keys(db, dst_type)
    for old, new in renamed.items():
        if new in pool.labels:
            pool.exact.setdefault(old, {}).setdefault(new, set()).add("previous_key")
    aliases = (await db.execute(select(OntoAlias.alias, OntoAlias.key).where(OntoAlias.type_slug == dst_type))).all()
    dead = {o.key: o for o in (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == dst_type, OntoObject.report_id.is_(None), OntoObject.source == SOURCE_HUB,
        OntoObject.deleted.is_(True)))).scalars().all()} if any(k not in pool.labels for _, k in aliases) else {}
    for alias, key in aliases:
        end, path, last = _follow(key, pool.labels, renamed, dead)
        if end is not None:
            # 끝이 살아 있다 — 허브가 key 를 바꿨으면 지금 key, 합쳤으면 합친 곳(끝까지 — 사용자 결정 D10 ①, 과제 잇기의 별칭과 같다)
            pool.ours[alias] = end
            if end not in quiet and normalize(alias):
                pool.names.append((end, normalize(alias), "alias"))
        else:
            # 따라갈 곳이 없다(지워짐 · 받은 적 없음 · 다른 타입으로 옮김) — 그 key 로는 긋지 않고, 사람이 이 글을 그 객체로 정했다는
            # 기록이라 다른 칸이 맞아도 그 글로는 규칙 선을 긋지 않는다(검토 2차 항목 9). 그 끝은 까닭과 함께 후보로 보인다(D10 ①)
            # 이름 · 처지는 그 끝(path[0] — 합쳐졌으면 merged)의 것이고, 까닭은 합친 곳까지의 줄을 다 말한다(「'B' 로 합쳐졌고 'B' 는
            # 허브에서 지워졌다」). 예전엔 마지막 행의 이름 · 처지만 실어 합쳐진 첫 걸음을 잃었다(검토 rv_beta2)
            pool.stray[alias] = key
            first = dead.get(path[0])
            pool.ends[key] = ((first.label or "") if first is not None else "", hub_state(first),
                              dead_end_said(path[1:], hub_state(last)))
    return pool


def _follow(key: str, live: dict, renamed: dict, dead: dict) -> tuple[str | None, list[str], OntoObject | None]:
    """우리 별칭의 끝 key → (살아 있는 끝 key 또는 None, 지나온 key 들, 마지막에 본 사라진 행). 허브가 바꾼 옛 key 는 지금 key 로, 합쳐진
    객체는 합친 곳으로 끝까지 따라간다(돌면 멈춘다 — `_HOPS` 와 같은 한도). 지나온 key 는 그 끝(바뀐 key 는 지금 key)부터 차례로 —
    돌면 다시 만난 key 까지다."""
    last, path = None, []
    for _ in range(10):
        key = renamed.get(key, key)
        if key in live:
            return key, [*path, key], None
        seen = key in path
        path.append(key)
        if seen:
            break
        last = dead.get(key)
        if last is None or not last.merged_into:
            break
        key = last.merged_into
    return None, path, last


def _rule(key: str, hows: set[str], t: str) -> dict:
    return {"verdict": "rule", "key": key, "matched_by": next(h for h in _EXACT_ORDER if h in hows), "text": t, "options": []}


def match(pool: _Pool, text: Any) -> dict:
    """해석 쪽 글 하나 → `verdict`(rule · candidates · unmatched · unnamed)와 그 근거. 쓰지 않는다.

    살아 있는 객체가 정한다(사용자 결정 11-12) — ① 살아 있는 객체 하나로 모이고 우리 별칭이 엇갈리지 않으면(끝이 거울에 없음 · 그만 씀)
    규칙 선 ② 아니면 살아 있는 것만 후보(글자 그대로 여럿 · 엇갈림 · 정규화) ③ 살아 있는 것이 하나도 안 맞을 때만 그만 쓴 객체 —
    글자 그대로 하나면 규칙 선(`deprecated: True` — 보기가 그 끝을 표시한다), 여럿이면 못 붙임. 우리 별칭의 끝이 따라갈 곳 없이
    사라졌으면 규칙 선은 없고 그 끝이 까닭 · `dst_state` 와 함께 후보 맨 앞이다(D10 ① — 그만 쓴 객체 하나가 맞아도 선이 아니다).
    """
    t = text.strip() if isinstance(text, str) else ""     # 앞뒤 공백만 걷는다(글자 견줌은 resolve_task 와 같다 — 판정은 머리말)
    if not t:
        return {"verdict": "unnamed", "text": "", "options": []}
    hits = {k: set(hows) for k, hows in pool.exact.get(t, {}).items()}
    if t in pool.ours:
        hits.setdefault(pool.ours[t], set()).add("alias")       # 우리 별칭도 칸 하나다 — 먼저가 아니다
    live = {k: hows for k, hows in hits.items() if k not in pool.quiet}
    stray = pool.stray.get(t)       # 끝이 거울에 없는 우리 별칭 — 그 끝도 한 표다(엇갈림)
    gone = pool.ours[t] if pool.ours.get(t) in pool.quiet else None     # 우리 별칭의 끝이 그만 씀 — 살아 있는 맞음과 엇갈린다
    if len(live) == 1 and stray is None and gone is None:
        (key, hows), = live.items()
        return _rule(key, hows, t)
    # 여럿 · 엇갈림 — 살아 있는 것만 후보다(그만 쓴 것은 새로 고르는 목록에 안 낸다 — 10-30 결정 · 검토 11-11 P3)
    why = (_WHY_STRAY.format(key=stray) if stray is not None else _WHY_GONE_ALIAS.format(key=gone) if gone is not None
           else _WHY_MANY)
    best: dict[str, tuple[int, int, str]] = {
        k: (0, 0, f"{why}({' · '.join(_FIELD[h] for h in _EXACT_ORDER if h in hows)})") for k, hows in live.items()}
    n = normalize(t)
    for key, name, how in pool.names:
        if name == n:
            got = (1, 0, _WHY_SAME[how])
        elif min(len(name), len(n)) >= MIN_CONTAINED and name in n:
            got = (2, -len(name), _WHY_HOLDS[how])             # 길게 품을수록 가깝다
        elif min(len(name), len(n)) >= MIN_CONTAINED and n in name:
            got = (2, -len(n), _WHY_HELD[how])
        else:
            continue
        if key not in best or got < best[key]:
            best[key] = got
    ranked = sorted(best.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[0]))
    room = CANDIDATES_PER_OBJECT - (stray is not None)
    options = [{"key": k, "label": pool.labels.get(k, ""), "why": why} for k, (_, _, why) in ranked[:room]]
    if stray is not None:
        # 우리 별칭의 끝 — 따라갈 곳이 없다(지워짐 · 받은 적 없음 · 옮김). 저절로 잇지 않고 그 끝을 까닭 · 처지(`dst_state` — 과제
        # `task_state` 와 같은 낱말)와 함께 맨 앞에 보인다(사용자 결정 D10 ① — 과제 잇기의 별칭과 같다). 확정은 거울에 살아 있는 것에만
        # 되므로(422) 사람은 별칭을 고치거나 살아 있는 객체로 확정한다
        lab, st, said = pool.ends.get(stray, ("", "unknown", STATE_SAID["unknown"]))
        options.insert(0, {"key": stray, "label": lab, "why": _WHY_DEAD_END.format(key=stray, said=said), "dst_state": st})
    if not options:
        # 살아 있는 것이 하나도 안 맞았다 — 그만 쓴 객체가 센다. 글자 그대로 하나면 선(보기에서 그만 씀 표시), 여럿이면 못 붙임
        dead = {k: hows for k, hows in hits.items() if k in pool.quiet}
        if len(dead) == 1:
            (key, hows), = dead.items()
            return {**_rule(key, hows, t), "deprecated": True}
        return {"verdict": "unmatched", "text": t, "options": []}
    out = {"verdict": "candidates", "text": t, "options": options}
    if len(ranked) > room:
        out["more"] = len(ranked) - room
    return out


# ── 계획(쓰지 않는다) · 다시 짓기 ─────────────────────────────────────────────────────────

_STATES = ("rule", "human", "stale", "renamed", "candidates", "unmatched", "unnamed")


async def plan(db, report: ImpactReport, *, rows: list | None = None, edges: list | None = None) -> dict:
    """그 리포트의 다리를 지금 거울로 셈한다 — **아무것도 쓰지 않는다.**

    셈(`counts`)의 단위 — rule · human · stale · renamed 는 **선** 수(human 은 가리키는 해석 객체가 있는 사람 선, stale 은 없는 것,
    renamed 는 human 가운데 그 객체를 부르는 이름(`NAME_PROP`)이 확정 때 남긴 `src_label` 과 달라진 것), candidates · unmatched · unnamed 는
    **선이 없는 해석 객체** 수(후보가 있다 · 없다 · 부르는 칸이 비었다).
    """
    rid, bmap = report.id, bridges()
    rels = {b.relation for b in bmap.values()}
    if rows is None:
        rows = (await db.execute(select(OntoObject).where(
            OntoObject.report_id == rid, OntoObject.type_slug.in_(list(bmap))))).scalars().all()
    if edges is None:
        edges = (await db.execute(select(OntoRelation).where(
            OntoRelation.report_id == rid, OntoRelation.relation.in_(list(rels))))).scalars().all()
    objs = sorted((o for o in rows if o.type_slug in bmap), key=_order)
    lines = [e for e in edges if e.relation in rels]
    present = {o.key for o in objs}
    human: dict[str, set[str]] = {}
    for e in lines:
        if _basis(e) == HUMAN and e.src_key in present:
            human.setdefault(e.src_key, set()).add(e.dst_key)
    pools = {b.dst_type: await _pool(db, b.dst_type) for b in bmap.values()}
    by_type = {t: {"objects": 0, **{s: 0 for s in _STATES}} for t in bmap}
    rules: list[dict] = []
    states: list[dict] = []
    for o in objs:
        b, c = bmap[o.type_slug], by_type[o.type_slug]
        c["objects"] += 1
        mine = human.get(o.key, set())
        c["human"] += len(mine)
        text, field = _called(o, b)
        if mine and b.single:
            states.append({"obj": o, "bridge": b, "state": "human"})
            continue
        m = match(pools[b.dst_type], text)
        if m["verdict"] == "rule" and m["key"] not in mine:
            rules.append({"relation": b.relation, "src_type": o.type_slug, "src_key": o.key, "dst_type": b.dst_type,
                          "dst_key": m["key"], "matched_by": m["matched_by"], "matched_text": m["text"],
                          **({_FROM_FIELD: field} if len(b.name_props) > 1 else {})})
            c["rule"] += 1
        state = "linked" if (mine or m["verdict"] == "rule") else m["verdict"]
        if state != "linked":
            c[state] += 1
        states.append({"obj": o, "bridge": b, "state": state, "match": m})
    stale = [e for e in lines if _basis(e) == HUMAN and e.src_key not in present]
    for e in stale:
        if e.src_type in by_type:
            by_type[e.src_type]["stale"] += 1
    # 같은 key 인데 부르는 이름이 바뀐 해석 객체의 사람 선 — 남기고 이기지만 조용히 따라가지 않는다(검토 11-11 P7). 새 칸을 두지 않고
    # 확정 때 남긴 이름(src_label)과 지금 부르는 이름을 견준다 — 규칙이 견주는 칸이다(객체 이름 label 이 아니다 — 캠페인 이름만
    # 바뀌고 종류가 그대로면 같은 다리다, 검토 2차 항목 8). 남긴 이름이 빈 글인 선(부르는 칸이 빈 객체에 확정했다)도 견준다 — 빈 글도
    # 확정 때 부르던 이름이라 그 객체에 이름이 생기면 바뀐 것이다(검토 3차 F1 — 참인지로 가르면 조용히 지나간다). 칸째 없는 선만 못 견준다.
    called = {o.key: _name(o, bmap[o.type_slug]) for o in objs}
    renamed = [e for e in lines if _basis(e) == HUMAN and e.src_key in present
               and "src_label" in (e.properties or {}) and (e.properties or {})["src_label"] != called[e.src_key]]
    for e in renamed:
        by_type[e.src_type]["renamed"] += 1
    mirror = {b.dst_type: len(pools[b.dst_type].labels) for b in bmap.values()}
    notes = [f"코어 거울에 {b.dst_type} 가 없습니다 — 허브에서 그 타입을 받아야(받을 타입 KOORM_SP_CORE_TYPES) {b.src_type} → "
             f"{b.dst_type} 다리({b.relation})가 섭니다" for t, b in bmap.items() if by_type[t]["objects"] and not mirror[b.dst_type]]
    counts = {**{s: sum(c[s] for c in by_type.values()) for s in _STATES}, "by_type": by_type, "mirror": mirror,
              "notes": notes, "computed_at": datetime.now(timezone.utc).isoformat()}
    return {"counts": counts, "rules": rules, "states": states, "stale": stale, "renamed": renamed, "lines": lines,
            "pools": pools, "called": called}


async def lock_report(db, rid: str) -> None:
    """한 리포트의 다리 · 해석 행 쓰기는 한 번에 하나 — 리포트 행을 FOR UPDATE 로 잠근다.

    ★모든 쓰기 길이 **이 잠금을 먼저** 잡는다(사람 선 확정 · 지우기 · 다시 짓기 · 꾸러미 붙이기의 본 트랜잭션). 차례가 엇갈리면
    교착이었다 — 붙이기가 선을 지운 뒤 FK 검사에서 확정의 행 잠금을, 확정은 규칙 선 지우기에서 붙이기를 기다렸다(검토 11-11 P4).
    둘이 함께 다시 지으면 같은 규칙 선을 두 번 넣어 유일 제약에 걸리는 것도 이 잠금이 막는다.
    ★행이 없으면 `ReportGone` — 커밋 전인 리포트 지우기 뒤에서 기다렸다가 지우기가 굳으면 잠글 행이 없다. 예전에는 조용히 지나가 쓰기가
    FK 에서 깨지고(500) 꾸러미 파일이 남았다(검토 2차 항목 3). 부르는 쪽은 404 로 말한다.
    """
    got = (await db.execute(select(ImpactReport.id).where(ImpactReport.id == rid).with_for_update())).scalar_one_or_none()
    if got is None:
        raise ReportGone(f"리포트 {rid} 가 그사이 지워졌습니다")


async def rebuild(db, report: ImpactReport) -> dict:
    """그 리포트의 다리를 다시 짓는다 — 규칙 선은 걷고 지금 거울로 다시 긋고, 사람 선은 그대로 둔다. 셈은 리포트의
    `ontology.bridges` 에 남는다. **커밋은 부르는 쪽이 한다.**"""
    await lock_report(db, report.id)
    # 잠근 뒤 요약을 다시 읽는다 — 잠그기 전에 읽은 객체로 쓰면 그사이 붙은 새 꾸러미의 요약(지문 · 파일)을 옛 값으로 덮었다(검토 11-11 P5)
    await db.refresh(report, attribute_names=["ontology"])
    p = await plan(db, report)
    await db.execute(delete(OntoRelation).where(
        OntoRelation.report_id == report.id, OntoRelation.relation.in_(relations()),
        func.coalesce(OntoRelation.properties["basis"].astext, "") != HUMAN))
    db.add_all([OntoRelation(relation=r["relation"], src_type=r["src_type"], src_key=r["src_key"], dst_type=r["dst_type"],
                             dst_key=r["dst_key"], source=SOURCE_SELF, deleted=False, report_id=report.id,
                             properties={"basis": RULE, "matched_by": r["matched_by"], "matched_text": r["matched_text"],
                                         **({_FROM_FIELD: r[_FROM_FIELD]} if _FROM_FIELD in r else {})})
                for r in p["rules"]])
    onto = {**(report.ontology if isinstance(report.ontology, dict) else {}), "bridges": p["counts"]}
    # 리포트 행은 ORM 으로 더럽히지 않고 문장으로 쓴다 — 저장점(rebuild_after_attach)이 되감기면 더럽혀진 객체는 만료되고,
    # 부르는 쪽(번들 반입 · 7-1 스캔)이 그 객체를 async 에서 읽으면 깨진다. 쓴 뒤에 메모리 값만 맞춘다.
    await db.execute(update(ImpactReport).where(ImpactReport.id == report.id).values(ontology=onto)
                     .execution_options(synchronize_session=False))
    set_committed_value(report, "ontology", onto)
    return p


async def rebuild_quietly(db, report: ImpactReport) -> dict:
    """다리를 **저장점(SAVEPOINT) 안에서** 다시 짓는다 — 깨지면 다리만 되감고 **부르는 쪽 세션 · 객체는 되감지 않는다.** 셈 또는
    `{"error": 짧은 꼴}`(`short_error` — 전문은 로그). 커밋은 부르는 쪽 — 꾸러미 붙이기는 본 트랜잭션과 한 번에, 같은 꾸러미 다시
    붙이기는 `rebuild_after_attach` 가 한다. 예전에는 세션을 통째로 되감아 부르는 쪽 객체가 만료됐고, 번들 반입이 응답을 짓다 500 이
    나고(리포트 · 꾸러미는 이미 굳은 뒤) 7-1 스캔이 다음 잡에서 멈췄다(검토 11-11 P1 · P8).
    """
    rid = report.id
    try:
        async with db.begin_nested():
            return (await rebuild(db, report))["counts"]
    except Exception as exc:                # noqa: BLE001 — 다리 하나가 실은 꾸러미를 무르게 하면 안 된다
        logger.exception("코어 다리 짓기 실패 — report %s", rid)
        return {"error": short_error(exc)}


async def reread(db, report: ImpactReport, rid: str) -> bool:
    """되감은 뒤 리포트 객체를 다시 읽어 둔다 — 되감기는 세션의 모든 객체를 만료시키고, 부르는 쪽(라우트 · 번들 반입 · 7-1)은 그
    객체를 계속 읽는다(async 에서 만료된 칸을 읽으면 깨진다 — key 도 만료돼 `rid` 를 따로 받는다). 그사이 지워졌으면 만료된 채로 둔다.
    다시 읽었으면 참 — 굳히다 깨진 붙이기는 이 값과 다시 읽은 요약으로 굳었는지를 정한다(`services.attach_ontology`)."""
    try:
        await db.refresh(report)
    except Exception:                       # noqa: BLE001 — 되감은 뒤의 정리가 원래 실패를 가리면 안 된다
        logger.warning("리포트 %s 를 다시 읽지 못했다 — 되감은 뒤 지워졌을 수 있다", rid, exc_info=True)
        return False
    return True


async def rebuild_after_attach(db, report: ImpactReport) -> dict:
    """같은 꾸러미를 다시 붙일 때(행은 그대로) 다리만 지금 거울로 다시 짓고(`rebuild_quietly`) 커밋한다 — **깨져도 붙이기를 무르지
    않는다.** 셈 또는 `{"error": 짧은 꼴}` — 다음 붙이기가 다시 짓는다.

    ★커밋이 깨지면(연결 끊김 등) 되감고 리포트 객체를 다시 읽어 둔다(`link_report` 와 같은 자세). 예전에는 깨진 트랜잭션을 그대로 두고
    돌아와 부르는 쪽의 다음 문장이 깨졌다 — 7-1 은 잡 원장에 `ontology` 를 못 적고 경고도 없이 빠졌다(검토 2차 항목 6). 그 길 하나를
    막은 것이다 — 7-1 원장이 비는 다른 틈(스캔 취소 · 원장을 굳히기 전 연결 끊김 · 이미 반입된 잡 키)은 열려 있다(`postprocess_return`
    의 꾸러미 단계 주석 · 검토 3차 11-14 결함 2). 굳었는데 응답만 잃은 커밋도 `error` 로 답한다 — 그때 다리는 지어져 있고 답만
    틀린다(다시 붙이면 다시 짓는다).
    """
    rid = report.id
    counts = await rebuild_quietly(db, report)
    try:
        await db.commit()                   # 지은 다리(또는 아무것도)를 굳히고 리포트 행 잠금을 푼다
    except Exception as exc:                # noqa: BLE001
        logger.exception("코어 다리 커밋 실패 — report %s", rid)
        await db.rollback()
        await reread(db, report, rid)
        counts = counts if counts.get("error") else {"error": short_error(exc)}
    return counts


def brief(counts: dict | None) -> str:
    """응답 문구 한 토막 — 「코어 다리 규칙 7 · 사람 0 · 후보 8 · 못 붙임 31」."""
    if not isinstance(counts, dict):
        return ""
    if counts.get("error"):
        return f"코어 다리를 못 지었습니다({counts['error']})"
    out = (f"코어 다리 규칙 {counts.get('rule', 0)} · 사람 {counts.get('human', 0)} · 후보 {counts.get('candidates', 0)} · "
           f"못 붙임 {counts.get('unmatched', 0) + counts.get('unnamed', 0)}")
    out += f" · 끊긴 사람 선 {counts['stale']}" if counts.get("stale") else ""
    return out + (f" · 이름 바뀐 사람 선 {counts['renamed']}" if counts.get("renamed") else "")


# ── 층 2 — 허브가 끝의 key 를 바꾸면 사람 선도 따라간다(사용자 결정 D10 ② · 10-30 「식별자 바뀜 — 같은 것이다」) ───────────────
# 지워지거나 합쳐지거나 다른 타입으로 옮겨진 끝은 옮기지 않는다 — 선은 남고 보기가 `dst_state` 로 말한다(사람이 본다). 규칙 선은
# 다시 붙일 때 지금 거울로 다시 그어지므로 옮기지 않는다(그사이 보기의 drift 가 말한다).
# ★따라가는 것은 그 이름 바뀜을 처음 받기 전에 그 끝을 얻은 선뿐이다 — 우리 개정 · 별칭과 같은 규칙(사용자 결정 12-04 「같은 규칙으로」 ·
# `keyed_at` · `renames`). 허브가 옛 key 를 다시 쓴 뒤(재사용 기간) 그 key 로 확정한 선은 다시 쓴 객체의 것이라 남는다.

def _keyed():
    """사람 선이 지금 끝을 얻은 때 — 비면 넣은 때(`synced_at` — 0034 를 올린 뒤 재기동 전에 옛 코드가 그은 선)."""
    return func.coalesce(OntoRelation.keyed_at, OntoRelation.synced_at)


async def renamed_human_ends(db) -> list[tuple[int, str]]:
    """허브가 key 를 바꾼 코어 끝을 가리키는 리포트의 사람 다리 선 가운데 그 이름 바뀜을 처음 받기 전에 그 끝을 얻은 것 — `(선 id,
    리포트 id)`. ★이름 풀기의 가림(`renamed_keys`)이 아니라 때로 가른다(`renames` · `keyed_at` — 사용자 결정 12-04 「같은 규칙으로」). 예전엔
    가림으로 골라, 이름 바뀜과 옛 key 를 다시 쓴 행이 반영 한 번 사이에 함께 오면 원래 선이 다시 쓴 객체에 남았고, 다시 쓴 행이 잠깐 안
    보이거나 그만 쓰거나 지워지면 그 기간에 확정한 선이 이름 바뀜 쪽으로 옮겨졌다(되돌리지 못한다). 읽기만 한다 — 층 2
    (`reflect_after_sync`)가 이 리포트 행들을 다른 옮기기와 한 문장으로 잠근 뒤 `follow_renamed_ends` 로 옮긴다."""
    out: list[tuple[int, str]] = []
    for b in {(x.relation, x.dst_type): x for x in bridges().values()}.values():
        pairs = await renames(db, b.dst_type)
        if not pairs:
            continue
        out += [(i, r) for i, r, k, at in (await db.execute(select(
            OntoRelation.id, OntoRelation.report_id, OntoRelation.dst_key, _keyed()).where(
            OntoRelation.relation == b.relation, OntoRelation.dst_type == b.dst_type, OntoRelation.dst_key.in_(sorted(pairs)),
            OntoRelation.report_id.isnot(None),
            func.coalesce(OntoRelation.properties["basis"].astext, "") == HUMAN))).all() if at < pairs[k][1]]
    return out


async def follow_renamed_ends(db, ids: list[int]) -> int:
    """리포트 행을 잠근 뒤 — 그 사람 선을 다시 읽어 끝을 지금 key 로 옮긴다. 옮긴 선 수. 커밋은 부르는 쪽(받기).

    같은 해석 객체에서 새 key 로 가는 선이 이미 있으면 — 사람 선이면 옛 줄을 지운다(남은 것이 그 짝이다), 규칙 선이면 그 규칙 선을
    지우고 사람 선을 옮긴다(사람이 이긴다 — 다시 지으면 다대일은 규칙이 그 객체를 건너뛰고 다대다는 같은 짝을 다시 긋지 않는다).
    ★옛 줄을 지울 때 그 메모는 버리지 않는다 — 남는 줄에 메모가 없으면 옛 줄의 메모와 쓴 사람(`note` · `note_by` — 한 벌로, 쓴 사람이 안
    적힌 옛 메모는 그대로 안 적힌 채 — 시스템 관리자만 본다)을 옮기고, 둘 다 있으면 남는 줄 것 그대로다(덧붙이지 않는다). 확정한 사람 ·
    때(`decided_by` · `decided_at`)는 남는 줄 것이다 — 그 짝을 확정한 기록이 거기 있다. 예전엔 옛 줄의 메모 · 쓴 사람 · 확정한 사람이 말없이
    사라졌다(검토 rv_beta2).
    ★다시 읽은 뒤에도 `renamed_human_ends` 와 같은 규칙으로 가른다(그 이름 바뀜을 처음 받기 전에 끝을 얻은 선만). 옮긴 선은 옮긴 때를 새로
    찍는다(`keyed_at`) — 옮겨 간 key 가 다른 것의 옛 이름이기도 하면(B → X 를 받은 뒤 A → B) 그 짝으로 다시 끌려가지 않는다. 이름 바뀜을
    받은 차례로 옮긴다 — 다른 끝이 옛 key 로 바뀌면(A → B 뒤에 X → A) A 의 선이 먼저 B 로 가야 같은 해석 객체에서 X 로 가던 선이 A 로 올 때
    원래 A 의 선과 한 줄로 접히지 않는다."""
    if not ids:
        return 0
    moved, maps, todo = 0, {}, []
    lines = (await db.execute(select(OntoRelation).where(OntoRelation.id.in_(ids))
                              .execution_options(populate_existing=True))).scalars().all()
    for e in lines:
        if _basis(e) != HUMAN:
            continue
        if e.dst_type not in maps:
            maps[e.dst_type] = await renames(db, e.dst_type)
        got = maps[e.dst_type].get(e.dst_key)
        if got is not None and (e.keyed_at or e.synced_at) < got[1]:
            todo.append((got[1], e.id, e, got[0]))
    stamp = (await db.execute(select(func.clock_timestamp()))).scalar_one() if todo else None   # 옮긴 선이 새 끝을 얻은 때
    for _, _, e, new in sorted(todo, key=lambda x: x[:2]):
        there = (await db.execute(select(OntoRelation).where(
            OntoRelation.relation == e.relation, OntoRelation.src_type == e.src_type, OntoRelation.src_key == e.src_key,
            OntoRelation.dst_type == e.dst_type, OntoRelation.dst_key == new))).scalar_one_or_none()
        if there is not None and _basis(there) == HUMAN:
            was, keep = e.properties or {}, there.properties or {}
            if was.get("note") and not keep.get("note"):
                # 남는 줄에 메모가 없다 — 옛 줄의 메모를 쓴 사람과 한 벌로 옮긴다(남는 줄에 남은 쓴 사람 칸은 그 메모의 것이 아니다)
                there.properties = {**{k: v for k, v in keep.items() if k != "note_by"}, "note": was["note"],
                                    **({"note_by": was["note_by"]} if was.get("note_by") else {})}
            await db.delete(e)
        else:
            if there is not None:
                await db.delete(there)
                await db.flush()
            e.dst_key, e.keyed_at = new, stamp
        moved += 1
    await db.flush()
    return moved


# ── 보기 ────────────────────────────────────────────────────────────────────────────────

async def _ends(db, lines: list, pools: dict) -> dict[tuple[str, str], tuple[str, bool, bool, str | None]]:
    """선의 코어 끝 → (이름, 살아 있나, 그만 씀, 처지). 거울에 살아 있는 것은 계획이 읽은 것으로(처지 None), 사라진 것은 한 번 더
    읽는다 — 처지는 과제 `task_state` 와 같은 낱말(`hub_state` — merged · moved · gone · hidden, 행이 없으면 허브가 바꾼 옛 key 면
    renamed · 아니면 unknown — 사용자 결정 D10 ②)."""
    out: dict[tuple[str, str], tuple[str, bool, bool, str | None]] = {}
    gone = set()
    for e in lines:
        pool = pools.get(e.dst_type)
        if pool is not None and e.dst_key in pool.labels:
            out[(e.dst_type, e.dst_key)] = (pool.labels[e.dst_key], True, e.dst_key in pool.quiet, None)
        else:
            gone.add((e.dst_type, e.dst_key))
    if gone:
        for o in (await db.execute(select(OntoObject).where(
                OntoObject.report_id.is_(None), OntoObject.source == SOURCE_HUB,
                OntoObject.key.in_(sorted({k for _, k in gone}))))).scalars().all():
            if (o.type_slug, o.key) in gone:
                out[(o.type_slug, o.key)] = (o.label, False, o.status == "deprecated", hub_state(o))
        for t in sorted({t for t, k in gone if (t, k) not in out}):
            old = await renamed_keys(db, t)
            for tt, k in gone:
                if tt == t and (t, k) not in out:
                    out[(t, k)] = (None, False, False, "renamed" if k in old else "unknown")
    return out


def _line(rid: str, e: OntoRelation, names: dict[str, str], ends: dict, called: dict[str, str] | None = None) -> dict:
    """선 하나 — `names` 는 해석 객체 key → 이름(label, 보이기), `called` 는 key → 지금 부르는 이름(renamed 견주기).

    해석 쪽 이름 칸 둘(사용자 결정 D10 ④ — `src_label` 은 그대로 두고 칸을 하나 더한다):
      `src_label`        지금 보이는 이름 — 해석 객체의 이름(label). 그 객체가 사라진 선(stale)은 확정 때 남긴 글
      `confirmed_label`  사람 선을 확정할 때 남긴 부르는 글(파트 name · 소견 failure_mode 없으면 title · 캠페인 scenario_kind — 선의
                         `src_label` 칸 그대로). 규칙 선은 null. 다른 응답의 `src_label`(stale 의 남긴 글 · `drift.renamed` 의
                         `src_label_then` · `relabeled.was`)과 같은 뜻이다
    """
    p = e.properties or {}
    lab, alive, dep, state = ends.get((e.dst_type, e.dst_key), (None, False, False, "unknown"))
    # dst_active — 허브에 살아 있나(사용 안 함 · 사라짐이면 거짓), dst_deprecated — 허브가 그만 쓰라고 한 끝(살아 있는 것이 하나도 안 맞아
    # 그만 쓴 객체로 그은 규칙 선 · 사람이 그만 쓴 객체에 이은 선 — 사용자 결정 11-12), dst_state — 살아 있지 않은 끝의 처지(과제
    # task_state 와 같은 낱말 — merged · moved · gone · hidden · renamed · unknown, 살아 있으면 null — 사용자 결정 D10 ②). 그런 끝의 사람
    # 선은 지우지 않고 남는다(합친 곳으로 옮기지 않는다 — 사람이 본다). key 만 바뀐 끝은 받기(층 2)가 새 key 로 옮긴다(그 이름 바뀜을
    # 처음 받기 전에 확정한 선만 — 허브가 옛 key 를 다시 쓴 뒤 그 key 로 확정한 선은 그대로)
    out = {"relation": e.relation, "basis": p.get("basis") or RULE, "src_type": e.src_type, "src_key": _rel(rid, e.src_key),
           "src_label": names.get(e.src_key) or p.get("src_label"), "dst_type": e.dst_type, "dst_key": e.dst_key,
           "dst_label": lab, "dst_active": alive, "dst_deprecated": dep, "dst_state": state,
           "confirmed_label": p.get("src_label") if (p.get("basis") or RULE) == HUMAN else None}
    for k in ("matched_by", "matched_text", _FROM_FIELD, "decided_by", "decided_at", "note", "note_by"):
        if p.get(k):
            out[k] = p[k]
    if out["basis"] == HUMAN and "src_label" in p and called and e.src_key in called and called[e.src_key] != p["src_label"]:
        out["renamed_from"] = p["src_label"]        # 확정 때 부르던 이름 — 지금 부르는 이름과 다르다(drift.renamed). 빈 글일 수 있다
    return out


async def view(db, report: ImpactReport, *, rows: list, edges: list) -> dict:
    """리포트 보기(`ontology_view`)의 `bridges` — 선(규칙 · 사람) · 끊긴 사람 선 · 후보 · 못 붙인 것 · 셈 · 규칙 글."""
    rid = report.id
    p = await plan(db, report, rows=rows, edges=edges)
    names, called = {o.key: o.label for o in rows}, p["called"]
    present = {s["obj"].key for s in p["states"]}
    ends = await _ends(db, p["lines"], p["pools"])
    live = sorted((e for e in p["lines"] if e.src_key in present),
                  key=lambda e: (list(NAME_PROP).index(e.src_type) if e.src_type in NAME_PROP else 9,
                                 _natural(e.src_key), e.dst_key))
    out: dict[str, Any] = {
        "rule": RULE_TEXT,
        "counts": p["counts"],
        "lines": [_line(rid, e, names, ends, called) for e in live],
        "stale": [_line(rid, e, names, ends, called) for e in sorted(p["stale"], key=lambda e: _natural(e.src_key))],
        "candidates": [{"src_type": s["obj"].type_slug, "src_key": _rel(rid, s["obj"].key), "src_label": s["obj"].label,
                        "name": s["match"]["text"], "relation": s["bridge"].relation, "dst_type": s["bridge"].dst_type,
                        "options": s["match"]["options"], **({"more": s["match"]["more"]} if s["match"].get("more") else {})}
                       for s in p["states"] if s["state"] == "candidates"],
        "unmatched": {},
        "unnamed": {},
    }
    for s in p["states"]:
        if s["state"] in ("unmatched", "unnamed"):
            out[s["state"]].setdefault(s["obj"].type_slug, []).append(_rel(rid, s["obj"].key))
    stored = {(e.relation, e.src_key, e.dst_key) for e in p["lines"] if _basis(e) != HUMAN}
    planned = {(r["relation"], r["src_key"], r["dst_key"]) for r in p["rules"]}
    drift: dict[str, Any] = {}
    notes = []
    if stored != planned:
        drift["add"] = [{"relation": r, "src_key": _rel(rid, s), "dst_key": d} for r, s, d in sorted(planned - stored)]
        drift["drop"] = [{"relation": r, "src_key": _rel(rid, s), "dst_key": d} for r, s, d in sorted(stored - planned)]
        notes.append("거울이나 별칭이 붙인 뒤 바뀌었습니다 — 저장된 규칙 선이 지금 셈과 다릅니다. 꾸러미를 다시 붙이면(같은 꾸러미도 됩니다) "
                     "규칙 선을 다시 짓습니다(사람 선은 그대로).")
    if p["renamed"]:
        drift["renamed"] = [{"relation": e.relation, "src_key": _rel(rid, e.src_key), "dst_key": e.dst_key,
                             "src_label_then": (e.properties or {})["src_label"], "src_label_now": called.get(e.src_key)}
                            for e in sorted(p["renamed"], key=lambda e: _natural(e.src_key))]
        notes.append("다시 반입한 꾸러미에서 사람 선이 가리키는 해석 객체를 부르는 이름(파트 name · 소견 failure_mode(없으면 title) · 캠페인 "
                     "scenario_kind)이 확정 때와 다릅니다 — 사람 선은 그대로 남고 규칙은 그 객체를 건너뜁니다. 같은 것을 가리키는지 사람이 "
                     "봅니다(같으면 같은 짝을 다시 확정해 지금 이름으로 맞추고, 아니면 그 사람 선을 지우고 다시 확정하십시오).")
    if drift:
        out["drift"] = {**drift, "note": " ".join(notes)}
    return out


# ── 사람 선 — 확정 · 지우기(권한은 부르는 쪽 — 리포트 주인 · 시스템 관리자, 사용자 결정 11-10) ──────────────────

def _full(rid: str, key: str) -> str:
    key = (key or "").strip()
    return key if key.startswith(f"{rid}/") else f"{rid}/{key}"


def _refuse(status: int, error: str, detail: str, **more) -> dict:
    return {"ok": False, "status": status, "error": error, "detail": detail, **more}


async def confirm(db, report: ImpactReport, *, src_key: str, dst_key: str, dst_type: str = "", relation: str = "",
                  by: str = "", note: str = "") -> dict:
    """사람 선을 긋는다 — 후보든 아니든 **타입이 맞는 짝이면** 된다. 다시 붙여도 남는다. 커밋은 부르는 쪽.

    거절(→ `ok: False` · `status` · `error`) — 그런 해석 객체가 없다(404 not_found) · 다리가 없는 타입(422 no_bridge) · 관계 이름이
    다르다(422 wrong_relation) · 끝 타입이 다르다(422 wrong_type — cae_part 는 part 에만) · 거울에 없는 코어 객체(422 not_in_mirror) ·
    허브에서 사용 안 함(422 inactive) · 다대일인데 다른 사람 선이 이미 있다(409 already_bound — 먼저 지운다) · 리포트가 그사이
    지워졌다(404 report_gone).
    같은 짝의 규칙 선이 있으면 그 선을 사람 선으로 올린다 — 규칙이 적은 맞은 칸 · 글 · 부른 칸(`matched_by` · `matched_text` ·
    `matched_from`)은 걷는다(사람 선에는
    없다 — 지우면 다시 짓기가 규칙 선을 새로 긋는다). 다대일이면 그 객체의 다른 규칙 선은 다시 짓기에서 빠진다(사람이 이긴다).
    같은 짝의 사람 선이 이미 있으면 `already` — 그 객체를 부르는 이름이 확정 때와 달라졌으면(renamed) 남긴 이름을 지금 것으로 맞추고
    확정한 사람 · 때를 새로 적는다(`relabeled` — 사람이 「같은 것」 이라 했다, 검토 2차 항목 8).
    메모(`note`)를 쓰면 쓴 사람(`note_by`)을 함께 적는다 — 보이는 사람은 그 사람 · 시스템 관리자다(라우트 · `identity.shown_note`).
    메모 없이 이름만 맞추면 옛 메모와 그 쓴 사람이 그대로 남는다. 이름이 그대로인 짝을 새 메모와 함께 다시 확정하면 메모와 쓴 사람만
    새로 적는다(확정한 사람 · 때는 그대로 — 예전에는 그 메모를 말없이 버렸다). 메모를 새로 적었으면 `noted`(이름을 맞출 때도).
    """
    rid, bmap = report.id, bridges()
    try:
        await lock_report(db, rid)
    except ReportGone:
        return _refuse(404, "report_gone", "리포트가 그사이 지워졌습니다")
    await db.refresh(report, attribute_names=["ontology"])     # 잠근 뒤 요약 — already 가 돌려주는 셈도 지금 것이다
    key = _full(rid, src_key)
    found = (await db.execute(select(OntoObject).where(
        OntoObject.report_id == rid, OntoObject.key == key))).scalars().all()
    # 꾸러미 키는 타입 안에서만 유일하다 — 같은 키가 두 타입에 있으면 부른 관계 · 코어 타입의 다리가 있는 타입을, 말하지 않았으면 다리가 있는
    # 타입을 고른다(예전엔 늘 먼저 읽힌 쪽이라 다른 쪽은 확정할 길이 없었다 — 다음 판 목록 11-15)
    def fits(o) -> bool:
        b_ = bmap.get(o.type_slug)
        return b_ is not None and (not relation or b_.relation == relation) and (not dst_type or b_.dst_type == dst_type)
    obj = next((o for o in sorted(found, key=lambda o: o.type_slug) if fits(o)),
               next((o for o in found if o.type_slug in bmap), found[0] if found else None))
    if obj is None:
        return _refuse(404, "not_found", f"이 리포트에 해석 객체 {_rel(rid, key)!r} 가 없습니다 — report_cae 의 key(예 part/3)를 쓰십시오")
    b = bmap.get(obj.type_slug)
    if b is None:
        return _refuse(422, "no_bridge", f"{obj.type_slug} 에는 코어 다리가 없습니다 — "
                       + " · ".join(f"{x.src_type} → {x.dst_type}({x.relation})" for x in bmap.values()) + " 만 잇습니다")
    if relation and relation != b.relation:
        return _refuse(422, "wrong_relation", f"{obj.type_slug} 의 다리는 {b.relation} 입니다({relation} 아님)")
    if dst_type and dst_type != b.dst_type:
        return _refuse(422, "wrong_type", f"{obj.type_slug} 는 {b.dst_type} 에만 잇습니다({dst_type} 아님)")
    dst_key = (dst_key or "").strip()
    core = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == b.dst_type, OntoObject.key == dst_key, OntoObject.report_id.is_(None),
        OntoObject.source == SOURCE_HUB))).scalar_one_or_none()
    if core is None:
        other = sorted(set((await db.execute(select(OntoObject.type_slug).where(
            OntoObject.key == dst_key, OntoObject.report_id.is_(None)))).scalars()))
        if other:
            return _refuse(422, "wrong_type", f"{dst_key!r} 는 {' · '.join(other)} 입니다 — {obj.type_slug} 는 {b.dst_type} 에만 잇습니다")
        return _refuse(422, "not_in_mirror", f"코어 거울에 {b.dst_type} {dst_key!r} 가 없습니다 — 받은 적이 없거나 key 가 틀렸습니다"
                       " (ontology_find 로 찾으십시오)")
    if core.deleted:
        return _refuse(422, "inactive", f"코어 {b.dst_type} {dst_key!r} 는 허브에서 사용 안 함입니다 — 살아 있는 것에만 잇습니다",
                       merged_into=core.merged_into)
    lines = (await db.execute(select(OntoRelation).where(
        OntoRelation.report_id == rid, OntoRelation.relation == b.relation, OntoRelation.src_key == key))).scalars().all()
    same = next((e for e in lines if e.dst_key == dst_key), None)
    name, now = _name(obj, b), datetime.now(timezone.utc).isoformat()
    end = {(b.dst_type, dst_key): (core.label, True, core.status == "deprecated", None)}
    if same is not None and _basis(same) == HUMAN:
        p = same.properties or {}
        was = p.get("src_label") or ""
        noted = {"note": note, "note_by": by or ""} if note and (p.get("note"), p.get("note_by")) != (note, by or "") else {}
        if was == name:
            if noted:
                same.properties = {**p, **noted}
                await db.flush()
            return {"ok": True, "already": True, **({"noted": True} if noted else {}),
                    "line": _line(rid, same, {key: obj.label}, end, {key: name}),
                    "bridges": (report.ontology or {}).get("bridges") if isinstance(report.ontology, dict) else None}
        same.properties = {**p, "src_label": name, "decided_by": by or "", "decided_at": now, **noted}
        await db.flush()
        got = await rebuild(db, report)
        return {"ok": True, "already": True, "relabeled": {"was": was, "now": name}, **({"noted": True} if noted else {}),
                "line": _line(rid, same, {key: obj.label}, end, {key: name}), "bridges": got["counts"]}
    if b.single:
        bound = [e.dst_key for e in lines if _basis(e) == HUMAN and e.dst_key != dst_key]
        if bound:
            return _refuse(409, "already_bound", f"{_rel(rid, key)} 에는 사람 선이 이미 있습니다(→ {bound[0]}) — {b.relation} 는 "
                           "한 객체에 하나입니다. 먼저 그 선을 지우십시오", existing=bound[0])
    replaced = [e.dst_key for e in lines if b.single and _basis(e) != HUMAN and e.dst_key != dst_key]
    props = {"basis": HUMAN, "decided_by": by or "", "decided_at": now, "src_label": name,
             **({"note": note, "note_by": by or ""} if note else {})}
    # 이 사람 선이 지금 끝을 얻은 때 — 허브가 그 끝의 이름 바뀜을 처음 받은 때와 견준다(`keyed_now` — 끝의 key 가 지금 바뀐 이름으로 풀리면
    # 그 이름 바뀜의 것이다 · 사용자 결정 12-04 「같은 규칙으로」 · 읽기 ⓑ). 규칙 선을 올려도 지금이다(규칙 선을 그은 때가 아니다)
    keyed = await keyed_now(db, dst_key, type_slug=b.dst_type)
    if same is not None:
        # 규칙이 적은 맞은 칸 · 글은 걷는다 — 정의의 설명이 「다른 근거 층에서는 비운다」 다(`maps_to` 공통 블록 · 재검토 11-15 RF-C-2).
        # 예전에는 그 둘을 남겨 사람이 이은 선이 「옛 key 와 글자 그대로 맞았다」 고 말했다(읽는 코드는 없었다)
        same.properties, same.keyed_at = props, keyed
        line = same
    else:
        line = OntoRelation(relation=b.relation, src_type=obj.type_slug, src_key=key, dst_type=b.dst_type, dst_key=dst_key,
                            properties=props, source=SOURCE_SELF, deleted=False, report_id=rid, keyed_at=keyed)
        db.add(line)
    await db.flush()
    got = await rebuild(db, report)
    return {"ok": True, "already": False, "promoted_rule": same is not None, "replaced_rule": replaced,
            "line": _line(rid, line, {key: obj.label}, end, {key: name}), "bridges": got["counts"]}


async def remove(db, report: ImpactReport, *, src_key: str, dst_key: str) -> dict:
    """사람 선을 지운다 — 끊긴 사람 선(해석 객체가 사라진 것)도 지울 수 있다. 규칙 선은 지우지 않는다(다시 지으면 다시 선다).
    커밋은 부르는 쪽. 리포트가 그사이 지워졌으면 404 report_gone."""
    rid = report.id
    try:
        await lock_report(db, rid)
    except ReportGone:
        return _refuse(404, "report_gone", "리포트가 그사이 지워졌습니다")
    key, dst_key = _full(rid, src_key), (dst_key or "").strip()
    line = (await db.execute(select(OntoRelation).where(
        OntoRelation.report_id == rid, OntoRelation.relation.in_(relations()), OntoRelation.src_key == key,
        OntoRelation.dst_key == dst_key))).scalars().first()
    if line is None:
        return _refuse(404, "not_found", f"{_rel(rid, key)} → {dst_key!r} 다리 선이 없습니다")
    if _basis(line) != HUMAN:
        return _refuse(409, "rule_line", "규칙 선은 지우지 않습니다 — 다시 지으면 다시 섭니다. 다대일 다리(파트 · 캠페인)는 다른 짝을 "
                       "사람 선으로 확정하면 그것이 이깁니다. 다대다(소견)의 규칙 선을 걷는 길은 아직 없습니다")
    obj = (await db.execute(select(OntoObject.key, OntoObject.label).where(
        OntoObject.report_id == rid, OntoObject.key == key))).first()
    # 지운 선도 보기의 선과 같은 꼴 — 코어 끝의 이름 · 살아 있나 · 그만 씀 · 처지까지(예전엔 그 넷을 빼 무엇을 지웠는지 몰랐다 — 다음 판
    # 목록 11-15). 끝은 지금 거울로 읽는다(살아 있으면 그 이름, 아니면 `_ends` 의 처지)
    core = (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == line.dst_type, OntoObject.key == line.dst_key, OntoObject.report_id.is_(None),
        OntoObject.source == SOURCE_HUB))).scalar_one_or_none()
    end = ({(line.dst_type, line.dst_key): (core.label, True, core.status == "deprecated", None)}
           if core is not None and not core.deleted else await _ends(db, [line], {}))
    was = _line(rid, line, {key: obj.label} if obj is not None else {}, end)
    await db.delete(line)
    await db.flush()
    got = await rebuild(db, report)
    return {"ok": True, "was": was, "was_stale": obj is None, "bridges": got["counts"]}
