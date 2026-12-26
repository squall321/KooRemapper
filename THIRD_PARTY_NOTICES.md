# 제3자 구성 요소 고지 (THIRD_PARTY_NOTICES)

이 리포와 그 배포물(Google Drive 게시판 · Apptainer SIF)에 든 제3자 구성 요소, 그 라이선스 표기, 라이선스 원문이 있는 자리를 적는다.
적은 것은 원문의 표기와 이 리포 · 이미지에서 읽은 사실이다(2026-12-04 · 사용자 결정 「고지 파일을 넣는다」). 각 구성 요소의 조건은 그
라이선스 원문에 있다.

- **이 리포의 코드** — KooRemapper 와 플랫폼(이 리포의 C++ · 파이썬 · 화면 소스) — MIT License — 원문 `LICENSE`(Copyright (c) 2026 squall321 · README 의 「라이선스」 절).
- **AGPL 소스 제공 방법** — TetGen(아래 1)이 든 바이너리의 소스는 공개 리포 https://github.com/squall321/KooRemapper 에 있고, TetGen 은 그
  리포의 `third_party/tetgen/` 에 원본 그대로 들어 있다(TetGen 원본 — http://www.tetgen.org · TetGen README 가 적은 주소). 받은 배포물에 맞는
  커밋은 Drive 게시판의 같은 판(`dist-<시각>/`)에 실린 `BUILD_INFO.txt` 의 `commit` 줄이다(`remote` 줄이 그 리포 주소 · 운영 플랫폼에서는
  `/api/health` 의 `revision`). `cli.sif` 는 커밋을 안에 싣지 않는다 — 같은 판의 `BUILD_INFO.txt` 를 본다(게시는 `cli.sif` 안의 바이너리가
  그 판의 바이너리와 같을 때만 올린다).

## 1. KooRemapper 바이너리에 컴파일되어 든 것

| 구성 요소 | 판 | 라이선스 표기(원문) | 저작권 표기 | 리포 자리 · 라이선스 원문 |
|---|---|---|---|---|
| TetGen | 1.6.0 (2020-08-31) | 「TetGen is distributed under a dual licensing scheme」 — GNU Affero General Public License v3(또는 그 뒤 판) · 상용 라이선스(WIAS) | Copyright (C) 2002--2020 Hang Si, Weierstrass Institute for Applied Analysis and Stochastics(WIAS) | `third_party/tetgen/` · 원문 `third_party/tetgen/LICENSE` |
| Robust geometric predicates(predicates.c) | 1996-05-18 | 「Placed in the public domain by Jonathan Richard Shewchuk」 | Jonathan Richard Shewchuk(Carnegie Mellon University) | `third_party/tetgen/predicates.cxx` · 원문 머리 `licenses/predicates-public-domain.txt` |

- TetGen 의 `tetgen.h` 머리에는 「It may be copied, modified, and redistributed for non-commercial use. Please consult the file LICENSE for the
  detailed copyright notices.」 라고 적혀 있다(LICENSE 원문은 위 표의 이중 라이선스다).
- 든 빌드 — 빌드 플래그 `KOOREMAPPER_BUILD_TETGEN=ON` 인 빌드. 배포 리눅스 바이너리(호환 빌드 `scripts/build_linux_compat.sh` — 2026-12-04 부터
  켠다)가 그렇다 — `platform/backend/bin/KooRemapper` → Drive `koorm-bin.tar.gz` · `cli.sif` 의 `/opt/kooremapper/bin/KooRemapper`.
  개발용 호스트 빌드(기본 OFF)와 리포의 `dist/KooRemapper.exe`(Windows)에는 들지 않았다(바이너리에 TetGen 글이 없다).

## 2. 바이너리와 함께 싣는 실행 파일

| 구성 요소 | 판 | 라이선스 표기(원문) | 저작권 표기 | 라이선스 원문 |
|---|---|---|---|---|
| Gmsh(`gmsh` 실행 파일 — meshfix 가 부른다) | 4.14.1 (gmsh.info 의 Linux64 빌드, 2025-09-02) | 「GNU General Public License (GPL), Version 2 or later, with the following exception」(Netgen · METIS · OpenCASCADE · ParaView 와 묶는 예외) | Gmsh is copyright (C) 1997-2025 Christophe Geuzaine and Jean-Francois Remacle | `licenses/gmsh-4.14.1-LICENSE.txt` · 기여 · 든 코드 `licenses/gmsh-4.14.1-CREDITS.txt` |

- 원문은 Gmsh 소스의 태그 `gmsh_4_14_1`(https://gitlab.onelab.info/gmsh/gmsh)의 `LICENSE.txt` · `CREDITS.txt` 를 그대로 옮겼다. 소스는 그 리포에 있다.
- `gmsh -info` 의 빌드 판: OpenCASCADE 7.8.1 · PETSc 3.14.4 · FLTK 1.3.11 · MED 4.1.0 외(빌드 옵션 줄 — ALGLIB · ANN · Bamg · Blossom · Cgns · Eigen ·
  Gmm · Hxt · Jpeg · Kbipack · MathEx · Metis · Mmg · Netgen · Png · TetGen/BR · TinyXML2 · Voro++ · Zlib · tinyobjloader …). 그 코드들의 표기는
  `CREDITS.txt` 에 있는 만큼이다.
- 리포에는 없다(`dist/gmsh/gmsh` 는 추적하지 않고 빌드 박스에 둔다). 실리는 곳: Drive `koorm-bin.tar.gz` 의 `bin/gmsh/gmsh.exe` · `cli.sif` 의
  `/opt/kooremapper/bin/gmsh/gmsh`.

## 3. 화면 묶음(Drive `koorm-frontend-dist.tar.gz` — `platform/frontend/dist`)

`platform/frontend/pnpm-lock.yaml` 의 런타임 의존(`dependencies`)과 그 전이 닫힘 43 패키지(판 · 라이선스 표기 — 각 `package.json`). 묶음에 실제로
드는 것은 이 가운데 화면이 가져다 쓰는 코드다. 라이선스 원문 모음 `licenses/frontend-npm-licenses.txt`.

@remix-run/router 1.23.3 (MIT) · @tanstack/query-core 5.101.0 (MIT) · @tanstack/react-query 5.101.0 (MIT) · agent-base 6.0.2 (MIT) ·
argparse 2.0.1 (Python-2.0) · asynckit 0.4.0 (MIT) · axios 1.18.0 (MIT) · call-bind-apply-helpers 1.0.2 (MIT) · clsx 2.1.1 (MIT) ·
combined-stream 1.0.8 (MIT) · debug 4.4.3 (MIT) · delayed-stream 1.0.0 (MIT) · dunder-proto 1.0.1 (MIT) · es-define-property 1.0.1 (MIT) ·
es-errors 1.3.0 (MIT) · es-object-atoms 1.1.2 (MIT) · es-set-tostringtag 2.1.0 (MIT) · follow-redirects 1.16.0 (MIT) · form-data 4.0.6 (MIT) ·
function-bind 1.1.2 (MIT) · get-intrinsic 1.3.0 (MIT) · get-proto 1.0.1 (MIT) · gopd 1.2.0 (MIT) · has-symbols 1.1.0 (MIT) ·
has-tostringtag 1.0.2 (MIT) · hasown 2.0.4 (MIT) · https-proxy-agent 5.0.1 (MIT) · js-tokens 4.0.0 (MIT) · js-yaml 4.2.0 (MIT) ·
loose-envify 1.4.0 (MIT) · lucide-react 0.469.0 (ISC) · math-intrinsics 1.1.0 (MIT) · mime-db 1.52.0 (MIT) · mime-types 2.1.35 (MIT) ·
ms 2.1.3 (MIT) · pretendard 1.3.9 (OFL-1.1 — 화면 글꼴) · proxy-from-env 2.1.0 (MIT) · react-dom 18.3.1 (MIT) · react-router-dom 6.30.4 (MIT) · react-router 6.30.4 (MIT) ·
react 18.3.1 (MIT) · scheduler 0.23.2 (MIT) · three 0.170.0 (MIT)

(agent-base · https-proxy-agent 는 패키지에 라이선스 파일이 없어 `package.json` 의 표기만 있다.)

## 4. 컨테이너 이미지(SIF — Drive 게시판에 실린다)

바탕 이미지와 apt 로 깐 패키지의 라이선스 원문은 이미지 안 `/usr/share/doc/<패키지>/copyright` 에 있다(이 리포로 옮겨 싣지 않았다). pip 로 깐
파이썬 패키지의 원문은 이미지 안 `site-packages/<패키지>.dist-info/` 에 있고, 2026-12-04 의 이미지에서 모아 `licenses/` 에도 두었다. 판은 그날
이미지에서 읽은 것이다.

| 이미지 | 바탕 | 정의(`platform/infra/apptainer/`)가 더 까는 것 |
|---|---|---|
| `cli.sif` | `debian:12-slim`(Debian 12) | apt: libgomp1 · libstdc++6 · libglu1-mesa · libgl1 · libxrender1 · libxcursor1 · libxfixes3 · libxext6 · libxft2 · libfontconfig1 · libxinerama1 · libx11-6 / 파일: KooRemapper 바이너리(위 1) · Gmsh(위 2) · 재료 DB(`materials/material_db.json`) · 이 고지 파일과 `licenses/` · `third_party/tetgen/LICENSE` |
| `api.sif` | `python:3.12-slim`(Debian 13 · Python 3.12.16) | apt: build-essential · libpq-dev · curl · libglu1-mesa · libgl1 · libxrender1 · libxcursor1 · libxfixes3 · libxext6 · libxft2 · libfontconfig1 · libxinerama1 · libx11-6 / pip(`api-constraints.txt`): 아래 목록 · 원문 `licenses/api-sif-python-licenses.txt` |
| `mcp.sif` | `python:3.12-slim`(Debian 13 · Python 3.12.16) | apt: librsvg2-bin(2.60.0) · fonts-nanum(20200506 — `copyright`: 「This Font Software is licensed under the SIL Open Font License, Version 1.1」 · Copyright (c) 2010, NAVER Corporation) / pip(`mcp.constraints.txt`): 아래 목록 · 원문 `licenses/mcp-sif-python-licenses.txt` |
| `nginx.sif` | `nginx:1.27`(nginx 1.27.5 · Debian 12) | 파일: `platform/infra/nginx/nginx.conf`(이 리포) |
| `postgres.sif` | `postgres:15`(PostgreSQL 15.18 · Debian 13) | 없음 |

`api.sif` 와 `mcp.sif` 는 KooRemapper · Gmsh 를 굽지 않는다 — 이 리포를 `/workspace` 로 묶어 그 안의 `platform/backend/bin` 을 쓴다(이 파일도
거기에 있다).

api.sif 의 pip 패키지 51(라이선스 표기 — 패키지 메타데이터): alembic 1.18.5 (MIT) · annotated-doc 0.0.4 (MIT) · annotated-types 0.7.0 (MIT License) ·
anyio 4.14.1 (MIT) · argon2-cffi 25.1.0 (MIT) · argon2-cffi-bindings 25.1.0 (MIT) · asyncpg 0.31.0 (Apache-2.0) · attrs 26.1.0 (MIT) ·
certifi 2026.6.17 (Mozilla Public License 2.0 (MPL 2.0)) · cffi 2.0.0 (MIT) · click 8.4.2 (BSD-3-Clause) · cryptography 49.0.0 (Apache-2.0 OR
BSD-3-Clause) · dnspython 2.8.0 (ISC License (ISCL)) · ecdsa 0.19.2 (MIT) · email-validator 2.3.0 (The Unlicense (Unlicense)) · fastapi 0.139.0 (MIT) ·
greenlet 3.5.3 (MIT AND PSF-2.0) · h11 0.16.0 (MIT License) · httpcore 1.0.9 (BSD-3-Clause) · httptools 0.8.0 (MIT) · httpx 0.28.1 (BSD License) ·
idna 3.18 (BSD-3-Clause) · jsonschema 4.26.0 (MIT) · jsonschema-specifications 2025.9.1 (MIT) · Mako 1.3.12 (MIT License) · MarkupSafe 3.0.3
(BSD-3-Clause) · numpy 2.4.5 (BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0) · pip 26.2.2 (MIT) · pyasn1 0.6.3 (BSD-2-Clause) ·
pycparser 3.0 (BSD-3-Clause) · pydantic 2.13.4 (MIT) · pydantic-settings 2.14.2 (MIT) · pydantic_core 2.46.4 (MIT) · python-dotenv 1.2.2
(BSD-3-Clause) · python-jose 3.5.0 (MIT License) · python-multipart 0.0.32 (Apache-2.0) · PyYAML 6.0.3 (MIT License) · referencing 0.37.0 (MIT) ·
rpds-py 2026.6.3 (MIT) · rsa 4.9.1 (Apache Software License) · scipy 1.17.1 (BSD License) · six 1.17.0 (MIT License) · SQLAlchemy 2.0.51 (MIT) ·
starlette 1.3.1 (BSD-3-Clause) · typing-inspection 0.4.2 (MIT) · typing_extensions 4.16.0 (PSF-2.0) · ulid-py 1.1.0 (Apache Software License) ·
uvicorn 0.49.0 (BSD-3-Clause) · uvloop 0.22.1 (Apache Software License, MIT License) · watchfiles 1.2.0 (MIT License) · websockets 16.0 (BSD-3-Clause)

mcp.sif 의 pip 패키지 33: annotated-types 0.7.0 (MIT License) · anyio 4.14.0 (MIT) · attrs 26.1.0 (MIT) · certifi 2026.5.20 (Mozilla Public
License 2.0 (MPL 2.0)) · cffi 2.0.0 (MIT) · click 8.4.1 (BSD-3-Clause) · cryptography 49.0.0 (Apache-2.0 OR BSD-3-Clause) · h11 0.16.0 (MIT
License) · httpcore 1.0.9 (BSD-3-Clause) · httpcore2 2.16.2 (BSD-3-Clause) · httpx 0.28.1 (BSD License) · httpx2 2.16.2 (BSD-3-Clause) ·
idna 3.18 (BSD-3-Clause) · jsonschema 4.26.0 (MIT) · jsonschema-specifications 2025.9.1 (MIT) · mcp 2.3.0 (MIT License) · mcp-types 2.3.0 (MIT
License) · opentelemetry-api 1.45.2 (Apache-2.0) · pillow 13.0.0 (MIT-CMU) · pip 26.3 (MIT) · pycparser 3.0 (BSD-3-Clause) · pydantic 2.13.4 (MIT) ·
pydantic_core 2.46.4 (MIT) · PyJWT 2.13.0 (MIT) · python-multipart 0.0.32 (Apache-2.0) · referencing 0.37.0 (MIT) · rpds-py 2026.5.1 (MIT) ·
sse-starlette 3.4.4 (BSD-3-Clause) · starlette 1.3.1 (BSD-3-Clause) · truststore 0.10.5 (MIT) · typing-inspection 0.4.2 (MIT) ·
typing_extensions 4.15.0 (PSF-2.0) · uvicorn 0.49.0 (BSD-3-Clause)

## 5. 리포에만 있는 제3자 글(배포물에 들지 않는다)

- `docs/LSDyna/Vol_I.txt` · `Vol_II.txt` · `Vol_III.txt` · `IGA.txt` — ANSYS LS-DYNA R16 Keyword User's Manual 의 글(R16@e545952c7 03/21/25 ·
  R16@bdccd6d07 03/10/25). 원문 2쪽의 표기: 「© 2025 ANSYS, Inc. Unauthorized use, distribution or duplication is prohibited.」 — **2026-12-05 부터
  리포에 싣지 않는다**(사용자 결정 「리포에서 빼고 로컬에만」 — git 추적에서 빼고 `.gitignore` 에 `docs/LSDyna/`). 로컬에 두고 본다. 그 전
  커밋에는 들어 있다(`git log --diff-filter=D -- docs/LSDyna` 가 뺀 커밋을 보이고 그 부모에서 꺼낸다 — 이미 올라간 히스토리에는 남는다).
  배포물(Drive 게시판의 tar · SIF 정의 `*.def` · `build-cli.sh`)에는 실린 적이 없다. 소스 주석 · 설명서 · `lat.md` 의 「Vol_I <줄>」 은 그 R16 판
  글의 줄 번호다 — 이 리포를 이 판 글 없이 받은 쪽에는 그 줄 링크가 닿지 않는다.
- `external/StandardPlatform` — git 서브모듈(https://github.com/4leaf321-nox321/StandardPlatform.git). 이 리포는 그 커밋을 가리키기만 하고
  파일을 추적하지 않는다.

## 6. 배포물에 싣는 자리

- Drive 게시판(`platform/infra/scripts/dist-to-drive.sh`) — 이 파일(`THIRD_PARTY_NOTICES.md`)과 `koorm-licenses.tar.gz`(이 파일 ·
  이 리포의 MIT 원문 `LICENSE` · `licenses/` · `third_party/tetgen/LICENSE`)를 같은 판에 올린다.
- `cli.sif`(`platform/infra/apptainer/cli.def`) — `/opt/kooremapper/THIRD_PARTY_NOTICES.md` · `/opt/kooremapper/LICENSE`(이 리포의 MIT 원문 ·
  2026-12-05) · `/opt/kooremapper/licenses/` · `/opt/kooremapper/licenses/tetgen-LICENSE`(TetGen 원문).
