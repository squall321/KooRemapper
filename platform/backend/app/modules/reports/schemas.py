# 리포트 인제스트/조회 API의 Pydantic 응답 스키마.
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, computed_field

from app.config import settings
from app.reports.headline import stress_unit


def _images_used(reservation) -> dict | None:
    """런마다 실제로 쓴 SIF — 7-1 반입이 런 폴더의 provenance.json 을 읽어 예약 원장에 둔 `images_used`
    (`{sif: {kmm · lsdyna · post: [{version, sha256, n_runs}]}, runs: {listed, read}}`). 못 읽었거나 예약 리포트가 아니면 None.
    목록 행(find_reports)과 리포트 하나(get_report)가 이 하나로 같은 값을 낸다."""
    got = reservation.get("images_used") if isinstance(reservation, dict) else None
    return got if isinstance(got, dict) else None


class ReportRead(BaseModel):
    id: str
    session_id: str
    kind: str
    label: str | None
    focus: str | None = None             # 초점 라벨(camera-detail 등)
    source_file_id: int | None
    source_kfile_id: int | None = None   # 원본 K파일(1 K : N 리포트)
    scenario_file_id: int | None = None  # 원본 scenario.json
    scenario: dict | None = None         # 시뮬 조건 요약
    scenario_type: str | None = None     # 방향 조건 종류(cuboid_geometry 등)
    eng_meta: dict | None = None         # 과제/rev 수동 메타
    external_job_key: str | None = None  # 후처리 예약이 반입한 리포트의 잡 키(stcx:<slurm id>)
    reservation: dict | None = None      # 예약 원장 — 잡 이름 · sim_type · 해석 조건(7-5)
    renders: list | None = None          # 렌더 기록(C-11) — 성공 · 실패 모두, 그림은 media 에
    cad: dict | None = None              # 붙인 CAD 형상 묶음(StepForge fe_cad) — 열쇠 · 덱 · 파트 · 파일 id
    ontology: dict | None = None         # 해석 온톨로지 적재 요약(어휘 판 · 건수 · 경고) — 행은 GET /reports/{id}/ontology
    doe_strategy: str | None = None      # 방향 컨셉(cuboid_26 등)
    drop_height: float | None = None
    worst_stress: float | None = None
    worst_g: float | None = None
    max_severity: str | None = None
    generator: str | None
    generator_version: str | None
    project_name: str | None
    doe_strategy: str | None
    test_dir: str | None
    sim_params: dict | None
    parts: list | None
    findings: list | None
    summary: dict | None
    n_cases: int
    created_at: datetime

    model_config = {"from_attributes": True}

    # 응력 값(worst_stress · summary · parts_metrics)의 단위 — 리포트의 단위계를 따른다. Pa 면 SI 라 변위도 m 다
    @computed_field  # type: ignore[prop-decorator]
    @property
    def stress_unit(self) -> str:
        return stress_unit(self.summary, self.sim_params)

    # 이 응답을 낸 서버의 환경 — dev · prod · unknown(2026-11-17 · 결정 문서 D5). 리포트를 인용하는 쪽(리스크 앱 등)이
    # 어느 환경의 report_id 인지 응답마다 안다
    @computed_field  # type: ignore[prop-decorator]
    @property
    def environment(self) -> str:
        return settings.environment

    # 런마다 실제로 쓴 SIF(D20) — 목록 행과 같은 칸 · 같은 값
    @computed_field  # type: ignore[prop-decorator]
    @property
    def images_used(self) -> dict | None:
        return _images_used(self.reservation)


class ReportListItem(BaseModel):
    id: str
    kind: str
    label: str | None
    focus: str | None = None
    project_name: str | None
    doe_strategy: str | None = None
    scenario_type: str | None = None
    drop_height: float | None = None
    worst_stress: float | None = None
    max_severity: str | None = None
    source_kfile_id: int | None = None
    eng_meta: dict | None = None
    n_cases: int
    created_at: datetime
    reservation: dict | None = Field(default=None, exclude=True)   # images_used 를 꺼내려고만 읽는다 — 행에 원장 전체를 싣지 않는다
    summary: dict | None = Field(default=None, exclude=True)       # 응력 단위를 꺼내려고만 읽는다
    sim_params: dict | None = Field(default=None, exclude=True)

    model_config = {"from_attributes": True}

    # worst_stress 의 단위(MPa · GPa · Pa) — 리포트의 단위계를 따른다
    @computed_field  # type: ignore[prop-decorator]
    @property
    def stress_unit(self) -> str:
        return stress_unit(self.summary, self.sim_params)

    # 이 응답을 낸 서버의 환경 — dev · prod · unknown(2026-11-17 · 결정 문서 D5). 리포트를 인용하는 쪽(리스크 앱 등)이
    # 어느 환경의 report_id 인지 응답마다 안다
    @computed_field  # type: ignore[prop-decorator]
    @property
    def environment(self) -> str:
        return settings.environment

    # 런마다 실제로 쓴 SIF(D20) — get_report 와 같은 칸 · 같은 값. 없으면 null
    @computed_field  # type: ignore[prop-decorator]
    @property
    def images_used(self) -> dict | None:
        return _images_used(self.reservation)


class CaseRead(BaseModel):
    id: int
    report_id: str
    case_key: str
    identity: dict | None
    num_states: int | None
    success: bool | None
    parts_metrics: dict | None
    max_stress: float | None
    max_g: float | None
    max_disp: float | None
    min_safety_factor: float | None

    model_config = {"from_attributes": True}
