from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator


def public_origin(d: dict | None, *, full: bool = False) -> dict | None:
    """계보 칸의 응답 꼴 — 지은 사람의 이메일(by)은 DB 에만 둔다(사용자 결정 12-22 · 포털 계약 §1).

    부품 앱이 적은 긴 칸(files · notes)과 부착 검토의 칸(moves · review)은 세션 하나를 볼 때(full)만 싣는다. 지운 앞 세션에서 옮겨 둔 줄(left)은 볼 수 없는
    세션의 번호가 들 수 있어 싣지 않는다 — 부착 검토가 가려서 보인다."""
    hide = {"by", "left"} if full else {"by", "left", "files", "notes", "moves", "review"}
    return {k: v for k, v in d.items() if k not in hide} if isinstance(d, dict) else None


def kind_of(d: dict) -> dict:
    """파생 종류 칸 — carryover(이월) · variant(일괄 후보를 올린 세션) · app(부품 앱이 돌려준 세션) · setdeck(자리의 상세를 켠 세션). 칸이 생기기 전(12-23)에 지은 파생에는
    지어내지 않고 뺀다."""
    return {"kind": d["kind"]} if d.get("kind") else {}


def _plain(v: str) -> str:
    """앱이 적는 글 — 앞뒤 빈칸을 떼고, 빈 글과 제어 문자(DB 의 JSON 칸이 받지 못하는 NUL 따위)는 거절한다."""
    v = v.strip()
    if not v or any(ord(c) < 32 and c not in "\n\t" for c in v):
        raise ValueError("빈 글이거나 쓸 수 없는 제어 문자가 있습니다")
    return v


Text = Annotated[str, AfterValidator(_plain)]
SESSION_ID = "^[0-9A-Za-z]{1,26}$"
Shift = Annotated[float, Field(ge=-1000, le=1000)]           # NaN 은 범위 밖이다


class OriginFile(BaseModel):
    model_config = {"extra": "forbid"}
    filename: Text = Field(min_length=1, max_length=512)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")


class AppOrigin(BaseModel):
    """이 세션이 어느 세션의 덱을 어느 앱에서 고친 것인가 — 부품 앱이 새 세션을 만들 때 적는다(sessions.derived_from 의 kind app)."""

    model_config = {"extra": "forbid"}
    session_id: str = Field(pattern=SESSION_ID, description="덱을 가져간 DynaForge 세션 — 부른 사람이 볼 수 있어야 한다")
    app: Text = Field(min_length=1, max_length=40, description="고친 앱의 이름(예 BatteryForge)")
    app_version: Text | None = Field(default=None, min_length=1, max_length=64, description="그 앱의 판이나 커밋")
    item: Text | None = Field(default=None, min_length=1, max_length=200, description="그 앱 안의 항목이나 작업 번호")
    revision: Text | None = Field(default=None, min_length=1, max_length=64, description="그 항목의 판")
    url: Text | None = Field(default=None, max_length=500, pattern=r"^(https?://\S+|/[^/\\\s]\S*)$", description="그 항목을 여는 주소 — http(s):// 또는 / 로 시작")
    actor: Literal["person", "ai", "script"] | None = Field(default=None, description="누가 고쳤나 — person(화면) · ai(MCP) · script(토큰)")
    files: list[OriginFile] = Field(default_factory=list, max_length=200, description="가져간 파일의 이름과 sha256 — 그 뒤 원본이 바뀌었는지 비교가 말한다")
    notes: list[Text] = Field(default_factory=list, max_length=100, description="사람이 읽을 줄(한 줄 300자까지) — 옮긴 접촉 · 세트, 자리 차이")

    @field_validator("notes")
    @classmethod
    def _short(cls, v: list[str]) -> list[str]:
        if any(len(x) > 300 for x in v):
            raise ValueError("notes 는 한 줄이 300자까지입니다. 나눠 적으십시오")
        return v


class SessionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    # 비우면 같은 그룹(department — 사용자 결정 12-01 「같은 그룹 공개로 시작」). 그룹이 빈 사람의 세션은 아무에게도 안 보인다.
    visibility: str | None = Field(default=None, pattern="^(company|department|team|private)$")
    # 부품 앱이 고친 덱을 돌려줄 때 — 원본 세션과 앱의 항목(계보 kind app)
    derived_from: AppOrigin | None = None


class FileImport(BaseModel):
    """남의 세션(보이는 것)의 파일을 내 세션으로 가져온다 — 덱과 인클루드를 한 번에 가져오게 여럿."""
    from_session_id: str = Field(min_length=1, max_length=26)
    file_ids: list[int] = Field(min_length=1, max_length=50)


