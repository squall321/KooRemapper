# nginx 업로드 상한이 이월 파생 묶음 상한보다 조금 크다 — 넘치는 묶음은 nginx 가 아니라 앱의 413 목록으로 거절된다(사용자 결정 12-19)
"""사용자 결정 12-19 원문 「nginx client_max_body_size 를 앱 상한보다 조금 큰 2200m 으로 올려 이번 판 nginx.sif 에 굽는다 — 넘치는 묶음은 우리
413 목록으로 거절된다.」 앞 판은 1g 라 파생 묶음(파일마다 512 MB · 합 2 GB — POST /sessions/{id}/derive)이 1 GB 를 넘으면 nginx 가 HTML 413 으로
끊어 넘은 파일 목록이 사라졌다. nginx.conf 는 SIF 에 구워진다(메모리 — 굽기는 주 세션).
"""
import re
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[2]
NGINX = PLATFORM / "infra" / "nginx" / "nginx.conf"
_UNIT = {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}


def _sizes() -> list[int]:
    text = re.sub(r"#[^\n]*", "", NGINX.read_text(encoding="utf-8"))
    return [int(n) * _UNIT[u.lower()] for n, u in re.findall(r"client_max_body_size\s+(\d+)([kKmMgG]?)\s*;", text)]


def test_the_nginx_body_limit_is_2200m_and_set_once():
    assert _sizes() == [2200 * 1024 ** 2], _sizes()


def test_the_nginx_limit_lets_the_largest_derive_bundle_reach_the_api():
    from app.config import settings
    from app.modules.sessions import derive as D
    limit = _sizes()[0]
    # 묶음 합 상한(2 GiB)과 multipart 머리 몫(64 MiB)을 넘어야 앱이 413 목록을 낸다 — 파일 하나 상한도 물론
    assert limit >= D.BUNDLE_MAX_BYTES + 64 * 1024 ** 2, (limit, D.BUNDLE_MAX_BYTES)
    assert limit > settings.max_upload_mb * 1024 ** 2
    # 「조금 큰」 — 앱 상한을 크게 넘겨 열어 두지 않는다(DoS 받침)
    assert limit <= D.BUNDLE_MAX_BYTES + 256 * 1024 ** 2
