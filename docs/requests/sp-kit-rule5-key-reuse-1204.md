# SP 연동 키트 규칙 5(바뀐 식별자 옮기기)와 옛 key 재사용이 부딪힌다 — 재현과 고칠 길(알림)

**보내는 쪽**: DynaForge — `KooRemapper/platform`(키트를 받는 쪽 · `py-int-1203` 의 `a7cebe30` 기준)
**받는 쪽**: StandardPlatform 연동 키트(`backend/app/modules/coreapi/kit/`) 관리자
**작성일**: 2026-12-04
**한 줄**: 공개 측에서 객체의 key 가 A → B 로 바뀐 뒤 옛 key A 를 다른 객체가 다시 쓰면, B 가 `previous_keys: ["A"]` 를 단 채 다시 올
때마다(B 가 고쳐질 때마다) 키트 규칙 5 가 받는 쪽 사본에서 **다시 쓴 A 의 행을 지우고 그 선을 B 로 옮깁니다.** 키트 참조 구현
(`sp_core_pull.py`, 키트 2026-11-28)으로 그대로 재현됩니다.
**성격**: 알림 하나와 정해 주십사 하는 것 하나(§6). 키트가 정하기 전까지 저희는 키트 글 그대로 받습니다 — 키트가 바뀌면 그 판을 받아
따릅니다.
**근거**: `StandardPlatform@f530538`(저희 서브모듈 · 키트 2026-11-28)의 키트 글과 소스를 읽고, 키트 참조 구현을 임시 sqlite 폴더로
돌렸습니다(§4 · §8). SP 서버를 띄워 돌려 보지는 않았습니다.

| § | 무엇 |
|---|---|
| 0 | 이 글에서 쓰는 말 |
| 1 | 재현 — 공개 측 행과 받는 차례 |
| 2 | 지금 키트 글의 해당 줄 |
| 3 | 공개 측 소스에서 읽은 것 — 재사용이 생기는 자리 · B 가 A 를 다시 싣는 자리 |
| 4 | 탐침 결과(수치) |
| 5 | 영향 |
| 6 | 고칠 길(선택지) — 키트가 정해 주면 따릅니다 |
| 7 | 저희가 하는 것 |
| 8 | 재현 스크립트 |

---

## 0. 이 글에서 쓰는 말

- **공개 측** — SP(코어 API `/api/core` 를 내는 쪽). **받는 쪽** — 키트로 코어 API 를 받아 사본을 맞추는 앱. 저희(DynaForge)와
  StepForge 가 같은 키트를 받습니다.
- **사본** — 받는 쪽이 키트 §5 대로 둔 표(참조 구현이면 `out/sp_core.sqlite` 의 타입 표 · `<타입>__relations` ·
  `<타입>__previous_keys`). 키트 글의 `sp_core_previous_key` 가 마지막 것(옛 → 새 짝)입니다.
- **층 1 · 층 2** — 키트의 말 그대로입니다. 층 1 은 §5 받기(사본 맞추기), 층 2 는 §6 반영(사본을 읽어 받는 쪽 레코드에 반영).
- **다시 쓴 A** — key 가 A → B 로 바뀐 뒤 공개 측에서 key A 를 갖게 된 **다른** 객체(새로 만들었거나 다른 객체의 key 를 A 로
  바꿨다).

## 1. 재현 — 공개 측 행과 받는 차례

한 타입(`part`)의 객체 쪽 `items` 입니다(값이 없는 봉투 칸은 줄였습니다). 차례마다 증분 받기 한 번입니다.

| 차례 | 공개 측에서 일어난 일 | 받는 쪽에 오는 행 · 선 |
|---|---|---|
| ① | 객체가 key A 로 있다 | `{"key": "P-A", "label": "원래 A", "previous_keys": []}` · 선 `P-A —supplied_by→ V-1` |
| ② | 그 객체의 key 를 B 로 바꿨다 | `{"key": "P-B", "label": "원래 A", "renamed_from": "P-A", "previous_keys": ["P-A"]}` |
| ③ | 다른 객체가 key A 를 가졌다(다시 쓴 A) | `{"key": "P-A", "label": "다시 쓴 A", "previous_keys": []}` · 선 `P-A —supplied_by→ V-2` |
| ④ | B 의 이름만 고쳤다 | `{"key": "P-B", "label": "원래 A(이름 고침)", "renamed_from": "P-A", "previous_keys": ["P-A"]}` |

