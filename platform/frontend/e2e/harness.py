# 콘솔 e2e 하니스 — dist 를 짓고, 이 체크아웃의 백엔드를 임시 API(--lifespan off · 빈 포트 · 시험 DB · 임시 저장소)로 띄워 그 dist 를 내게 하고, 꼬리표 사용자 · 작은 워커 · 뒷정리를 백엔드 venv 의 backend_helper 로 부른다
"""dev 서비스(8700 · MCP · 워커)는 건드리지 않는다. DB 주소는 KOORM_E2E_DATABASE_URL 로만 받고 어디에도 찍지 않는다.

환경(모두 선택 — 비면 아래 기본):
  KOORM_E2E_DATABASE_URL   시험 DB(asyncpg DSN) — 없으면 e2e 는 건너뛴다(console-gate.sh 는 없으면 실패한다)
  KOORM_E2E_DIST           이미 지은 dist(없으면 vite build 로 임시 폴더에 짓는다)
  KOORM_E2E_PYTHON         백엔드 venv python(기본: 이 체크아웃 → 주 체크아웃의 platform/backend/.venv)
  KOORM_E2E_KOOREMAPPER_BIN  KooRemapper 바이너리(기본: 이 체크아웃 → 주 체크아웃의 platform/backend/bin)
  KOORM_E2E_ARTIFACTS      실패 캡처 · API 로그를 남길 폴더(기본: 임시 폴더 dynaforge-e2e/<tag>)
"""
from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

FRONT = Path(__file__).resolve().parents[1]
BACKEND = FRONT.parent / "backend"
HELPER = Path(__file__).resolve().parent / "backend_helper.py"


