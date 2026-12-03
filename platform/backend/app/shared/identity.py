# 다른 사용자의 신원(이메일)을 보는 사람에 맞춰 이름 · 가린 이메일로 바꾸는 도우미 — F-09(로그인한 누구나 남의 이메일을 읽었다)
"""규칙 하나를 한 곳에 둔다(부르는 자리마다 다시 쓰면 한 군데를 빠뜨린다 — 그 빠짐은 조용한 누출이다).

    그대로      시스템 관리자 · 그 사람 자신(값이 부른 사람의 이메일과 같다) · 부르는 쪽이 `full` 로 연 사람(리포트 주인 등)
    그 밖       이름(display_name)이 있으면 이름, 없으면 가린 이메일 — `k***@example.com`
    메모        쓴 사람(`note_by`) · 시스템 관리자만 — 그 밖에는 칸을 빼고 `note_hidden`(`shown_note` — `full` 과 상관없다)

이름에 `@` 가 들었으면 이름도 이메일일 수 있어 가린 꼴을 쓴다(포털 SSO 가 이름 칸에 무엇을 실을지 우리가 정하지 않는다).
`viewer` 가 없으면 안쪽 호출(시험장 · 워커)이라 그대로 둔다 — `_report_scope` 와 같은 자세다.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select

from app.models import User


def mask_email(value: str | None) -> str:
    """`koopark@example.com` → `k***@example.com`. 이메일 꼴이 아니면 첫 글자 + `***`. 빈 값은 빈 글."""
    v = (value or "").strip()
    if not v:
        return ""
    local, at, domain = v.partition("@")
    return f"{local[:1]}***@{domain}" if at else f"{v[:1]}***"


def sees_full(viewer: User | None, value: str | None) -> bool:
    """이 사람이 이 신원 값을 그대로 봐도 되나 — 시스템 관리자 · 그 사람 자신. 안쪽 호출(viewer 없음)도 그대로."""
    if viewer is None or viewer.is_system_admin:
        return True
    return bool(value) and str(value).strip().lower() == (viewer.email or "").strip().lower()


def shown_note(viewer: User | None, item: dict) -> dict:
    """메모(`note`)는 그 메모를 쓴 사람(`note_by`) · 시스템 관리자만 본다 — 그 밖에는 칸을 빼고 `note_hidden: true`(받은 dict 를
    제자리에서 고치고 돌려준다). 개정 메모 · 코어 다리 사람 선 메모가 이 규칙 하나를 쓴다(사용자 결정 「쓴 사람 · 관리자만」).
    ★확정한 사람(`decided_by`)으로 가리지 않는다 — 메모 없이 다시 확정한 남이 앞 사람의 메모를 봤다(F-09 검토). 리포트 주인이어도 남이
    쓴 메모는 못 본다.
    ★쓴 사람이 안 적힌 메모(`note_by` 가 없거나 빈 글 — 이 칸을 두기 전에 쓴 옛 행)는 누가 썼는지 몰라 시스템 관리자만 본다."""
    if item.get("note") and not sees_full(viewer, item.get("note_by")):
        item.pop("note")
        item["note_hidden"] = True
    return item


async def shown_names(db, viewer: User | None, values: Iterable[str | None], *, full: bool = False) -> dict[str, str]:
    """신원 값(이메일) → 이 사람에게 보일 글. 빈 값 · None 은 넣지 않는다(부르는 쪽이 그대로 둔다).

    `full` — 부르는 쪽이 이 사람에게 그대로 보여도 된다고 정한 때(리포트 주인이 제 리포트의 사람 선을 볼 때).
    """
    vals = {str(v) for v in values if v}
    if full:
        return {v: v for v in vals}
    hidden = {v for v in vals if not sees_full(viewer, v)}
    names: dict[str, str] = {}
    if hidden:
        rows = (await db.execute(select(User.email, User.display_name)
                                 .where(func.lower(User.email).in_(sorted({v.strip().lower() for v in hidden}))))).all()
        names = {e.strip().lower(): (n or "").strip() for e, n in rows}
    out: dict[str, str] = {}
    for v in vals:
        if v not in hidden:
            out[v] = v
            continue
        n = names.get(v.strip().lower(), "")
        out[v] = n if n and "@" not in n else mask_email(v)
    return out