④ 에서 B 가 옛 식별자 A 를 다시 싣는 것은 공개 측이 객체를 낼 때마다 이력을 싣기 때문입니다(§3).

**둘째 꼴(잠들었던 받는 쪽)** — ① 만 받은 받는 쪽이 오래 쉬다가 ③ 의 A 와 ④ 의 B 를 한 번에 받는데, A 가 B 보다 **앞 쪽**(쪽
경계 너머)에 옵니다.

## 2. 지금 키트 글의 해당 줄

- `01-AI-GUIDE.md` §5.4 객체 1(270–274행) — 「`previous_keys`(옛 식별자 전부, 오래된 것부터)와 `renamed_from`(마지막 옛 식별자) 중
  하나라도 가진 행(같은 타입)이 있으면, 그 행의 `key` 를 새 것으로 바꾼다. **새 `key` 행이 이미 있으면 옛 행은 지운다(같은 것의 두
  번째 줄이다).** 선의 끝도 옮긴다 — …」
- 같은 문서 규칙 표 5(342행) — 「`renamed_from` · `previous_keys` 로 가진 행과 선의 끝을 새 `key` 로 옮기고 옛 → 새를 남긴다 | 어기면
  — 같은 것이 두 줄이 된다」.
- §6.1(386–390행) — 「식별자가 바뀌면 같은 레코드의 SP key 만 바꾼다(사본의 `sp_core_previous_key` 로 안다)」 · 「참조 칸 … 이 플랫폼에서
  못 찾으면 `sp_core_previous_key` 로 새 key 를 풀어 다시 찾는다」.
- `sp_core_pull.py` `rekey`(300–336행) — 317행 `has_new`(새 key 행이 있나) · 320–321행 「새 key 로 이미 받았다 — 옛 행은 같은 것의 두 번째
  줄이다」 `DELETE` · 330 · 333행 선의 끝 `UPDATE OR REPLACE`. `save_rows` 는 한 쪽의 옮기기를 upsert 보다 먼저 합니다(391–396행).
- 키트 폴더의 글(`01-AI-GUIDE.md` · `README.md` · `UPGRADE.md` · `CHANGES.md`)과 시험장(`testbed/`)에서 「재사용」 · 「다시 쓴」 을
  찾으면 0건이고, 시험장 9단계(§8 표)에 옛 key 를 다시 쓰는 단계는 없습니다(3단계는 「식별자 두 번 바뀜」). 저희가 찾은 범위의 말입니다.

## 3. 공개 측 소스에서 읽은 것

- **재사용이 생기는 자리** — `objects/services.py` `require_key_free`(119–156행)는 같은 타입의 **살아 있는 객체의 지금 key** 만
  봅니다(`ObjectInstance.key == key` · `deleted_at IS NULL` — 139–140행). 다른 객체의 `previous_keys` 는 보지 않습니다. 저희가 읽은
  바로는 A → B 뒤에 새 객체를 A 로 만들거나 다른 객체의 key 를 A 로 바꿀 수 있습니다(객체 고치기 `objects/routes.py:3485` 도 이 검사
  뒤 옛 key 를 이력에 붙입니다). 서버로 돌려 확인하지는 않았습니다.
- **B 가 A 를 다시 싣는 자리** — `coreapi/services.py` 672–673행 · 864–865행은 객체가 나갈 때마다 `renamed_from`(마지막 옛 식별자)과
  `previous_keys`(이력 전부 — `objects/keys.py` `MAX_HISTORY = 10`, 16행)를 싣습니다. 그래서 B 가 고쳐지거나 받는 쪽이 처음부터 받을
  때마다 A 가 함께 옵니다.

