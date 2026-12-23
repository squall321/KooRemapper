from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field, field_serializer

from app.shared.diagnostics import _redact_deep, redact


class JobCreate(BaseModel):
    operation: str
    args: dict = {}
    # 덱이 참조하는 `*INCLUDE` 가 세션에 없어도 강행한다. 기본은 막는 쪽이다 — 덱을 고쳐 쓰는 op 은
    # 인클루드 안을 고치지 않아 성공하지만 산출물에 그 줄이 보존돼, LS-DYNA 에 넣을 때야 깨진 것이 드러난다.
    # 인클루드를 클러스터에 따로 두는 운용을 위해 남겨 둔 탈출구다.
    allow_missing_includes: bool = False
    # 덱이 **정의되지 않은 것을 가리켜도** 강행한다.
    #
    # ⚠ 기본이 **통과**다(2026-09-27 캠페인 결정). 검사 자체는 P1-6 이 돌연변이까지 태워 정확하고
    # 추적 덱 489장 중 40장이 실제로 이 부류지만, 실사용 덱에 몇 장이 걸리는지 아직 안 세어 봤다.
    # 첫날부터 막으면 멀쩡한 운용이 멈추고, 그러면 사람은 게이트를 통째로 끈다 — 그 뒤엔 진짜를
    # 놓친다. 그래서 **경고로 시작한다**: 잡 기록(`warnings`)과 세션 화면에 남기고 막지는 않는다.
    #
    # `false` 로 주면 막는 쪽이 켜진다(단정 등급만, 422). 실사용 숫자를 센 뒤 기본값을 뒤집는 것이
    # 다음 결정이다 — 그때 이 주석과 `docs/requests/deck-contract-checklist.md` 를 같이 고친다.
    allow_dangling_refs: bool = True


class ExportSolverCreate(BaseModel):
    model: str = Field(min_length=1, description="내보낼 덱의 세션 파일 이름")
    target: Literal["abaqus", "ansys", "gmsh", "openradioss"] = Field(description="abaqus(.inp) · ansys(.cdb) · gmsh(.msh) · openradioss(다듬은 .k)")
    strict: bool = Field(False, description="켜면 근사 · 못 옮김이 하나라도 있을 때 파일을 쓰지 않는다")
    allow_missing_includes: bool = Field(False, description="켜면 덱이 쓰는 인클루드가 세션에 없어도 잡을 건다 — 내보내기는 인클루드를 펼치므로 정말 없으면 잡이 그 까닭으로 실패한다")


def external_summary(kind: str | None, ref: dict | None) -> dict | None:
    """외부 잡(stcx · 후처리 예약)의 요약 — 원본 `external_ref` 대신 응답에 싣는다(2026-11-12, 포털 낙하 파이프라인 (a)).

    가이드 §4 · §5-1 이 보라는 두 칸(`cluster_state` · `ontology.state`)과 아래 `images` 만 낸다. 원본에는 결과 폴더 경로 · 레지스트리 id ·
    업로드 id 가 있어 그대로 내보내지 않고, 문자열은 진단 번들과 **같은** `redact`(경로 접기 · 이메일 · 토큰)를 거친다.
    외부 잡이 아니면 None.

    `images` — 7-1 매니페스트가 이미지 출처를 실어 왔을 때만 있다(⑥, 2026-11-24). 반입이 고른 관측
    `{post: {from, node, present, size, sha256, version} | {from: null, node, why}, manifest_node_pre?: {node, …,
    kooremapper_commit}}` — `manifest_node_pre` 는 매니페스트 노드의 배포 상태다(전처리가 쓴 판의 증거가 아니다).

    `task_links` — 7-1 반입 뒤 과제 잇기의 결과(원장 `external_ref.task_links` — 반입 응답 · 업로드 응답의 `task_links` 와 같은 꼴)를
    같은 `redact` 를 거친 사본으로 싣는다(사용자 결정 12-03 — 예전엔 DB 에서만 읽을 수 있었다). 반입한 잡에만 있다.
    """
    if not kind:
        return None
    ref = ref if isinstance(ref, dict) else {}

    def r(v):
        return redact(v) if isinstance(v, str) else v
    onto = ref.get("ontology") if isinstance(ref.get("ontology"), dict) else None
    out = {"kind": kind, "cluster_state": r(ref.get("cluster_state")), "ontology": None}
    if onto is not None:
        out["ontology"] = {"state": r(onto.get("state"))}
        if onto.get("why"):
            out["ontology"]["why"] = r(onto.get("why"))
    manifest = ref.get("manifest") if isinstance(ref.get("manifest"), dict) else {}
    if isinstance(manifest.get("images_observed"), dict):
        out["images"] = _redact_deep(manifest["images_observed"])
    if isinstance(ref.get("task_links"), dict):
        out["task_links"] = _redact_deep(ref["task_links"])
    return out


class JobRead(BaseModel):
    id: str
    session_id: str
    operation: str
    args: dict
    resolved_cmd: dict | None
    status: str
    progress: int | None
    exit_code: int | None
    input_file_ids: list | None
    output_file_ids: list | None
    error_summary: str | None
    warnings: list | None = None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    # 원본은 받아만 두고 내보내지 않는다 — 응답에는 아래 `external` 요약만 간다.
    external_kind: str | None = Field(default=None, exclude=True)
    external_ref: dict | None = Field(default=None, exclude=True)

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def external(self) -> dict | None:
        return external_summary(self.external_kind, self.external_ref)

    @field_serializer("warnings")
    def _warnings_out(self, v):
        """외부 잡의 경고도 `external` 과 같은 `redact` 를 거친다(합친 판 검토 ③, 11-15) — 7-1 은 꾸러미를 못 실은 까닭 ·
        결과 폴더 밖 경로를 경고 글에 넣는다. 한쪽에서만 접히면 같은 까닭이 두 번, 한 번은 날것으로 나간다.
        저장된 행에도 듣도록 쓸 때가 아니라 낼 때 접는다. 로컬 잡의 경고는 그대로 둔다."""
        if not self.external_kind or not isinstance(v, list):
            return v
        return [redact(x) if isinstance(x, str) else x for x in v]
