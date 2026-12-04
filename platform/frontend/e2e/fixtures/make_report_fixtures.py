# 콘솔 e2e 의 낙하 리포트 표본을 생성기 리포트에서 작게 줄여 만든다 — 각도 몇 개만 남기고 시계열을 성기게(피크 스칼라 · 단위계 · 핫스팟은 그대로), 보기 코드(HTML 틀)는 그대로
"""사용자 결정 12-04 「작게 줄인 표본을 리포에」 — 관문이 /data 가 없는 박스에서도 돈다.

  python3 -I make_report_fixtures.py [--test001 <Test_001_report.html>] [--hotspot <sphere_hotspot_v1018/report.html>]

원본(기본 자리는 백엔드 시험과 같다)
  Test_001   /data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html — 각도 26 · 단위계 없음
  hotspot    /data/koopark/report_fixtures/sphere_hotspot_v1018/report.html — 각도 1 · 단위계 ton-mm-s · 핫스팟 군집

줄이는 법(같은 원본이면 같은 바이트)
  - `const REPORT_DATA = {…}` 만 고친다 — 앞뒤 HTML(보기 코드)은 한 글자도 바꾸지 않는다.
  - 각도(results) — Test_001 은 셋(가장 큰 파트 응력의 각도 · 첫 각도 · 끝 각도), hotspot 은 있는 하나.
  - 시계열 — `t` 와 같은 길이의 배열이 든 객체(stress_ts · g_ts …)는 STEP 칸마다 하나 + 끝 칸. 피크 스칼라(peak_stress 등) ·
    unit_system · hotspot · device_mesh · energy_flows · contact_profile 은 그대로다(판정 · 핫스팟 · 하중경로가 원본과 같은 값).
  - JSON 은 빈칸 없이 다시 쓴다. 머리(<!DOCTYPE html> 다음 줄)에 출처 주석 — 원본 이름 · sha256 앞 16 자 · 남긴 각도 · STEP.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEP = 3
MARK = "const REPORT_DATA = "
SOURCES = {
    "test001": (Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html"), "e2e_sphere_test001.html"),
    "hotspot": (Path("/data/koopark/report_fixtures/sphere_hotspot_v1018/report.html"), "e2e_sphere_hotspot.html"),
}


def _thin(o):
    """`t` 와 같은 길이의 배열을 가진 객체는 STEP 칸마다 + 끝 칸만 — 나머지는 그대로 내려간다."""
    if isinstance(o, dict):
        t = o.get("t")
        if isinstance(t, list) and len(t) > STEP and all(len(v) == len(t) for v in o.values() if isinstance(v, list)):
            keep = sorted(set(range(0, len(t), STEP)) | {len(t) - 1})
            return {k: ([v[i] for i in keep] if isinstance(v, list) else v) for k, v in o.items()}
        return {k: _thin(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_thin(v) for v in o]
    return o


def _worst(r: dict) -> float:
    vals = [p.get("peak_stress") for p in (r.get("parts") or {}).values() if isinstance(p, dict)]
    return max((v for v in vals if isinstance(v, (int, float))), default=float("-inf"))


def _pick(results: list[dict], n: int) -> list[int]:
    """가장 큰 파트 응력의 각도 · 첫 각도 · 끝 각도(겹치면 그다음 차례) — 원래 차례대로."""
    if len(results) <= n:
        return list(range(len(results)))
    worst = max(range(len(results)), key=lambda i: (_worst(results[i]), -i))
    want = [worst, 0, len(results) - 1] + list(range(1, len(results)))
    picked: list[int] = []
    for i in want:
        if i not in picked:
            picked.append(i)
        if len(picked) == n:
            break
    return sorted(picked)


def trim(src: Path, out: Path, angles: int) -> dict:
    raw = src.read_bytes()
    html = raw.decode("utf-8")
    at = html.index(MARK)
    brace = html.index("{", at)
    data, end = json.JSONDecoder().raw_decode(html, brace)
    results = data.get("results") or []
    keep = _pick(results, angles)
    data["results"] = [results[i] for i in keep]
    data = _thin(data)
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    note = (f"<!-- DynaForge 콘솔 e2e 줄인 표본 — 원본 {src.name} sha256 {hashlib.sha256(raw).hexdigest()[:16]} · "
            f"각도 {len(keep)}/{len(results)}(차례 {', '.join(map(str, keep))}) · 시계열 {STEP} 칸마다 · "
            f"platform/frontend/e2e/fixtures/make_report_fixtures.py -->\n")
    head = html[:brace]
    first = head.find("\n") + 1 if head.lstrip().lower().startswith("<!doctype") else 0
    text = head[:first] + note + head[first:] + body + html[end:]
    out.write_text(text, encoding="utf-8")
    return {"out": out.name, "bytes": len(text.encode("utf-8")), "angles": f"{len(keep)}/{len(results)}",
            "unit_system": (data.get("unit_system") or {}).get("id")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--test001", type=Path, default=SOURCES["test001"][0])
    ap.add_argument("--hotspot", type=Path, default=SOURCES["hotspot"][0])
    a = ap.parse_args()
    print(trim(a.test001, HERE / SOURCES["test001"][1], angles=3))
    print(trim(a.hotspot, HERE / SOURCES["hotspot"][1], angles=3))


if __name__ == "__main__":
    main()