## 4. 탐침 결과(수치)

### 4-1. 키트 참조 구현(`sp_core_pull.py` 2026-11-28 — 임시 sqlite, §8 스크립트)

| 차례 | 사본의 행(key — label) | 옛 → 새 | 선(출발 → 도착) | `save_rows` 의 renamed |
|---|---|---|---|---|
| ① A 받음 | P-A — 원래 A | — | P-A → V-1 | 0 |
| ② A → B 받음 | P-B — 원래 A | P-A → P-B | P-B → V-1 | 1 |
| ③ 다시 쓴 A 받음 | P-A — 다시 쓴 A · P-B — 원래 A | P-A → P-B | P-A → V-2 · P-B → V-1 | 0 |
| ④ B 다시 받음 | **P-B 만** | P-A → P-B | **P-B → V-1 · P-B → V-2** | 1(다시 쓴 A 를 지운 수) |
| ⑤ 처음부터 받기(객체 · 선, 부재 대조) | P-A — 다시 쓴 A · P-B | P-A → P-B | P-A → V-2 · P-B → V-1(선 부재 대조가 P-B → V-2 를 끊음 — 1건) | 0 |
| ⑥ B 를 또 받음(또 고침) | **P-B 만** | P-A → P-B | **P-B → V-1 · P-B → V-2** | 1 |

둘째 꼴(잠들었던 받는 쪽)은 이렇습니다.

| 차례 | 사본의 행 | 옛 → 새 |
|---|---|---|
| ① A 받음 | P-A — 원래 A | — |
| ② 1쪽 — 다시 쓴 A | P-A — **다시 쓴 A**(원래 A 의 행을 덮었다) | — |
| ③ 2쪽 — B(옛 key A) | **P-B 만**(그 행을 B 로 옮겼다) | P-A → P-B |

같은 둘(다시 쓴 A · B)이 **한 쪽**에 오면 P-A · P-B 가 둘 다 남습니다(한 쪽의 옮기기를 upsert 보다 먼저 하므로).

### 4-2. 저희 받는 쪽(키트 규칙을 그대로 옮긴 것 — Postgres, 과제 타입으로)

행 · 옛 → 새 · 선이 4-1 의 ① ~ ④ 와 같은 꼴이었습니다(선의 도착 key 만 다르게 두었습니다) — ④ 에서 다시 쓴 A 의 행이 사라지고 그 선이
B 로 갔습니다. 층 2 에서 새로 들어오는 리포트의 과제명 「A」 는 ③ 에서 A 로, **④ 뒤에는 짝을 따라 B 로** 풀렸습니다. 같은 쪽에 A · B 가
다시 오면 A 가 돌아오고 「A」 도 A 로 풀립니다. 둘째 꼴도 4-1 과 같았습니다(다시 쓴 A 가 사본에 없고 「A」 는 B 로 풀림).

## 5. 영향

- **사본** — 다시 쓴 A 는 공개 측이 A 를 다시 보낼 때까지(A 가 고쳐지거나 받는 쪽이 처음부터 받을 때) 사본에 없습니다. 그 사이 다시 쓴
  A 의 선은 B 에 붙어 있습니다. 처음부터 받으면 고쳐지지만(⑤) B 가 다시 오면 또 같습니다(⑥) — B 가 고쳐질 때마다 되풀이되고, A 는 B 의
  이력에 남아 있는 동안(B 가 열 번 더 key 를 바꾸기 전까지) 계속 실립니다.
- **층 2** — §6.1 대로 「못 찾으면 `sp_core_previous_key` 로 풀어 다시 찾는」 받는 쪽은 그 사이 다른 행의 참조 칸이나 자기 레코드에 적힌
  「A」 를 B 로 풉니다. 다시 쓴 A 를 뜻한 값이 원래 객체(지금 B)로 갑니다. 저희 쪽에서는 새 리포트의 과제명 「A」 가 B 에 이어졌습니다
  (4-2).
