"""ORM models for the KooRemapper Platform.

Kept in a single module (small schema) — users, PAT, sessions, files, jobs.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    is_system_admin: Mapped[bool] = mapped_column(default=False, nullable=False)
    # 소속 — 세션 가시성의 department/team 판정에 쓴다. 포털/SSO 가 주는 값을 그대로 받고
    # 정규화는 값이 쌓인 뒤에. 빈 값끼리는 매칭되지 않는다(미설정끼리 보이면 사고다).
    department: Mapped[str | None] = mapped_column(String(120))
    team: Mapped[str | None] = mapped_column(String(120))
    # 로그인 토큰 판 — JWT 가 이 값을 싣고, 다르면 거절한다. 비밀번호를 바꾸면(본인 · 관리자 재설정) 올린다 — 옛 JWT 가 끊긴다.
    # PAT 는 이 값을 보지 않는다(사용자 결정 12-03 B7 「JWT 만 끊는다」).
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    tokens: Mapped[list["PersonalAccessToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class PersonalAccessToken(Base):
    __tablename__ = "personal_access_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)  # display: kr_ + 8
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="tokens")


class Session(Base):
    """A 'project' — a group of uploaded/generated LS-DYNA files."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)  # rel to storage_dir
    # 덱 판 라벨 · 연결된 CAD(StepForge 과제 · 판) — 리스크 앱이 판을 헷갈리지 않게(DF-15 · 0026). 둘이 다르면 세션 응답이 경고한다
    deck_revision_label: Mapped[str | None] = mapped_column(String(64))
    linked_cad: Mapped[dict | None] = mapped_column(JSONB)   # {project_id, revision}
    # 허브 과제(과제명 — plm_task key) · 개발 단계 코드(pre · dv1 … · mp) — 자동 파이프라인 원천의 subject(KR-AP1 · 0027)
    task_key: Mapped[str | None] = mapped_column(String(300))
    dev_rev: Mapped[str | None] = mapped_column(String(8))
    # 계보 — 이월 계획으로 지은 파생 세션이면 {session_id, plan_key, step_forge_project, at, by, state}(DF-RL1 · 0035) + 인클루드 덱이면
    # 시스템이 건 펼침 잡 flatten_job_id(검토 D1 · 이관 없음), 부착 검토의 moves · review(sessions/attachment.py · 이관 없음), 아니면 null
    derived_from: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    # 공개 범위 — company|department|team|private (HEAX Hub 와 같은 4단).
    # 기본 private: 만들어 두기만 한 세션이 조직에 노출되지 않는다. 넓히는 것은 소유자의 명시 행위.
    visibility: Mapped[str] = mapped_column(
        String(16), default="private", server_default="private", index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(   # 바뀐 것 목록(0032)
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    files: Mapped[list["SessionFile"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class SessionFile(Base):
    __tablename__ = "session_files"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    rel_path: Mapped[str] = mapped_column(String(1024), nullable=False)  # rel to the storage root, not the session dir
    kind: Mapped[str] = mapped_column(String(16), default="input", nullable=False)  # input|output|generated|carryover(파생)|variant(일괄 덱 후보) — 뒤 둘은 입력 덱으로 세지 않는다
    origin_job_id: Mapped[str | None] = mapped_column(String(26), index=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    meta: Mapped[dict | None] = mapped_column(JSONB)  # info parse: nodes/elems/parts/bbox/includes
    created_at: Mapped[datetime] = mapped_column(   # 바뀐 것 목록(0032)
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )

    session: Mapped[Session] = relationship(back_populates="files")


class ImpactReport(Base):
    """A structured drop/impact study ingested from a koo_*_report HTML.

    kind ∈ {deep, sphere, impact}. Study-level fields live here; per-case metrics
    live in ``impact_cases`` (promoted rollup columns there enable cheap ranking).
    """

    __tablename__ = "impact_reports"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(12), index=True, nullable=False)  # deep|sphere|impact
    # 읽기 공유 범위 — 반입(예약) 시점에 검증한 소속 id 를 **얼려서** 적는다.
    # 소유자가 나중에 소속을 옮겨도 과거 리포트의 공유 범위가 따라 움직이면, 그 리포트를 근거로 한
    # 비교·보고가 조용히 달라진다(요청서 §8). 읽는 사람의 소속은 요청마다 새로 검증한다.
    shared_affiliation: Mapped[str | None] = mapped_column(String(120), index=True)
    label: Mapped[str | None] = mapped_column(String(255))
    # 원본 HTML 을 담은 SessionFile — 온디맨드 시계열 재파싱용. 삭제돼도 리포트는 유지.
    source_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("session_files.id", ondelete="SET NULL"), index=True
    )
    # 이 결과를 만든 원본 K파일(SessionFile) — 한 K에 여러 리포트가 매달린다(1:N).
    # scenario.json 의 template 파일명으로 자동 매칭되거나 수동 지정.
    source_kfile_id: Mapped[int | None] = mapped_column(
        ForeignKey("session_files.id", ondelete="SET NULL"), index=True
    )
    # 시뮬레이션 조건 — 원본 scenario.json 은 SessionFile(kind=scenario)로 보관하고,
    # 여기엔 조건 요약(angle_source/tolerance/height 등)만 캐시한다.
    scenario_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("session_files.id", ondelete="SET NULL")
    )
    scenario: Mapped[dict | None] = mapped_column(JSONB)
    # 결과 이미지 — 번들로 함께 반입한 그림·영상. `[{path, file_id, kind, role, case_key,
    # set_name, bytes, can_llm_view}]`. ★`can_llm_view` 로 png/jpeg/gif/webp 와 mp4 를 가른다:
    # 모델은 영상을 못 본다. 매핑 정본은 리포트 자신(`set_report.media`)이고, 선언이 없는 종류
    # (deep)는 케이스에 묶지 않고 목록으로만 둔다 — 파일명으로 추측한 매핑은 틀려도 그럴듯하다.
    media: Mapped[list | None] = mapped_column(JSONB)
    # 렌더 기록 — SceneForge 렌더 결과(C-11)마다 한 줄(render_id · ok · 까닭 · 경고 · 받은 시각 · 출력 sha).
    # 성공한 렌더의 그림은 위 `media` 에 **더하고**(role render · render_id), 실패는 여기에만 남긴다.
    renders: Mapped[list | None] = mapped_column(JSONB)
    # 붙인 CAD 형상 묶음(StepForge fe_cad — C-6 · C-7) — 받는 쪽 검사를 통과한 요약과 저장한 파일 id. 리포트 하나에 하나.
    cad: Mapped[dict | None] = mapped_column(JSONB)
    # 해석 온톨로지 적재 요약(0020) — 어휘 판 · 꾸러미 파일 · 실은 건수 · 경고. 행은 onto_objects(report_id 로 묶임).
    ontology: Mapped[dict | None] = mapped_column(JSONB)
    # 과제/개발단계 수동 메타 — {project, dev_revision:{phase,round?}, design_variation?, doe?}.
    # DataHub 등재 폼의 기본값으로도 쓰인다.
    eng_meta: Mapped[dict | None] = mapped_column(JSONB)
    # 리포트 초점/변형 라벨(수동) — 같은 전각도라도 "카메라 디테일"·"코너 정밀" 등 초점이
    # 다른 리포트를 구분·검색하기 위한 자유 태그. doe_strategy(방향 컨셉)와 직교한다.
    focus: Mapped[str | None] = mapped_column(String(64), index=True)
    # 외부 잡 키(`stcx:<slurm id>`) — 후처리 예약(7-1)이 반입한 리포트에만 있다. **잡 하나에 리포트 하나**(7-2):
    # 같은 키를 다시 반입하려 하면 새로 만들지 않고 이 행을 알린다. 손으로 올린 리포트는 비어 있다.
    external_job_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    # 예약 원장 — 예약 때 받은 잡 이름 · sim_type · 해석 조건(높이 · 바닥 · 프리셋 · 위치 DOE) · 예약 잡 id.
    # 리포트 자신이 가진 값(sim_params 등)을 덮지 않으려고 따로 둔다(7-5 — 같은 조건끼리 묶는 근거).
    reservation: Mapped[dict | None] = mapped_column(JSONB)
    # 검색·정렬용 승격 컬럼(JSONB 대신 컬럼으로 빠른 필터). 인제스트 시 채운다.
    worst_stress: Mapped[float | None] = mapped_column(Float, index=True)
    worst_g: Mapped[float | None] = mapped_column(Float)
    max_severity: Mapped[str | None] = mapped_column(String(12), index=True)  # CRITICAL|WARNING|INFO
    drop_height: Mapped[float | None] = mapped_column(Float, index=True)
    scenario_type: Mapped[str | None] = mapped_column(String(32), index=True)  # cuboid_geometry 등
    generator: Mapped[str | None] = mapped_column(String(40))
    generator_version: Mapped[str | None] = mapped_column(String(40))
    schema_str: Mapped[str | None] = mapped_column(String(64))
    project_name: Mapped[str | None] = mapped_column(String(255))
    doe_strategy: Mapped[str | None] = mapped_column(String(64))
    test_dir: Mapped[str | None] = mapped_column(String(1024))
    sim_params: Mapped[dict | None] = mapped_column(JSONB)
    parts: Mapped[list | None] = mapped_column(JSONB)  # [{part_id,name,group}]
    findings: Mapped[list | None] = mapped_column(JSONB)
    summary: Mapped[dict | None] = mapped_column(JSONB)  # 전역 최악 롤업
    n_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )

    cases: Mapped[list["ImpactCase"]] = relationship(
        back_populates="report", cascade="all, delete-orphan", passive_deletes=True
    )


class ImpactCase(Base):
    """One case of a study: deep=single, sphere=per-angle, impact=per face×position."""

    __tablename__ = "impact_cases"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    report_id: Mapped[str] = mapped_column(
        ForeignKey("impact_reports.id", ondelete="CASCADE"), index=True, nullable=False
    )
    case_key: Mapped[str] = mapped_column(String(255), nullable=False)
    identity: Mapped[dict | None] = mapped_column(JSONB)  # sphere: angle{}, impact: face+pos
    num_states: Mapped[int | None] = mapped_column(Integer)
    success: Mapped[bool | None] = mapped_column(Boolean)
    parts_metrics: Mapped[dict | None] = mapped_column(JSONB)  # {pid: {peak_*}}
    # 랭킹 정렬용 승격 컬럼 (케이스 롤업).
    max_stress: Mapped[float | None] = mapped_column(Float)
    max_g: Mapped[float | None] = mapped_column(Float)
    max_disp: Mapped[float | None] = mapped_column(Float)
    min_safety_factor: Mapped[float | None] = mapped_column(Float)

    report: Mapped[ImpactReport] = relationship(back_populates="cases")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    operation: Mapped[str] = mapped_column(String(40), nullable=False)
    args: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    resolved_cmd: Mapped[dict | None] = mapped_column(JSONB)  # argv + generated yaml
    status: Mapped[str] = mapped_column(
        String(12), default="queued", index=True, nullable=False
    )  # queued|running|succeeded|failed|canceled
    progress: Mapped[int | None] = mapped_column(SmallInteger)
    exit_code: Mapped[int | None] = mapped_column(Integer)
    stdout_path: Mapped[str | None] = mapped_column(String(1024))
    stderr_path: Mapped[str | None] = mapped_column(String(1024))
    input_file_ids: Mapped[list | None] = mapped_column(JSONB)
    output_file_ids: Mapped[list | None] = mapped_column(JSONB)
    error_summary: Mapped[str | None] = mapped_column(Text)
    # 성공한 잡에도 남기는 경고(개행 왕복 등). `error_summary` 는 실패 자리라 여기가 따로 있어야
    # 한다 — rc=0 인데 산출 덱이 상한 경우가 실제 사고의 모양이었다(캠페인 사건 1·7).
    warnings: Mapped[list | None] = mapped_column(JSONB)
    # 이 잡이 **어느 빌드·어느 환경**에서 돌았나 — 진단 번들의 근거다.
    # {binary:{revision,binary_sha256,…}, gmsh:{available,version}, platform:{app_env}, host:{nodename}}
    # ⚠ `/api/health` 는 "지금" 만 말한다. 배포 자리 바이너리가 이 캠페인에서 다섯 번 덮였으므로
    # (context-notes 27) 사흘 전 로그를 받아도 그때의 빌드를 알 방법이 없었다.
    env_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)   # 바뀐 것 목록(0032)
    # ── 외부 잡(다른 클러스터에 던진 것) ───────────────────────────────────
    # 로컬 잡은 워커의 자식 프로세스라 워커가 죽으면 같이 죽는다. 외부 잡은 아니다 —
    # stcx 에 던진 4시간짜리는 API 를 재기동해도 계속 돈다. 그래서 수명 판정을
    # **프로세스가 아니라 이 칸들로** 한다. 이걸 안 두면 재기동 한 번에 running 이
    # 전부 failed 로 지워지고(reconcile_orphans), 잡은 멀쩡히 도는 채로 화면에서 사라진다.
    external_kind: Mapped[str | None] = mapped_column(String(40), index=True)   # 예: "stcx_mcp"
    external_ref: Mapped[dict | None] = mapped_column(JSONB)   # {registry_id, slurm_job_ids, work_dir, ...}
    external_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


