# 솔버 내보내기(export_solver) 잡의 플랫폼 쪽 규칙 — 산출 이름 · 종료 코드 3 을 성공으로 읽는 법 · 바이너리가 이 op 을 아는가
"""사용자 결정 12-22 「잡은 성공이고 경고에 「근사 N · 못 옮김 N」 을 싣는다. 종료 코드 3 은 그대로 남는다. 새 상태 낱말을 만들지 않는다.」 — 이 op 의 3 에만이다.

3 이라는 수만 보고 성공으로 읽지 않는다 — 실행기(KOORM_JOB_LAUNCHER)도 제 종료 코드를 낼 수 있다. 바이너리가 이번에 쓴 보고가 스스로
「3 으로 끝났고 파일을 썼다」 고 적었을 때만 성공이다.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.runner import confine
from app.runner.binary import run_kooremapper

OPERATION = "export_solver"
PARTIAL_EXIT = 3
REPORT_FORMAT = "kooremapper.export_solver"
EXTENSIONS = {"abaqus": "inp", "ansys": "cdb", "gmsh": "msh", "openradioss": "k"}      # 바이너리의 기본 이름과 같다(src/commands/export_solver.cpp)


def output_names(model: str, target: str) -> tuple[str, str, str | None]:
    """(파일, 보고, 하중 파일) — 덱 옆에 `<덱>_<대상>.<확장자>` · `<덱>_<대상>_export.json` · ANSYS 만 `<덱>_ansys_loads.inp`(시간 하중 · 초기 속도 ·
    해석 설정이 있는 덱일 때만 선다)."""
    folder, _, base = model.rpartition("/")
    stem = (folder + "/" if folder else "") + (base.rpartition(".")[0] or base) + f"_{target}"
    return f"{stem}.{EXTENSIONS[target]}", f"{stem}_export.json", f"{stem}_loads.inp" if target == "ansys" else None


def partial_warning(work_dir: Path, written: list[str], args: dict) -> str | None:
    """종료 코드 3 으로 끝난 잡의 경고 한 줄 — 이번에 쓴 보고가 「파일을 썼고 3」 이라고 할 때만. 아니면 None(실패로 둔다)."""
    for name in [n for n in written if n == args.get("report")] or [n for n in written if n.endswith(".json")]:
        try:
            doc = json.loads((work_dir / name).read_text(encoding="utf-8"))
            if doc["format"] == REPORT_FORMAT and doc["exit_code"] == PARTIAL_EXIT and doc["output_written"] is True:
                n = doc["summary"]
                return (f"근사 {int(n['approx'])} · 못 옮김 {int(n['dropped'])} — {doc['target']} 파일은 썼지만 뜻이 달라졌거나 빠진 카드가 있습니다. "
                        f"카드마다의 까닭은 {name} 에 있습니다.")
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


@lru_cache(maxsize=4)
def _knows(binary: str, size: int, mtime_ns: int) -> bool:
    with confine.private_tmp() as tmp:
        res = run_kooremapper(["help", OPERATION], cwd=tmp, decks=[], timeout=30)
    if res.timed_out or res.exit_code in (126, 127):           # 띄우지 못했다 — 「모른다」 로 외워 두지 않는다
        raise OSError(res.stderr)
    return res.exit_code == 0


def binary_knows() -> bool:
    """깔린 바이너리가 이 op 을 아나 — 코드는 git 으로, 바이너리는 Drive 로 와서 새 코드 옆에 옛 바이너리가 있을 수 있다."""
    st = settings.kooremapper_bin.stat()
    return _knows(str(settings.kooremapper_bin), st.st_size, st.st_mtime_ns)