- **둘째 꼴** — 잠들었던 받는 쪽은 원래 A 의 행이 1쪽에서 다시 쓴 A 의 이름 · 칸으로 한 번 덮인 뒤 2쪽에서 B 로 옮겨지고, 다시 쓴 A 는
  사본에 없습니다. 쪽 경계가 어디냐에 달립니다(한 쪽이면 생기지 않습니다).
- **StepForge** — 같은 키트(2026-11-28 · `f530538`)를 받습니다. StepForge main 의 받는 쪽(`core/sp_core.py` `_rekey`)은 2026-10-14
  (`1ef3edfc` — 그쪽 기록 D-527 · D-528)부터 키트 글과 달리 셋 가운데 하나면 옛 key 의 행을 **두고** 옮기지 않습니다 — ① 새 key 행이 이미
  있다 ② 그 행을 이번 받기에서 받았다 ③ 그 행의 공개 측 시각(`updated_at`)이 이 행보다 뒤다. 저희는 키트 글대로 지웁니다. **같은 키트를
  받는 두 앱이 이 자리에서 다르게 움직입니다.**

## 6. 고칠 길(선택지) — 키트가 정해 주면 따릅니다

1. **받는 쪽 규칙 5 를 좁힌다**(키트 글 · 참조 구현) — `sp_core_previous_key` 에 (타입, A) → B 가 이미 있으면 그 이름 바뀜은 이미 받아
   옮긴 것이니, 지금 key A 로 있는 행은 다시 쓴 것으로 보고 지우지도 그 선을 옮기지도 않는다(짝만 그대로). 첫 꼴(④ · ⑥)을 막습니다.
   둘째 꼴은 못 막습니다. StepForge 의 ① 과 같은 쪽입니다.
2. **공개 측이 재사용을 알린다** — `previous_keys` 를 실을 때 그 옛 key 를 지금 다른 살아 있는 객체가 쓰면 표지를 함께 싣는다(예
   `reused_keys: ["P-A"]`). 받는 쪽은 표지된 key 의 행을 지우거나 그 선을 옮기지 않는다. 첫 꼴을 막습니다. 둘째 꼴에서 잠들었던 받는
   쪽이 가진 A 행이 원래 A 인지 다시 쓴 A 인지는 표지만으로 가르지 못합니다.
3. **공개 측이 재사용을 막는다** — `require_key_free` 가 같은 타입의 다른 객체 `previous_keys` 도 보고 거절한다. 두 꼴이 다 생기지
   않습니다. 이미 재사용된 데이터는 남고, 사람이 옛 key 를 다시 쓰지 못하게 됩니다 — 공개 측이 정할 일입니다.
4. **봉투에 객체마다 바뀌지 않는 표지를 싣는다**(공개 측 객체 id 또는 만든 때) — 받는 쪽이 key 가 같은 다른 객체를 가립니다. 두 꼴을
   다 막을 수 있지만 키트 규칙(3 · 5)과 사본 표를 함께 고쳐야 합니다.

하나를 고르시거나 다른 길을 정해 주시면 따릅니다. 고른 길로 시험장에 단계를 하나 더해 주시면(재사용 뒤 B 를 다시 보냄 · 잠들었던 받는
쪽이 다시 쓴 A 를 먼저 받음) 받는 쪽 둘이 같은 답을 맞출 수 있습니다.

## 7. 저희가 하는 것

- **층 1(사본)은 키트 글 그대로 둡니다**(저희 쪽 결정 2026-12-04) — 키트가 바뀌면 그 판을 받아 맞추고, StepForge 와 같은 SP 커밋에
  둡니다.
- **층 2(저희 레코드)는 키트 밖에서 따로 고쳤습니다** — 저희 레코드(과제에 매단 개정 · 사람이 붙인 별칭 · 리포트의 해석 객체를 코어
  객체에 잇는 사람 선)를 옛 key 에서 새 key 로 옮길 때, 그 이름 바뀜을 처음 받은 때보다 먼저 생긴 것만 옮기고 다시 쓴 A 에 생긴 것은
  남깁니다. 이 알림의 꼴들은 그 고침과 따로 사본(층 1)에 남습니다.

