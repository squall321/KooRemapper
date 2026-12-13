# CAD 3D 뷰어가 그림(텍스처) 든 glb 를 열 때 glb 안 그림을 blob 주소로 읽는다 — 콘솔 CSP connect-src 'self' blob: 가 그 읽기를 막지 않는다(사용자 결정 12-12 Q1)
"""왜 이 시험이 있나 (2026-12-12, 10차 forks Q1 · 사용자 결정 「connect-src 'self' blob: 로 건다 — blob: 은 브라우저 안 주소라 바깥으로 보내는 길은
'self' 와 같이 막히고, 그림 든 GLB 의 텍스처도 산다.」).

three.js GLTFLoader 는 크롬에서 glb 안 그림을 URL.createObjectURL 로 blob 주소를 만들어 ImageBitmapLoader 의 fetch 로 읽는다(GLTFLoader.js ·
ImageBitmapLoader.js). 콘솔 문서의 CSP connect-src 가 'self' 뿐이면 그 fetch 가 막혀 텍스처가 빠진다 — 로더는 「Couldn't load texture」 를 찍고
null 로 넘겨 모델은 그려지므로 화면만 봐서는 모른다. 실물 StepForge glb 에는 그림이 없어(/data 278 개 — 12-12) 이 시험이 그림 넣은 작은 glb 를
지어 합성 fe_cad 묶음으로 붙인다(받는 쪽 검사 cad_bundle.check 를 지난다). 뷰어는 재질을 회색으로 갈아 끼우므로 그림이 화면에 보이지는 않는다 —
그래서 그림 읽기(fetch(blob:))가 됐는지 · 로더 오류가 없는지 · connect-src 위반이 없는지를 잰다.
"""
import hashlib
import io
import json
import struct
import zipfile
import zlib

import pytest
from playwright.sync_api import expect

from conftest import SPHERE_REPORTS

KEY = hashlib.sha256(b"e2e-cad-viewer-texture").hexdigest()
GLB = "e2e_texture.step.glb"

# 문서가 뜨기 전에 심는다 — blob: 주소 fetch 의 결과와 CSP 사건을 콘솔 글로 적는다(시험 장치 · 제품 코드는 그대로)
WATCH = """(() => {
  const of = window.fetch;
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    const p = of.apply(this, arguments);
    if (url.startsWith('blob:')) p.then((r) => console.log('E2E-BLOBFETCH ok ' + r.status), (e) => console.log('E2E-BLOBFETCH fail ' + e.name));
    return p;
  };
  document.addEventListener('securitypolicyviolation', (e) => console.log('E2E-CSPV ' + e.effectiveDirective + ':' + e.disposition + ':' + String(e.blockedURI).slice(0, 40)));
})()"""