def _main_checkout() -> Path | None:
    """작업 트리면 주 체크아웃(venv · 바이너리 · node_modules 가 거기 있다)."""
    try:
        common = subprocess.run(["git", "-C", str(FRONT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, check=True).stdout.strip()
        return Path(common).parent
    except (OSError, subprocess.CalledProcessError):
        return None


def _first(env: str, rel: str) -> Path:
    if os.environ.get(env):
        return Path(os.environ[env])
    main = _main_checkout()
    for base in (FRONT.parents[1], main):
        if base is not None and (base / rel).exists():
            return base / rel
    raise RuntimeError(f"{rel} 가 없다 — {env} 로 준다")


try:                    # 부모 죽음 신호(prctl PR_SET_PDEATHSIG) — 자식의 preexec 에서는 이미 들인 것만 부른다(fork 뒤 들이기는 잠금에 걸릴 수 있다)
    _LIBC = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
except OSError:         # 리눅스 밖 — 신호 없이 띄운다(뒷정리는 stop 이 한다)
    _LIBC = None
_PR_SET_PDEATHSIG = 1


def die_with_parent(parent: int):
    """Popen preexec — 부모(띄운 이 프로세스의 스레드)가 죽으면 자식이 SIGTERM 을 받게 한다. pytest 가 SIGKILL 로 죽어 뒷정리가 돌지
    못해도 start_new_session 으로 띄운 임시 API · 워커가 고아로 남지 않는다(검토 12-04 — fresh_db 를 멈추면 임시 API 가 남았다). 그
    사이 부모가 이미 죽었으면 바로 끝낸다."""
    def pre() -> None:
        if _LIBC is None:
            return
        _LIBC.prctl(_PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
        if os.getppid() != parent:
            os._exit(1)
    return pre


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def build_dist(out: Path) -> Path:
    """vite build 만(타입 검사는 관문의 tsc 단계가 한다) — 임시 폴더에. base 는 '/'."""
    vite = FRONT / "node_modules" / ".bin" / "vite"
    if not vite.exists():
        raise RuntimeError("platform/frontend/node_modules 가 없다 — pnpm install 뒤에 돌린다")
    env = {k: v for k, v in os.environ.items() if k != "VITE_BASE"}
    r = subprocess.run([str(vite), "build", "--outDir", str(out), "--emptyOutDir", "--logLevel", "error"], cwd=FRONT, env=env,
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not (out / "index.html").is_file():
        raise RuntimeError(f"vite build 실패 rc={r.returncode}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return out


class SecretEnv(dict):
    """자식 프로세스에 넘길 환경 — repr 에 값을 싣지 않는다. `_serve` · `_spawn` 이 실패하면 pytest 추적이 그 인자(env)를 repr 로 찍는데, 호스트
    환경의 다른 비밀(API 키)과 DB 주소가 값째 남았다(검토 D6 · 12-19). 내용은 보통 dict 그대로다."""

    def __repr__(self) -> str:
        return f"<환경 {len(self)}칸 — 값은 싣지 않는다>"

    __str__ = __repr__


@dataclass
class Stack:
    """임시 API 하나 · 작은 워커 하나 · 꼬리표 사용자 셋. start() → 시험 → stop()."""
    # DB 주소(비밀번호 포함)는 repr 에서 뺀다 — 실패한 e2e 의 pytest 추적이 시험 인자(stack)를 repr 로 찍어 주소가 로그에 남았다(12-19 · 사용자 결정)
    db_url: str = field(repr=False)
    root: Path
    artifacts: Path
    tag: str = field(default_factory=lambda: secrets.token_hex(4))
    base_url: str = ""
    users: dict = field(default_factory=dict)
    _extra: dict = field(default_factory=dict)
    _dist: Path | None = None
    _procs: list = field(default_factory=list)
    _logs: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self.python = _first("KOORM_E2E_PYTHON", "platform/backend/.venv/bin/python")
        self.binary = _first("KOORM_E2E_KOOREMAPPER_BIN", "platform/backend/bin/KooRemapper")
        self.storage = self.root / "storage"
        self.storage.mkdir(parents=True, exist_ok=True)
        self.artifacts.mkdir(parents=True, exist_ok=True)

    # ── 환경 ──────────────────────────────────────────────────────────────
    def env(self, dist: Path | None = None) -> "SecretEnv":
        """바깥 KOORM_* 는 버리고 시험에 쓸 것만 — dev 설정(.env 의 런처 · LLM · 허브 · 받기)이 시험에 새지 않게 빈 값으로 덮는다."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("KOORM_") and k not in ("PYTHONPATH", "PYTHONHOME")}
        submit = self.users.get("submit", {}).get("email", "")
        env.update({
            "KOORM_DATABASE_URL": self.db_url, "KOORM_STORAGE_DIR": str(self.storage), "KOORM_KOOREMAPPER_BIN": str(self.binary),
            "KOORM_INSTANCE_LOG_DIR": str(self.root / "logs"), "KOORM_APP_ENV": "development", "KOORM_RATELIMIT_ENABLED": "false",
            "KOORM_JOB_LAUNCHER": "", "KOORM_LLM_BASE_URL": "", "KOORM_LLM_API_KEY": "", "KOORM_DATAHUB_URL": "",
            "KOORM_SP_CORE_URL": "", "KOORM_SP_CORE_TOKEN": "", "KOORM_ONTOLOGY": "", "KOORM_HEAX_GATEWAY_SECRET": "",
            "KOORM_KOOSLURM_SSO_SECRET": "", "KOORM_AUTO_SERVICE_EMAILS": "", "KOORM_PUBLIC_BASE": "", "KOORM_MCP_PUBLIC_URL": "",
            # 자동 파이프라인 — 제출 계정 · stcx 설정이 「있는」 박스(닿지 않는 주소 · 시험이 잡 상태를 바꾼다)
            "KOORM_AUTO_SUBMIT_EMAIL": submit, "KOORM_AUTO_DROP_INFRA_READY": "true", "KOORM_GATEWAY_PAT": "kr_e2e_not_a_token",
            "KOORM_STCX_BACKEND_URL": "http://stcx.e2e.invalid", "KOORM_STCX_WORK_ROOT": "/e2e", "KOORM_STCX_LSTC_IP": "192.0.2.1",
            "KOORM_E2E_BACKEND": str(BACKEND), "PYTHONDONTWRITEBYTECODE": "1",
            # 레시피 등록이 내보내는 자리 — 데이터 뿌리(/data/svc/kooremapper/recipes)에 쓰지 않게 임시 폴더로
            "KOORM_RECIPE_EXPORT_DIR": str(self.root / "recipes"),
        })
        if dist is not None:
            env["KOORM_SERVE_FRONTEND_DIST"] = str(dist)
        return SecretEnv(env)

    def helper(self, *args: str, timeout: float = 300) -> str:
        r = subprocess.run([str(self.python), "-B", str(HELPER), *args], cwd=BACKEND, env=self.env(), capture_output=True,
                           text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(f"backend_helper {args[0]} 실패 rc={r.returncode}\n{r.stderr[-3000:]}")
        return r.stdout

    def _spawn(self, name: str, argv: list[str], env: dict[str, str]) -> subprocess.Popen:
        env = SecretEnv(env)                         # 이 틀의 env 도 가린다 — 추적은 지금 값을 찍는다(검토 D2 · 부른 쪽이 dict 를 줘도)
        log = open(self.artifacts / f"{name}.log", "wb")
        self._logs.append(log)
        p = subprocess.Popen(argv, cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                             preexec_fn=die_with_parent(os.getpid()))
        self._procs.append(p)
        return p

    # ── 띄우기 · 내리기 ───────────────────────────────────────────────────
    def _serve(self, name: str, env: dict[str, str]) -> str:
        """임시 API 하나를 빈 포트에 띄우고 health · dist 를 본 뒤 그 주소를 돌려준다."""
        env = SecretEnv(env)                         # 검토 D2 — extra_api 가 {**env} 로 푼 dict 를 넘겨 호스트 환경 앞머리가 추적에 찍혔다
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        api = self._spawn(name, [str(self.python), "-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port),
                                 "--lifespan", "off", "--no-access-log"], env)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if api.poll() is not None:
                raise RuntimeError(f"임시 API 가 떴다가 죽었다 rc={api.returncode} — {self.artifacts / (name + '.log')}")
            try:
                with urllib.request.urlopen(f"{base}/api/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.3)
        else:
            raise RuntimeError("임시 API 가 90초 안에 뜨지 않았다")
        with urllib.request.urlopen(f"{base}/", timeout=5) as r:
            if b'id="root"' not in r.read():
                raise RuntimeError("임시 API 가 dist 를 내지 않는다(KOORM_SERVE_FRONTEND_DIST)")
        return base

    def extra_api(self, name: str, overrides: dict[str, str]) -> str:
        """같은 시험 DB · 저장소 · dist 로 설정만 바꾼 임시 API 를 하나 더 — 기능 스위치가 다른 화면을 잰다(예 과제 · 개정 KOORM_ONTOLOGY=1).
        한 번 띄운 이름은 다시 쓴다. stop() 이 함께 내린다."""
        if name not in self._extra:
            self._extra[name] = self._serve(name, SecretEnv({**self.env(self._dist), **overrides}))
        return self._extra[name]

    def start(self, dist: Path) -> None:
        self._dist = dist
        secret = self.root / "users.json"
        self.helper("seed", self.tag, str(secret))
        self.users = json.loads(secret.read_text(encoding="utf-8"))["users"]
        secret.unlink()
        self._spawn("worker", [str(self.python), "-B", str(HELPER), "worker", self.tag], self.env())
        self.base_url = self._serve("api", self.env(dist))

    def stop(self) -> dict:
        for p in self._procs:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        for p in self._procs:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait(timeout=5)
        for f in self._logs:
            f.close()
        left = {}
        if self.users:
            self.helper("cleanup", self.tag)
            left = json.loads(self.helper("count", self.tag).strip().splitlines()[-1])
        return left

    # ── 시험이 쓰는 것 ─────────────────────────────────────────────────────
    def token(self, role: str) -> str:
        return self.users[role]["token"]

    def rest(self, role: str, method: str, path: str, *, json_body=None, files: dict[str, tuple[str, bytes]] | None = None) -> dict:
        """시험 자료 심기에만 — REST 를 바로 부른다(화면 동작은 브라우저로만 잰다)."""
        headers = {"Authorization": f"Bearer {self.token(role)}"}
        data = None
        if files:
            boundary = secrets.token_hex(12)
            parts = []
            for field_name, (fname, body) in files.items():
                parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"; filename="{fname}"\r\n'
                              f"Content-Type: application/octet-stream\r\n\r\n").encode() + body + b"\r\n")
            data = b"".join(parts) + f"--{boundary}--\r\n".encode()
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif json_body is not None:
            data = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self.base_url}/api/v1{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{method} {path} → {e.code} {e.read()[:500]!r}") from None

    def seed_cae(self, session_id: str, project: str) -> str:
        """그 세션에 해석 온톨로지 꾸러미를 실은 리포트 하나(backend_helper seed-cae) → 리포트 id."""
        return json.loads(self.helper("seed-cae", session_id, project).strip().splitlines()[-1])["report_id"]

    def new_session(self, role: str, name: str, decks: tuple[Path, ...] = (), visibility: str = "department") -> str:
        sid = self.rest(role, "POST", "/sessions", json_body={"name": name, "visibility": visibility})["data"]["id"]
        for d in decks:
            self.rest(role, "POST", f"/sessions/{sid}/files", files={"files": (d.name, d.read_bytes())})
        return sid


def make_stack() -> tuple[Stack, Path | None]:
    """환경에서 Stack 을 짓는다(띄우지 않는다). 임시 폴더는 stop 뒤 지운다."""
    url = os.environ["KOORM_E2E_DATABASE_URL"]
    root = Path(tempfile.mkdtemp(prefix="dynaforge-e2e-"))
    tag = secrets.token_hex(4)
    art = Path(os.environ.get("KOORM_E2E_ARTIFACTS") or (Path(tempfile.gettempdir()) / "dynaforge-e2e" / tag))
    return Stack(db_url=url, root=root, artifacts=art, tag=tag), (Path(os.environ["KOORM_E2E_DIST"]) if os.environ.get("KOORM_E2E_DIST") else None)


def remove_root(stack: Stack) -> None:
    shutil.rmtree(stack.root, ignore_errors=True)