## 8. 재현 스크립트

키트 폴더(`sp_core_pull.py` 가 있는 곳)를 `KIT` 에 두고 `python3 kit_ref_probe.py` 로 돌립니다(`requests` 가 있는 파이썬 — 망은 쓰지
않습니다). 임시 폴더에만 씁니다.

```python
import sqlite3, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
KIT = "backend/app/modules/coreapi/kit"          # sp_core_pull.py 가 있는 폴더
sys.path.insert(0, KIT)
import sp_core_pull as kit

def row(key, label, **kw):
    return {"key": key, "label": label, "status": "active", "updated_at": kw.pop("updated_at", "2026-12-04T00:00:00.000000Z"),
            "deleted": False, "hidden": False, "merged_into": None, "renamed_from": kw.pop("renamed_from", None),
            "previous_keys": kw.pop("previous_keys", []), "properties": {}, "extra": None}

def edge(src, dst):
    return {"src": src, "relation": "supplied_by", "dst": dst, "dst_type": "vendor", "evidence_note": "", "properties": {},
            "valid_from": None, "valid_to": None, "updated_at": "2026-12-04T00:00:00.000000Z", "deleted": False, "periods": None}

def state(cfg, tag):
    db = sqlite3.connect(cfg["out_dir"] / "sp_core.sqlite")
    rows = sorted(db.execute('SELECT key, label FROM "part"'))
    pairs = sorted(db.execute('SELECT old_key, key FROM "part__previous_keys"')) if kit.table_exists(db, "part__previous_keys") else []
    edges = sorted(db.execute('SELECT src, dst FROM "part__relations"')) if kit.table_exists(db, "part__relations") else []
    db.close()
    print(tag, rows, pairs, edges)

A1, A2 = row("P-A", "원래 A"), row("P-A", "다시 쓴 A", updated_at="2026-12-04T02:00:00.000000Z")
B1 = row("P-B", "원래 A", renamed_from="P-A", previous_keys=["P-A"], updated_at="2026-12-04T01:00:00.000000Z")
B2 = row("P-B", "원래 A(이름 고침)", renamed_from="P-A", previous_keys=["P-A"], updated_at="2026-12-04T03:00:00.000000Z")
with tempfile.TemporaryDirectory() as d:          # 첫 꼴 — 깨어 있는 받는 쪽
    cfg = {"out_dir": Path(d)}
    kit.save_rows(cfg, "part", [A1]); kit.save_relations(cfg, "part", [edge("P-A", "V-1")]); state(cfg, "1")
    kit.save_rows(cfg, "part", [B1]); state(cfg, "2")
    kit.save_rows(cfg, "part", [A2]); kit.save_relations(cfg, "part", [edge("P-A", "V-2")]); state(cfg, "3")
    kit.save_rows(cfg, "part", [B2]); state(cfg, "4")     # 다시 쓴 A 의 행이 사라지고 P-A → V-2 가 P-B → V-2 로
with tempfile.TemporaryDirectory() as d:          # 둘째 꼴 — 잠들었던 받는 쪽, 다시 쓴 A 가 앞 쪽
    cfg = {"out_dir": Path(d)}
    kit.save_rows(cfg, "part", [A1]); kit.save_rows(cfg, "part", [A2]); kit.save_rows(cfg, "part", [B2]); state(cfg, "2-3")
```

저희가 돌린 결과(키트 2026-11-28)입니다.

```
1 [('P-A', '원래 A')] [] [('P-A', 'V-1')]
2 [('P-B', '원래 A')] [('P-A', 'P-B')] [('P-B', 'V-1')]
3 [('P-A', '다시 쓴 A'), ('P-B', '원래 A')] [('P-A', 'P-B')] [('P-A', 'V-2'), ('P-B', 'V-1')]
4 [('P-B', '원래 A(이름 고침)')] [('P-A', 'P-B')] [('P-B', 'V-1'), ('P-B', 'V-2')]
2-3 [('P-B', '원래 A(이름 고침)')] [('P-A', 'P-B')] []
```