class SlotChoice(BaseModel):
    """자리에서 사람이 고른 것 — 원본 덱의 파트 번호, 부품 앱의 모델 수준, 그 번호를 다른 자리와 나눠 쓰지 않는다는 확인."""
    model_config = {"extra": "forbid"}
    pids: list[int] | None = Field(default=None, min_length=1, max_length=200)
    level: str | None = Field(default=None, min_length=1, max_length=80)
    alone: bool | None = None


class SetDeckChoices(BaseModel):
    """상세를 켤 때 고른 것(multipart 의 choices 칸) — 자리는 구성에 적힌 slot 그대로."""
    model_config = {"extra": "forbid"}
    slots: dict[str, SlotChoice] = Field(default_factory=dict, max_length=2000)
    deck_file_id: int | None = Field(default=None, ge=1, description="원본 덱 — 비우면 구성이 말한 지문의 덱이나 하나뿐인 주 덱")
    deck_units: Literal["t-mm-s", "kg-mm-ms", "g-mm-ms", "kg-m-s"] | None = Field(default=None, description="원본 덱의 단위 — 비우면 밀도의 크기로 본다")


class SetDeckRefs(SetDeckChoices):
    """상세 켜기의 JSON 꼴 — 구성과 묶음이 이미 올라간 세션 파일을 가리킨다."""
    files_session_id: str = Field(pattern=SESSION_ID)
    config_file_id: int = Field(ge=1)
    bundle_file_ids: list[int] = Field(default_factory=list, max_length=200)
    name: str | None = Field(default=None, min_length=1, max_length=255)


class DeckRef(BaseModel):
    session_id: str = Field(min_length=1, max_length=26)
    file_id: int = Field(ge=1)


class SectionCompare(BaseModel):
    """두 덱(보이는 아무 세션 — 과제가 달라도)을 한 평면으로 잘라 단면 그림 — 엔진은 `section`. b 가 없으면 a 하나만."""
    a: DeckRef
    b: DeckRef | None = None
    axis: Literal["auto", "x", "y", "z"] = "auto"
    at: float | None = None
    mode: Literal["panels", "overlay"] = "panels"
    isotropic: bool = False
    width: int = Field(default=1200, ge=430, le=4000)
    height: int = Field(default=900, ge=240, le=4000)


class DeckPick(BaseModel):
    """견줄 덱 — file_id 를 비우면 그 세션의 주 덱(다른 덱이 부르지 않는 덱이 딱 하나일 때)."""
    model_config = {"extra": "forbid"}
    session_id: str = Field(pattern=SESSION_ID)
    file_id: int | None = Field(default=None, ge=1)


class DeckCompare(BaseModel):
    """b(새 덱)를 a(원본)와 견준다. a 를 비우면 b 세션의 계보가 가리키는 앞 세션."""
    model_config = {"extra": "forbid"}
    b: DeckPick
    a: DeckPick | None = None
    limit: int = Field(default=30, ge=1, le=200, description="목록마다 싣는 줄 수 — 전체 수는 total 에 있다")


class SessionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    status: str | None = Field(default=None, pattern="^(active|archived)$")
    # 공개 범위 — 소유자만 바꿀 수 있다(라우터가 _require_session 으로 이미 강제).
    visibility: str | None = Field(default=None, pattern="^(company|department|team|private)$")
    # 덱 판 라벨 · 연결된 CAD(DF-15) — 보낸 칸만 맞춘다(null 은 지운다)
    deck_revision_label: str | None = Field(default=None, min_length=1, max_length=64)
    linked_cad: "LinkedCad | None" = None
    # 허브 과제 · 개발 단계(자동 파이프라인 KR-AP1 · 사용자 결정 11-27) — 보낸 칸만 맞춘다(null 은 지운다). 과제는 과제명 · 과제코드 ·
    # 옛 과제명 · 별칭 무엇이든 — 판 확정과 같은 규칙으로 풀어 과제명을 남기고 못 풀면 거절한다. 개발 단계는 dev_rev 꼴
    task_key: str | None = Field(default=None, min_length=1, max_length=300)
    dev_rev: str | None = Field(default=None, min_length=1, max_length=8)


class LinkedCad(BaseModel):
    """연결된 CAD — StepForge 과제 id · 판(DF-15)."""

    model_config = {"extra": "forbid"}
    project_id: str = Field(min_length=1, max_length=128)
    revision: str | None = Field(default=None, min_length=1, max_length=64)