def _png(w: int = 2, h: int = 2, rgba: tuple[int, int, int, int] = (255, 0, 255, 255)) -> bytes:
    """작은 RGBA PNG(분홍)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _glb_with_texture() -> bytes:
    """삼각형 하나(정점 3 · m 단위) + 그 재질의 baseColorTexture 가 glb 안 그림(bufferView · image/png)인 glTF 2 바이너리."""
    pos = struct.pack("<9f", 0.0, 0.0, 0.0, 0.01, 0.0, 0.0, 0.0, 0.01, 0.0)
    uv = struct.pack("<6f", 0.0, 0.0, 1.0, 0.0, 0.0, 1.0)
    png = _png()
    binary = pos + uv + png
    binary += b"\0" * (-len(binary) % 4)
    doc = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
        "textures": [{"source": 0}], "images": [{"bufferView": 2, "mimeType": "image/png"}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(pos)},
                        {"buffer": 0, "byteOffset": len(pos), "byteLength": len(uv)},
                        {"buffer": 0, "byteOffset": len(pos) + len(uv), "byteLength": len(png)}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [0.01, 0.01, 0]},
                      {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC2"}],
    }
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    total = 12 + 8 + len(js) + 8 + len(binary)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<II", len(js), 0x4E4F534A) + js
            + struct.pack("<II", len(binary), 0x004E4942) + binary)


def _bundle_zip(pid: int) -> bytes:
    """합성 fe_cad 묶음 zip — 파트 하나(pid · glb 노드 0 · 정점 3 = 가중치 행 3). 꼴은 StepForge 계약(app/reports/cad_bundle.py)."""
    rows = 3
    binary = bytearray()

    def put(data: bytes, count: int, dtype: str) -> dict:
        off = len(binary)
        binary.extend(data)
        binary.extend(b"\0" * (-len(binary) % 8))
        return {"offset": off, "count": count, "dtype": dtype}

    arrays = {"row_ptr": put(struct.pack(f"<{rows + 1}I", *range(0, 3 * rows + 1, 3)), rows + 1, "uint32"),
              "col": put(struct.pack(f"<{3 * rows}I", *range(1, 3 * rows + 1)), 3 * rows, "uint32"),
              "w": put(struct.pack(f"<{3 * rows}f", *([0.2, 0.3, 0.5] * rows)), 3 * rows, "float32"),
              "dist": put(struct.pack(f"<{rows}f", *([0.0] * rows)), rows, "float32")}
    binary = bytes(binary)
    part_key = f"/e2e/P{pid}"
    weights = {"format": "stepforge.fe_cad_weights", "version": 1, "key": KEY, "byte_order": "little", "align_bytes": 8,
               "nnz_per_row": 3, "units": {"glb": "m", "deck": "mm", "weights_dist": "mm"},
               "bin": {"file": "weights.bin", "bytes": len(binary), "sha256": hashlib.sha256(binary).hexdigest()},
               "parts": [{"part_key": part_key, "pid": pid,
                          "glb": {"file": GLB, "node": 0, "mesh": 0, "primitives": [{"primitive": 0, "vertices": rows}], "vertices": rows},
                          "rows": rows, "nnz": 3 * rows, "arrays": arrays, "dist_mm": {"max": 0.0}}],
               "unmapped": []}
    parts = {"format": "stepforge.fe_cad_parts", "version": 1, "key": KEY,
             "parts": [{"part_key": part_key, "name": f"E2E 그림 파트 {pid}", "pid": pid, "color": None}]}
    pairs = {"format": "stepforge.fe_cad_pairs", "version": 1, "key": KEY, "deck": {"file": "e2e.k", "sha256": "0" * 64},
             "cad_project": {"id": "e2e", "name": "e2e 그림 glb", "facet_body": True}, "pairs": [{"pid": pid, "part_key": part_key}]}
    files = {GLB: _glb_with_texture(), "weights.bin": binary, "weights.json": json.dumps(weights).encode(),
             "parts.json": json.dumps(parts).encode(), "pairs.json": json.dumps(pairs).encode()}
    manifest = {"format": "stepforge.fe_cad_manifest", "version": 1, "key": KEY,
                "variants": {"view": {"glb": [GLB], "weights": "weights.json", "key": KEY}},
                "files": [{"file": n, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for n, b in files.items()]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_cad_viewer_reads_the_glb_texture_through_a_blob_url(open_as, stack):
    base = SPHERE_REPORTS[1]                       # 구면 표본 — 각도 표를 눌러 고른 뒤 「형상 보기」 로 뷰어를 연다
    if not base.is_file():
        pytest.skip(f"낙하 리포트 표본이 없다 — {base}")
    sid = stack.new_session("me", f"E2E 형상 그림 {stack.tag}")
    rid = stack.rest("me", "POST", f"/sessions/{sid}/reports", files={"file": ("e2e_cad_texture_report.html", base.read_bytes())})["data"]["id"]
    try:
        detail = stack.rest("me", "GET", f"/reports/{rid}")["data"]
        pids = [int(p["part_id"]) for p in detail.get("parts") or [] if isinstance(p, dict) and str(p.get("part_id", "")).isdigit()]
        assert pids, detail.get("parts")
        got = stack.rest("me", "POST", f"/reports/{rid}/cad", files={"file": ("fe_cad.zip", _bundle_zip(pids[0]))})["data"]
        assert got["n_parts"] == 1 and got["warnings"] == [] and not got["already"], got

        page = open_as("me")
        logs: list[str] = []
        page.on("console", lambda m: logs.append(m.text))
        page.add_init_script(WATCH)
        page.goto(f"/reports/{rid}")
        angles = page.locator("table").filter(has=page.get_by_role("columnheader", name="경도 / 위도"))
        angles.locator("tbody tr").first.click()                 # 각도를 고르면 「형상 보기」 가 생긴다
        page.get_by_role("button", name="형상 보기").click()
        expect(page.get_by_text("glb 받는 중…")).to_have_count(0, timeout=60_000)
        expect(page.get_by_text("glb 를 열지 못했습니다")).to_have_count(0)
        expect(page.get_by_text("받는 쪽 검사 통과")).to_be_visible()
        for _ in range(50):                                      # 그림 읽기는 glb 를 푸는 동안 — 결과 글이 올 때까지(5 초)
            if any(t.startswith("E2E-BLOBFETCH") for t in logs):
                break
            page.wait_for_timeout(100)
        blob = [t for t in logs if t.startswith("E2E-BLOBFETCH")]
        assert blob and all(t == "E2E-BLOBFETCH ok 200" for t in blob), (blob, logs[-20:])
        assert not any("Couldn't load texture" in t for t in logs), logs[-20:]
        assert not any(t.startswith("E2E-CSPV connect-src") for t in logs), [t for t in logs if t.startswith("E2E-CSPV")]
    finally:
        stack.rest("me", "DELETE", f"/sessions/{sid}")