# ── 온톨로지 — 허브 거울과 자체 정의를 **한 꼴로** ─────────────────────────
# 표 이름·칸·타입을 StepForge 와 **같게** 둔다(계획서 §4). 둘을 맞댈 날이 오는데 이름이
# 다르면 그 일부터 해야 한다. `properties` 는 양쪽 다 **JSONB** 다(§2-b).
#
# `source` 가 「누가 이것의 정본인가」 다 — `hub` 는 받은 것이라 **우리가 고치지 않는다**
# (SP `managed_by` 와 같은 뜻 · `objects/routes.py:2268` 이 허브 쪽에서 만들기까지 거절한다).
# `dynaforge` 는 우리 것이다.

SOURCE_HUB = "hub"
SOURCE_SELF = "dynaforge"


class OntoType(Base):
    """객체 타입 정의 — 허브 카탈로그 스냅샷(`plm_task` 등)과 자체 정의(`dev_revision`)."""

    __tablename__ = "onto_types"
    __table_args__ = (UniqueConstraint("slug", name="uq_onto_types_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # `CorePropertyOut` 목록 그대로 — key·label·data_type·unit·required·multi·enum_options·
    # ref_type_slug·help. **우리가 해석해서 줄이지 않는다**(규칙 5: 모르는 칸은 무시한다).
    properties: Mapped[list | None] = mapped_column(JSONB)
    relations: Mapped[list | None] = mapped_column(JSONB)      # 이 타입에 걸리는 관계 slug 들
    source: Mapped[str] = mapped_column(String(20), default=SOURCE_SELF, nullable=False)
    # 허브 카탈로그의 `revision` 지문. 바뀌면 정의가 바뀐 것이다 — 알린다(계획서 §6).
    catalog_revision: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OntoRelationType(Base):
    """관계 종류 정의 — 방향·전이·순환 금지·끝점 제약이 **데이터**로 있어야 한다."""

    __tablename__ = "onto_relation_types"
    __table_args__ = (UniqueConstraint("slug", name="uq_onto_relation_types_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    inverse_label: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    directed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    transitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    acyclic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # `many_to_one`·`one_to_many`·`many_to_many`·`one_to_one`. **정의 파일에만 있고 코어 API
    # 응답에는 없다** — 그래서 받은 것은 비어 있고, 자체 정의에서만 채워진다(0012).
    cardinality: Mapped[str | None] = mapped_column(String(20))
    src: Mapped[list | None] = mapped_column(JSONB)            # 허용 출발 타입(비면 제약 없음)
    dst: Mapped[list | None] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(20), default=SOURCE_SELF, nullable=False)
    catalog_revision: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OntoObject(Base):
    """객체 — 허브 거울과 자체 객체가 **한 표**에 산다.

    ★`key` 가 정체성이다(uuid 가 아니다 — 받는 쪽의 id 는 허브 것과 다르다). 그래서
    `(type_slug, key)` 가 유일하고, 선도 `key` 로 잇는다.

    ⚠**지우지 않는다** — 허브에서 사라진 것은 `deleted` 로 표시만 한다(규칙 4). 우리 선이
    그것을 가리키고 있을 수 있고, 지우면 그 선이 끊긴 채 조용히 남는다.
    """

    __tablename__ = "onto_objects"
    __table_args__ = (
        UniqueConstraint("type_slug", "key", name="uq_onto_objects_type_key"),
        Index("ix_onto_objects_label", "label"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    type_slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(300), nullable=False)
    label: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    properties: Mapped[dict | None] = mapped_column(JSONB)
    # ★허브가 식별자를 바꿀 때(`renamed_from` · `previous_keys`) 이 행이 지나온 옛 key 들 — 키트 10-21 규칙 5.
    #   옛 → 새 짝은 `onto_previous_keys` 에도 남긴다(층 2 가 우리 개정 · 별칭의 옛 값을 거기서 푼다).
    #   우리 개정(dev_revision)은 과제가 바뀌거나 합쳐져 옮겨질 때 옛 `<과제>@<코드>` 를 여기 남긴다.
    previous_keys: Mapped[list | None] = mapped_column(JSONB)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # 지운 것이 아니라 **이 자격으로 더 이상 안 보이는 것**(소유 부서가 옮겨 갔다). 이름·칸이
    # 안 오므로 가진 값은 두고 비활성만 한다 — 없던 것은 만들지 않는다(규칙 4).
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    merged_into: Mapped[str | None] = mapped_column(String(300))
    # 허브가 이 행의 타입을 다른 타입으로 합쳐 옮겼으면 간 곳(같은 key) — 비활성 행에만 찬다(키트 11-28 · 규칙 17 · 0029).
    moved_to: Mapped[str | None] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(20), default=SOURCE_SELF, nullable=False)
    updated_at: Mapped[str | None] = mapped_column(String(40))   # 허브가 준 ISO 문자열 그대로
    # 리포트에서 나온 행(해석 어휘 cae_* — 0020)이면 그 리포트. 리포트를 지우면 함께 사라지고, 읽기는 리포트 가시성을 따른다.
    # 허브 거울 · 우리 개정은 비어 있다 — 전사 공개 보기(`/ontology/objects`)는 비어 있는 행만 낸다.
    report_id: Mapped[str | None] = mapped_column(
        ForeignKey("impact_reports.id", ondelete="CASCADE"), index=True, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # 우리 개정(dev_revision)이 **지금 key 를 얻은 때** — 만들 때 · 걷힌 판을 되살릴 때 · 다른 과제에서 옮겨 올 때(이름 바뀜 · 합친 과제
    # 옮기기) 찍는다(0034). 허브가 그 과제의 이름 바뀜을 처음 받은 때(`onto_previous_keys.seen_at`)보다 앞이면 이름 바뀜을 따라가고, 뒤면
    # 다시 쓴 옛 key 의 것으로 남는다(사용자 결정 12-04 「판이 만들어진 때로 가른다」). 비어 있으면(0034 를 올린 뒤 재기동 전에 옛 코드가
    # 만든 판) 만든 때(`synced_at`)로 본다. 허브 거울 행은 그 행이 그 key 를 **가리기 시작한 때**다 — 새로 들어올 때 · 지움 · 안 보임 ·
    # 그만 씀에서 산 것 · 합쳐진 것 · 옮겨진 것으로 돌아올 때 · 이름 바뀜으로 옮겨 올 때 층 1 이 찍는다(`sp_core.save_rows` · `_rekey`). 층 2
    # 자동 잇기가 옛 과제명을 다시 쓴 행이 나타나기 전에 이은 기계 선을 가른다(사용자 결정 12-09 D4 테두리 — 그 전의 행은 비어 있어 받은 때
    # `synced_at` 으로 본다). 해석 행은 비어 있다.
    keyed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OntoRelation(Base):
    """선 — **끝점은 `key` 로** 잇는다(`CoreRelationOut` 이 그렇게 생겼다).

    끝점 타입이 여럿이라 FK 가 없다. 리포트를 끝으로 하는 우리 선은 리포트가 지워질 때 **DB 트리거**가 함께 지운다
    (`trg_impact_reports_drop_links` — 마이그레이션 0019, FK 연쇄 삭제와 같은 몫).
    """

    __tablename__ = "onto_relations"
    __table_args__ = (
        UniqueConstraint("relation", "src_type", "src_key", "dst_type", "dst_key",
                         name="uq_onto_relations_edge"),
        Index("ix_onto_relations_dst", "dst_type", "dst_key"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    relation: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    src_type: Mapped[str] = mapped_column(String(80), nullable=False)
    src_key: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    dst_type: Mapped[str] = mapped_column(String(80), nullable=False)
    dst_key: Mapped[str] = mapped_column(String(300), nullable=False)
    properties: Mapped[dict | None] = mapped_column(JSONB)
    # 허브 선의 근거 메모와 허브가 준 갱신 시각(ISO 문자열 그대로) — SP 사본 표 꼴(키트 10-21 §4)
    evidence_note: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[str | None] = mapped_column(String(40))
    # 끊은 선은 지우지 않고 표시만 한다(이 표의 규약 — sp-receive-1030 결정)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(20), default=SOURCE_SELF, nullable=False)
    report_id: Mapped[str | None] = mapped_column(          # 리포트에서 나온 선(0020) — OntoObject.report_id 와 같은 뜻
        ForeignKey("impact_reports.id", ondelete="CASCADE"), index=True, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # 코어 다리 사람 선이 **지금 끝(dst_key)을 얻은 때** — 사람이 확정할 때(새 선 · 규칙 선을 올릴 때) · 받기 반영이 끝을 새 key 로 옮길 때
    # 찍는다(0034). 허브가 그 끝의 이름 바뀜을 처음 받은 때(`onto_previous_keys.seen_at`)보다 앞이면 이름 바뀜을 따라가고, 뒤면 다시 쓴
    # 옛 key 의 것으로 남는다(사용자 결정 12-04 「같은 규칙으로」 — 판 · 별칭의 `keyed_at` 과 같다). `synced_at` 은 넣을 때 한 번이고(규칙
    # 선을 올려도 · 끝을 옮겨도 그대로) 확정 때(`properties.decided_at`)는 끝을 옮겨도 그대로라 이 칸을 따로 둔다. 비어 있으면(0034 를 올린 뒤
    # 재기동 전에 옛 코드가 그은 선) `synced_at` 으로 본다. 허브 선 · 규칙 선은 비어 있다.
    keyed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OntoSyncState(Base):
    """타입별 수신 시계. ★**규칙 1·2 가 사는 자리다.**

    `as_of` 는 **서버가 준 값을 그대로** 둔다(우리 시계로 만들면 몇 초 차이로 그 사이 행이
    샌다). 그리고 쪽이 남아 있는 동안(`next` 가 있는 동안)에는 **옮기지 않는다** — 중간에서
    멈춘 쪽이 남은 쪽을 영영 안 받는다.
    """

    __tablename__ = "onto_sync_state"

    type_slug: Mapped[str] = mapped_column(String(80), primary_key=True)
    objects_as_of: Mapped[str | None] = mapped_column(String(40))
    relations_as_of: Mapped[str | None] = mapped_column(String(40))
    catalog_revision: Mapped[str | None] = mapped_column(String(120))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # ok | skipped | error — `skipped` 는 규칙 11 의 `-CORE-0001`(공개 안 된 타입)이다. 그 타입만 건너뛰고
    # 실행 결과를 「확인 필요」 로 알린다(키트 10-21 — 나머지 타입은 계속 받는다).
    last_status: Mapped[str | None] = mapped_column(String(20))
    last_error: Mapped[str | None] = mapped_column(Text)


class OntoAlias(Base):
    """자유 문자열 → 정본 식별자. **사람이 붙인 기록**이다.

    ★`(type_slug, alias)` 가 유일하다 — 한 문자열이 두 과제를 가리키면 그 데이터로는 아무
    질문에도 답할 수 없다(SP §4.1 이 `key_scope` 에서 같은 말을 한다).

    누가 언제 붙였는지 남긴다 — 틀린 것을 되짚을 수 있어야 한다. 자동으로 붙인 것은 여기
    안 적는다(그것은 별칭이 아니라 그냥 일치다).
    """

    __tablename__ = "onto_aliases"
    __table_args__ = (
        UniqueConstraint("type_slug", "alias", name="uq_onto_aliases_alias"),
        Index("ix_onto_aliases_key", "type_slug", "key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    alias: Mapped[str] = mapped_column(String(500), nullable=False)
    key: Mapped[str] = mapped_column(String(300), nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    confirmed_by: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 이 별칭이 **지금 key 를 가리키게 된 때** — 붙일 때 · 다른 과제로 고쳐 붙일 때 · 옮겨질 때(이름 바뀜 · 합친 과제 옮기기). 붙인 때
    # (`confirmed_at` — 되짚기 기록)는 그대로 두고 이 칸만 바뀐다. 개정의 `keyed_at` 과 같은 규칙으로 이름 바뀜을 따라갈지 가른다(0034).
    keyed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OntoPreviousKey(Base):
    """허브가 바꾼 식별자 — (타입, 옛 key) → 지금 key(SP 키트 10-21 규칙 5).

    가진 행 · 선은 받을 때 새 key 로 옮긴다 — 옛 key 로 가진 행이 다른 객체로 보이면(허브가 비운 옛 key 를 다른 객체가
    다시 썼다 — `sp_core._rekey` 의 남기는 세 조건) 그 행과 선은 그대로 두고 이 짝만 적는다. 이 표는 **다른 곳에 남은 옛 값**
    (우리 개정 · 별칭 · 다른 행의 참조 칸)을 푸는 데 쓴다. A→B→C 면 A · B 둘 다 C 를 가리킨다.
    """

    __tablename__ = "onto_previous_keys"

    type_slug: Mapped[str] = mapped_column(String(80), primary_key=True)
    old_key: Mapped[str] = mapped_column(String(300), primary_key=True)
    key: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    # 이 옛 key 의 이름 바뀜을 우리 박스가 **처음 받은 때** — 같은 것을 다시 받아도(허브는 옛 식별자를 늘 함께 보낸다) 고쳐 쓰지 않는다.
    # A→B→C 로 이어 바뀌면 A 는 처음 그대로, 옛 key 가 다른 것의 이름 바뀜이 되면(다시 쓴 A 가 D 로 바뀜) 그때로 다시 센다(`sp_core._rekey`).
    # 쪽 경계 꼴(앞선 트랜잭션의 앞 쪽에서 다시 쓴 객체가 옛 key 의 행을 덮어 ② 로만 남김)은 그 트랜잭션이 굳은 때로 찍는다(12-12 W3 ·
    # 12-13 D-1 — 그 뒤에 그 key 로 정한 것은 다시 쓴 객체의 것 · `sp_core._record_pairs`).
    # 우리 개정 · 별칭 · 코어 다리 사람 선은 이것보다 먼저 지금 key 를 얻은 것만 따라간다(0034 — 예전엔 받을 때마다 고쳐 썼다)
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OntoCatalog(Base):
    """받은 카탈로그(`GET /api/core`) — **정의 판이 바뀔 때만** 한 줄을 더한다(규칙 12).

    직전 것과 견줘 무엇이 달라졌는지(타입 · 칸 · 관계)를 실행 기록에 남긴다.
    """

    __tablename__ = "onto_catalogs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    revision: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OntoSyncRun(Base):
    """받기 한 번의 기록 — 결과는 셋이다(규칙 16): ok(정상) · needs_check(확인 필요) · failed(실패).

    본 트랜잭션이 깨져도 남도록 따로 쓴다. `problems` 가 「확인 필요」 사유, `notes` 가 알림(정의 판 바뀜 등).
    """

    __tablename__ = "onto_sync_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)   # normal | full
    allow_shrink: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trigger: Mapped[str] = mapped_column(String(20), default="worker", nullable=False)  # worker | admin
    requested_by: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    result: Mapped[str] = mapped_column(String(20), default="running", nullable=False)  # running | ok | needs_check | failed
    revision: Mapped[str | None] = mapped_column(String(120))
    counts: Mapped[dict | None] = mapped_column(JSONB)
    problems: Mapped[list | None] = mapped_column(JSONB)
    notes: Mapped[list | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)


# ── 레시피 — 빌드 없이 쌓이는 분석 함수(docs/01-plan/features/recipes-1026.plan.md) ──────
# 레시피는 이름 · 소유만 들고, 코드 · 메타는 **판**에 있다. 판은 바뀌지 않는다 — 고치면 새 판이다.
# 실행 기록은 근거다. 세션 · 잡 · 산출 파일이 지워져도 기록은 남아야 하므로 그 칸들은 SET NULL 이다.

RECIPE_VERSION_STATUSES = ("draft", "candidate", "registered", "superseded")


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(20), default="report", nullable=False)
    # 처음 올린 사람. git 에서 읽어 들인 레시피는 비어 있다(사용자 id 는 박스마다 다르다).
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    origin: Mapped[str] = mapped_column(String(10), default="platform", nullable=False)  # platform | git
    # 지금 등록된 판 — 다른 사용자가 검색 · 실행하는 판이다. 없으면 아직 등록 전이다.
    current_version: Mapped[int | None] = mapped_column(Integer)
    # 사람이 내린 것 — 검색에서 빠진다. 이름으로 부른 get · run 은 재현성을 위해 그대로 돌고 경고를 싣는다(12-03 D2).
    # 판의 상태는 그대로 둔다(기록이다).
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deprecated_reason: Mapped[str | None] = mapped_column(Text)
    # 내릴 때 적은 대신 쓸 레시피 이름 — 없으면 null.
    replaced_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    versions: Mapped[list["RecipeVersion"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", passive_deletes=True
    )


class RecipeVersion(Base):
    __tablename__ = "recipe_versions"
    __table_args__ = (UniqueConstraint("recipe_id", "version", name="uq_recipe_versions_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    code_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # {title, question, when_to_use, kinds, needs, inputs:{min_reports,max_reports}, params, tags}
    meta: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="draft", index=True, nullable=False)
    # 정적 검사 · 자기 시험 · 앞 판 시험의 결과 — 왜 draft 인지 여기서 읽는다.
    checks: Mapped[dict | None] = mapped_column(JSONB)
    # 등록 관문을 지날 때의 판정(근거 실행 · 평가) — 등록 전에는 비어 있다.
    gate: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    recipe: Mapped[Recipe] = relationship(back_populates="versions")


class RecipeRun(Base):
    __tablename__ = "recipe_runs"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"))
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    report_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    report_kinds: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="queued", nullable=False)
    # 결과 — 상한(설정)을 넘으면 앞부분만 두고 `result_truncated` 를 켠다. 전체는 산출 파일에 있다.
    result: Mapped[dict | None] = mapped_column(JSONB)
    result_truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    output_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("session_files.id", ondelete="SET NULL")
    )
    error: Mapped[str | None] = mapped_column(Text)
    stdout_tail: Mapped[str | None] = mapped_column(Text)
    elapsed_ms: Mapped[int | None] = mapped_column(Integer)
    # 어느 격리 층이 켜졌나 — {landlock, seccomp, audit, limits}. 커널 층이 없는 박스가 있다.
    sandbox: Mapped[dict | None] = mapped_column(JSONB)
    # 평가 — 돌린 사람이 붙인다. useful 과 글(무엇을 보였나)이 등록 관문의 근거다.
    useful: Mapped[bool | None] = mapped_column(Boolean)
    note: Mapped[str | None] = mapped_column(Text)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)   # 바뀐 것 목록(0032)


# ───────────── 캠페인 — 런 묶음과 그 적재 상태(요청서 DF-01 · 마이그레이션 0021) ─────────────
# 계획 docs/01-plan/features/df-campaign-intake-1120.plan.md


class Campaign(Base):
    __tablename__ = "campaigns"
    # 이름은 만든 사람 안에서 유일 — id 를 잊었으면 목록(GET /campaigns · MCP list_campaigns, q 로 이름 거르기)에서 찾는다. 같은
    # 이름으로 다시 만들면 409 가 그 id 를 함께 돌려준다.
    __table_args__ = (UniqueConstraint("created_by", "name", name="uq_campaigns_owner_name"),)

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    project: Mapped[str | None] = mapped_column(String(64))
    dev_rev: Mapped[str | None] = mapped_column(String(8))
    # 어휘 칸 셋은 온 글 그대로 둔다 — 목록은 요청 쪽 것이고 여기서 검증하지 않는다.
    analysis_method: Mapped[str | None] = mapped_column(String(64))
    analysis_target: Mapped[str | None] = mapped_column(String(64))
    doe_strategy: Mapped[str | None] = mapped_column(String(64))
    drop_height_mm: Mapped[float | None] = mapped_column(Float)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    thickness_axis: Mapped[str | None] = mapped_column(String(1))  # X | Y | Z
    impactor: Mapped[dict | None] = mapped_column(JSONB)  # {mass_g, height_mm, ke_mj}
    # 건강 판정 문턱 — 기본값에서 바꾼 열쇠만(null 이면 기본값 · campaigns/health.py `DEFAULTS`) · DF-03(2026-11-22)
    health_thresholds: Mapped[dict | None] = mapped_column(JSONB)
    required_extractions: Mapped[list | None] = mapped_column(JSONB)   # [{field, parts, states}] — 삭제 허가가 보는 필수 추출(DF-04)
    pair_rule: Mapped[dict | None] = mapped_column(JSONB)   # 설정 쌍 합격 규칙(DF-12) — {metrics: [{metric, group_key, max_diff_pct}], rank_corr_min, max_failed_pairs}
    frame_offset: Mapped[dict | None] = mapped_column(JSONB)   # 결과(d3plot) 틀 → 덱 틀 이동값 {dx, dy, dz, source}(DF-07)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignRun(Base):
    """캠페인의 런 하나 — 목록(매니페스트)으로 먼저 생기고, 리포트가 들어오면 묶인다.

    `ingest_state` 는 **마지막 시도의 결과**(pending · received · skipped · rejected)다. `report_id` ·
    `content_sha256` · `ingested_at` 은 이 런이 **가진 리포트**를 말하고, 뒤의 시도가 거절돼도 남는다.
    """

    __tablename__ = "campaign_runs"
    __table_args__ = (UniqueConstraint("campaign_id", "run_key", name="uq_campaign_runs_key"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    run_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # 리포트(또는 그 세션)가 지워지면 비고, 그 런은 다시 받을 수 있다.
    report_id: Mapped[str | None] = mapped_column(
        ForeignKey("impact_reports.id", ondelete="SET NULL"), index=True
    )
    doe: Mapped[str | None] = mapped_column(String(64))
    pitch: Mapped[float | None] = mapped_column(Float)
    roll: Mapped[float | None] = mapped_column(Float)
    # 가진 리포트 HTML 바이트의 sha256 — 세션에 저장된 리포트 파일의 sha256 과 같은 값.
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    ingest_state: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending", nullable=False)
    reject_reason: Mapped[str | None] = mapped_column(Text)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)   # 바뀐 것 목록(0032)
    # ② 출처 · 유효성(DF-02 · DF-03 · 2026-11-22) — 런 목록이 보낸 그대로 둔다. 판정은 저장하지 않고 읽을 때 캠페인 문턱으로 센다.
    provenance: Mapped[dict | None] = mapped_column(JSONB)          # 래퍼 · 처방 · 설정 sha · SIF · tool_commit …
    config_generation: Mapped[str | None] = mapped_column(String(64))   # 사람이 붙이는 설정 세대 이름표
    superseded_by: Mapped[str | None] = mapped_column(String(128))      # 이 런을 대체한 같은 캠페인 런의 run_key
    health: Mapped[dict | None] = mapped_column(JSONB)              # 정상 종료 · 에너지비 · HG/IE · 추가 질량 · KE · NaN …
    extraction: Mapped[dict | None] = mapped_column(JSONB)          # d3plot 상태 수 · 피크 출처 · 뽑은 장 · 지움(DF-04)
    impacts: Mapped[list | None] = mapped_column(JSONB)             # 충격 구간 [{index, t_start_ms, t_end_ms, ke_frac, peaks}](DF-05 · 06)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ───────────── 캠페인 분석 — 무리 · 기준값 · 파트 짝 · 자리(요청서 DF-05 · 08 · 10 · 11 · 마이그레이션 0025) ─────────────
# 계획 docs/01-plan/features/df-campaign-analysis-1122.plan.md — 판정 · 비 · 격자는 읽을 때 센다


class CampaignPartGroup(Base):
    """부품 무리 — 각도 표 · 피크 표 · 여유가 무리마다 파트 최댓값을 센다(DF-05)."""

    __tablename__ = "campaign_part_groups"
    __table_args__ = (UniqueConstraint("campaign_id", "group_key", name="uq_campaign_part_groups_key"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    group_key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str | None] = mapped_column(String(255))
    part_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    part_key: Mapped[str | None] = mapped_column(String(64))   # 표준 부품 키(PRT-*) — 적어 두는 값


class CriteriaBinding(Base):
    """기준값 하나 — 파트 또는 무리 · 지표 축의 판정 기준(DF-08 · 요청서 D7 의 칸 이름)."""

    __tablename__ = "criteria_bindings"
    __table_args__ = (CheckConstraint("(part_id IS NULL) <> (group_key IS NULL)", name="ck_criteria_bindings_one_target"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True, nullable=False)
    part_id: Mapped[int | None] = mapped_column(Integer)
    group_key: Mapped[str | None] = mapped_column(String(64))
    failure_mode: Mapped[str | None] = mapped_column(String(64))
    metric_axis: Mapped[str] = mapped_column(String(40), nullable=False)
    criterion_value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    source_platform: Mapped[str | None] = mapped_column(String(64))
    source_record_id: Mapped[str | None] = mapped_column(String(128))
    version: Mapped[str | None] = mapped_column(String(64))


class PartMap(Base):
    """파트 짝 표 — 두 모델(리비전) 사이 파트 대응과 짝 근거(DF-11)."""

    __tablename__ = "part_maps"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)   # ULID — map_id
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(255))
    from_model: Mapped[str] = mapped_column(String(255), nullable=False)
    to_model: Mapped[str] = mapped_column(String(255), nullable=False)
    rows: Mapped[list] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CampaignSite(Base):
    """부분충격 자리 하나(DF-10) — 자리 표는 캠페인에 통째로 둔다."""

    __tablename__ = "campaign_sites"
    __table_args__ = (UniqueConstraint("campaign_id", "site_id", name="uq_campaign_sites_key"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    face: Mapped[str | None] = mapped_column(String(8))           # TOP | BOT
    col: Mapped[int | None] = mapped_column(Integer)
    row: Mapped[int | None] = mapped_column(Integer)
    x_mm: Mapped[float | None] = mapped_column(Float)
    y_mm: Mapped[float | None] = mapped_column(Float)
    under_category: Mapped[str | None] = mapped_column(String(64))
    impactor: Mapped[dict | None] = mapped_column(JSONB)          # {mass_g, height_mm, ke_mj}
    run_key: Mapped[str | None] = mapped_column(String(128))      # 그 자리를 친 런(있으면 리포트 피크 · 건강으로 채운다)
    footprint: Mapped[dict | None] = mapped_column(JSONB)         # {measured: bool, …} — 실측이라고 받지 않으면 합성으로 본다


class CampaignSiteMetric(Base):
    """자리 지표 하나 — 부품 · 지표 · 값 · 시각 · 요소 · (받은) 비."""

    __tablename__ = "campaign_site_metrics"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    site_row_id: Mapped[int] = mapped_column(ForeignKey("campaign_sites.id", ondelete="CASCADE"), index=True, nullable=False)
    part: Mapped[str] = mapped_column(String(64), nullable=False)
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    time_ms: Mapped[float | None] = mapped_column(Float)
    elem_id: Mapped[int | None] = mapped_column(BigInteger)
    ratio: Mapped[float | None] = mapped_column(Float)


# ───────────── 보고서용 묶음 — 주소 하나에 판을 쌓는다(요청서 DF-13 · 마이그레이션 0024) ─────────────
# 계획 docs/01-plan/features/df-report-bundles-1122.plan.md


class ReportBundle(Base):
    """묶음의 판 하나 — `bundle_id` 가 주소, `version` 이 판. 숫자는 `report_bundle_items` 에 한 행씩."""

    __tablename__ = "report_bundles"
    __table_args__ = (UniqueConstraint("bundle_id", "version", name="uq_report_bundles_version"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bundle_id: Mapped[str] = mapped_column(String(26), nullable=False)   # ULID
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(255))
    campaign_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    spec: Mapped[dict] = mapped_column(JSONB, nullable=False)        # 표 종류 · 그림 · include_invalid(받은 꼴을 고른 꼴로)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)   # 기준 시각 — 그때까지 받은 리포트만
    basis: Mapped[dict] = mapped_column(JSONB, nullable=False)       # 수치 기준 줄 — 유효 n / 전체 N · 제외 까닭 · 세대 · 단위
    tables: Mapped[list] = mapped_column(JSONB, nullable=False)      # 표마다 열 · 행(행의 숫자 칸은 항목의 item_key 와 같은 값)
    figures: Mapped[list] = mapped_column(JSONB, nullable=False)     # 리포트 매체 인용 — 파일 id · 경로 · 케이스 · sha256
    sources: Mapped[dict] = mapped_column(JSONB, nullable=False)     # 넣은 리포트 · 문턱 이름표 · 파트 짝 표 · 기준값 판
    changes: Mapped[dict | None] = mapped_column(JSONB)              # 앞 판 대비 바뀐 숫자(1 판은 null)
    citation: Mapped[dict] = mapped_column(JSONB, nullable=False)    # C1 공용 인용 꼴
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReportBundleItem(Base):
    """묶음 판의 숫자 하나 — 출처 경로로 리포트 · 케이스 · (파트) · 지표까지 거슬러 간다."""

    __tablename__ = "report_bundle_items"
    __table_args__ = (Index("ix_report_bundle_items_row_key", "bundle_row_id", "item_key"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bundle_row_id: Mapped[int] = mapped_column(ForeignKey("report_bundles.id", ondelete="CASCADE"), nullable=False)
    item_key: Mapped[str] = mapped_column(String(512), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(16))
    source_path: Mapped[str] = mapped_column(String(512), nullable=False)


class AutoRun(Base):
    """자동 파이프라인 실행 하나 — 포털이 낸 전각도 낙하(stcx 잡 → 후처리 예약 → sphere 리포트)를 run_ref 로 묶는다(KR-AP2 · 0028).

    `stage` 는 안의 걸음(stcx · postprocess · done · failed · cancelled)이고, 포털에 내는 다섯 낱말은 `app.modules.auto.drop` 이
    바꾼다. 원천 세션의 덱은 실행 세션(제출 계정 소유)에 복사해 그 안에서 돈다 — 잡 · 리포트의 주인이 한 사람이다.
    """

    __tablename__ = "auto_runs"

    run_ref: Mapped[str] = mapped_column(String(26), primary_key=True)
    idem_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    profile: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[dict] = mapped_column(JSONB, nullable=False)
    inputs: Mapped[list | None] = mapped_column(JSONB)
    source_session_id: Mapped[str | None] = mapped_column(String(26))
    run_session_id: Mapped[str | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"))
    stcx_job_id: Mapped[str | None] = mapped_column(String(26))
    postprocess_job_id: Mapped[str | None] = mapped_column(String(26))
    report_id: Mapped[str | None] = mapped_column(String(26))
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
                                                 nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)   # 바뀐 것 목록(0032)
    # 판정에 쓸 캠페인 — 그 캠페인의 기준값 묶음으로 pass · fail(0033 · 12-03 D3). 없으면 판정은 unknown, 캠페인을 지우면 비운다.
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), index=True)