class DeriveRefs(BaseModel):
    """이월 파생의 JSON 꼴(사용자 결정 12-19 A3 (나)) — 묶음이 이미 올라간 세션 파일을 가리킨다(서버 안에서 새 세션으로 복사 · 바이트는 LLM 을
    거치지 않는다). plan.json 은 파일 이름(마지막 조각)이 plan.json 인 것 하나, 나머지는 계획 files 표의 이름(마지막 조각)과 같아야 한다."""

    model_config = {"extra": "forbid"}
    bundle_session_id: str = Field(min_length=1, max_length=26)
    bundle_file_ids: list[int] = Field(min_length=1, max_length=1000)
    linked_cad: "LinkedCad | None" = None
    dev_rev: str | None = Field(default=None, min_length=1, max_length=8)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    rebind: Literal["refuse", "geometric"] | None = None
    rebind_tol: float | None = Field(default=None, gt=0)
    shared_nodes: Literal["refuse", "follow"] | None = None
    new_part_contacts: Literal["report", "inherit"] | None = None
    new_part_velocity: Literal["report", "inherit"] | None = None


class AttachmentChoice(BaseModel):
    """부착 검토의 결정 — 화면에서 본 덱의 지문과, 그 덱을 쓰는 까닭."""

    model_config = {"extra": "forbid"}
    deck_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    note: Text = Field(min_length=1, max_length=500)


class AttachmentMove(BaseModel):
    """그대로 둔 부품 하나를 옮기는 법 — leader 의 이동을 따라간 다음(비우면 제자리에서) offset_mm 만큼 더."""

    model_config = {"extra": "forbid"}
    pid: int = Field(ge=1)
    leader: int | None = Field(default=None, ge=1, description="따라갈 이웃 — 부착 검토 줄의 상대이고 통째로 옮긴 부품")
    offset_mm: tuple[Shift, Shift, Shift] | None = Field(default=None, description="X · Y · Z 로 더 옮길 거리(mm)")


class AttachmentFollow(BaseModel):
    model_config = {"extra": "forbid"}
    moves: list[AttachmentMove] = Field(min_length=1, max_length=50)


class VariantsSubmit(BaseModel):
    """일괄 덱 잡(사용자 결정 12-19 E2 (가)) — model 은 세션 파일 이름, variables · candidates 는 계약 §7 꼴 목록 그대로, bases 는 기저 머리
    세션 파일 이름 목록. 칸의 뜻은 바이너리(deck_variants)가 판정한다."""

    model_config = {"extra": "forbid"}
    model: str = Field(min_length=1, max_length=512)
    variables: list[dict] = Field(min_length=1, max_length=100)
    candidates: list[dict] = Field(min_length=1, max_length=1000)
    bases: list[str] = Field(default_factory=list, max_length=100)


class VariantPromote(BaseModel):
    model_config = {"extra": "forbid"}
    name: str | None = Field(default=None, min_length=1, max_length=255)


class PartRename(BaseModel):
    """덱 파일의 *PART 제목 바꾸기(DF-15)."""

    model_config = {"extra": "forbid"}
    file_id: int = Field(gt=0)
    title: str = Field(max_length=70)


class SessionRead(BaseModel):
    id: str
    name: str
    description: str | None
    status: str
    visibility: str = "private"
    deck_revision_label: str | None = None
    linked_cad: dict | None = None
    task_key: str | None = None
    dev_rev: str | None = None
    # 계보 — 파생 세션이면 {session_id, plan_key, step_forge_project, at, state, kind(carryover · variant)}(DF-RL1 · by 는 DB 에만) + 인클루드 덱이면 flatten_job_id, 아니면 null.
    # 부착 검토의 칸(moves — 옮긴 안의 이동 · review — 사람이 정한 덱과 까닭)은 세션 하나를 볼 때만.
    # 부품 앱이 돌려준 세션이면 {session_id, kind(app), app, app_version, item, revision, url, actor, at} — files · notes 는 세션 하나를 볼 때만
    derived_from: dict | None = None
    created_at: datetime
    updated_at: datetime
    file_count: int | None = None

    model_config = {"from_attributes": True}

    @field_validator("derived_from")
    @classmethod
    def _no_email(cls, v: dict | None) -> dict | None:
        return public_origin(v)


class FileRead(BaseModel):
    id: int
    session_id: str
    filename: str
    kind: str
    origin_job_id: str | None
    size_bytes: int
    sha256: str | None
    meta: dict | None
    created_at: datetime

    model_config = {"from_attributes": True}


SessionUpdate.model_rebuild()
DeriveRefs.model_rebuild()
