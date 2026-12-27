#!/usr/bin/env python3
# relaxjudge 가 이완 해석의 글 출력을 읽어 합격 · 불합격 · 판정 못 함을 가르는 일을 손으로 지은 출력과 견주는 회귀 시험
"""정말 풀렸는지 (2026-12-27).

왜 이 시험이 있나.

  이완은 수렴 숫자 하나로 판정할 수 없다. 끝 시각에서 끊겨 아직 움직이는 상태도 '정상 종료' 로 끝나고, 감쇠가 약해 무너지는 모델은 한동안 잘 가라앉다가
  운동에너지가 다시 오른다. 출력 하나를 내지 않은 풀이를 합격이라고 하면 덜 풀린 응력이 낙하 덱으로 간다.

무엇을 보나.
  A. 잘 풀린 것 — 합격(0) · 끝난 까닭 converged
  B. 끝 시각에서 끊겼고 아직 움직이는 것 — 불합격(5) · 끝난 까닭 time
  C. 감쇠가 약해 무너지는 것 — 왜곡 운동에너지가 다시 오른다(5). relax 가 없으면 matsum 으로도 본다
  D. 출력 하나가 빠진 것 — 판정 못 함(3). 오류로 끝난 것은 불합격
  E. 이완 동안의 이력이 없을 때 — 이어 흘린 시간이 반 주기를 덮을 때만 그 구간으로 본다
  F. 암시적 풀이
  G. 이력(manifest) — 압력 · 두께 · judge 칸 · 상태
  H. 기준값 · 설정

솔버 출력의 꼴은 LS-DYNA 가 낸 실제 파일(glstat · matsum · rcforc · nodout · relax · mes0000)의 칸과 머리 글에 맞춰 손으로 지었다. 수는 모두 지어낸 것이다.

usage: test_relaxjudge.py <KooRemapper 바이너리>
"""
import json
import math
import sys

import relax_decks as R

NODES = (30001, 30002, 40001)
CONTACTS = {4: 9.0, 5: 9.0}      # 접촉 번호 → 끝난 뒤의 반력(N)
END, FOLLOW = 4.0e-3, 4.0e-4


def e(v, w=12, d=4):
    return ("%%%d.%dE" % (w, d)) % v


def glstat(rows):
    L = [" LS-DYNA keyword deck", ""]
    for i, (t, ke, ie) in enumerate(rows):
        L += [" dt of cycle %8d is controlled by solid %10d of part %8d" % (i * 100 + 1, 30001, 30), ""]
        L += [" %s   %s" % (n.ljust(32, "."), e(v)) for n, v in (("time", t), ("time step", 1e-8), ("kinetic energy", ke), ("internal energy", ie), ("hourglass energy ", 0.0), ("total energy", ke + ie))]
        L += ["", ""]
    return "\n".join(L)


def matsum(rows, rigid=0.0):
    """rows — (시각, 부품마다 운동에너지). rigid — 파트 10 이 통째로 움직이는 몫"""
    L = [" LS-DYNA keyword deck", ""]
    for t, ke in rows:
        L += ["", " time = %s" % e(t)]
        for pid, k in ke.items():
            mv = math.sqrt(2 * rigid) if pid == 10 else 0.0
            L += [" mat.#=%5d             inten= %s     kinen= %s     eroded_ie= %s     eroded_ke= %s" % (pid, e(1.0), e(k + (rigid if pid == 10 else 0)), e(0), e(0)),
                  " x-mom=%s     y-mom= %s     z-mom= %s" % (e(mv), e(0), e(0)), " x-rbv=%s     y-rbv= %s     z-rbv= %s" % (e(mv), e(0), e(0)), " hgeng=%s                     +mass= %s" % (e(0), e(0))]
    return "\n".join(L) + "\n"


def rcforc(rows, words=("SURFA", "SURFB")):
    L = [" LS-DYNA keyword deck", "", " {BEGIN LEGEND", "  Entity #        Title", "         4     foam", " {END LEGEND", ""]
    for t, f in rows:
        for cid, v in f.items():
            for who, s in zip(words, (1, -1)):
                L.append("  %s  %10d time %s  x %s  y %s  z %s mass  %s mx %s my %s mz %s" % (who, cid, e(t, 11, 5), e(0, 12, 5), e(0, 12, 5), e(s * v, 12, 5), e(0, 11, 5), e(0, 11, 5), e(0, 11, 5), e(0, 11, 5)))
    return "\n".join(L) + "\n"


def nodout(rows):
    L = [" LS-DYNA keyword deck", ""]
    for i, (t, u) in enumerate(rows):
        L += ["", " n o d a l   p r i n t   o u t   f o r   t i m e  s t e p%8d                              ( at time%s )" % (i + 1, e(t, 14, 7)), "",
              " nodal point  x-disp     y-disp      z-disp      x-vel       y-vel       z-vel      x-accl      y-accl      z-accl      x-coor      y-coor      z-coor"]
        L += ["%10d" % n + "".join(e(x) for x in (0.0, -1.23456e-7, d, -1.5e-3, -2.5e-3, -3.5e-3, 0, 0, 0, 1.0, 2.0, 3.0)) for n, d in u.items()]
        L += ["", " n o d a l   p r i n t   o u t   f o r   t i m e  s t e p%8d                              ( at time%s )" % (i + 1, e(t, 14, 7)), "",
              " nodal point  x-rot      y-rot       z-rot       x-rot vel   y-rot vel   z-rot vel  x-rot acc   y-rot acc   z-rot acc"]
        L += ["%10d" % n + "".join(e(9.0) for _ in range(9)) for n in u]
    return "\n".join(L) + "\n"


def relax(rows):
    L = [" LS-DYNA keyword deck", "", " +++ dynamic relaxation information +++", " current distortional ke", " maximum distortional ke", " convergence factor", " total ke", ""]
    top = max(k for _, k in rows)
    peak = 0.0
    for t, k in rows:
        peak = max(peak, k)
        L += ["  %s" % e(t, 12, 5), "  %s  %s  %s  %s" % (e(k, 12, 5), e(peak, 12, 5), e(k / peak if peak else 0, 12, 5), e(k * 1.1, 12, 5))]
    assert top == peak
    return "\n".join(L) + "\n"


def messag(relax_end, normal=True, error=False):
    L = [" ls-dyna smp", "", " initialization complete at", "     pseudo-time =  %s" % e(relax_end, 10, 4), "     cycle =    75000", ""] if relax_end else [""]
    if normal:
        L += [" *** termination time reached ***", "", " N o r m a l    t e r m i n a t i o n                                   12/27/26 01:02:03"]
    if error:
        L += [" E r r o r   t e r m i n a t i o n                                   12/27/26 01:02:03"]
    return "\n".join(L) + "\n"


def d3hsp(limit=1.0e-2):
    return "\n".join(["     convergence tolerance for dynamic relaxation...    0.1000E-03", "     dynamic relaxation factor......................    0.9950E+00",
                      "     termination time for dynamic relaxation........    %.4E" % limit, "", " N o r m a l    t e r m i n a t i o n", ""])


def bundle(solver="explicit", covers=False, limit=1.0e-2):
    s = {"solver": solver, "follow_time": FOLLOW, "follow_covers_half_period": covers, "tolerance": 1e-4, "relax_time": limit}
    if solver == "implicit":
        s = {"solver": "implicit", "end_time": 1.0}
    return json.dumps({"schema": "relaxbundle/1", "solve": s, "contacts": [
        {"cid": 4, "interface": 4, "action": "slid", "a_pids": [30], "b_pids": [20]}, {"cid": 5, "interface": 5, "action": "kept", "a_pids": [40], "b_pids": [30]}, {"cid": 9, "action": "dropped", "a_pids": [60], "b_pids": [50]}]})


def settle(tau, end=END, n=101):
    """감쇠로 가라앉는 움직임 — (시각, 남은 몫)"""
    return [(end * i / (n - 1), math.exp(-end * i / (n - 1) / tau)) for i in range(n)]


def outputs(tau=4e-4, end=END, history=True, follow=True, ke_floor=1e-9, rise=None, limit=1.0e-2):
    """이완 하나의 출력 전부. tau — 풀리는 빠르기, rise — 다시 오르는 운동에너지"""
    dr = [(t, s) for t, s in settle(tau, end)]
    ke = [(t, max(2.0 * s * s, ke_floor) if rise is None or t < 0.5 * end else 2.0e-4 * math.exp((t - 0.5 * end) / (0.08 * end))) for t, s in dr]
    left = dr[-1][1]
    after = [(FOLLOW * i / 20, left * math.cos(3.0 * i / 20)) for i in range(21)] if follow else []
    both = (dr if history else []) + after
    kes = (ke if history else []) + [(t, 2.0 * left * left + 1e-9) for t, _ in after]
    return {"relax": relax(ke), "mes0000": messag(end), "d3hsp": d3hsp(limit), "glstat": glstat([(t, k, 5.0) for t, k in kes]),
            "matsum": matsum([(t, {10: 0.3 * k, 30: 0.7 * k}) for t, k in kes]),
            "rcforc": rcforc([(t, {c: v * (1 + 0.5 * s) for c, v in CONTACTS.items()}) for t, s in both]),
            "nodout": nodout([(t, {n: 0.05 * (1 - s) * (1 + 0.1 * k) for k, n in enumerate(NODES)}) for t, s in both])}


CONF = "results: run\nbundle: bundle.json\noutput: judge.json\n"


def main():
    r = R.Runs(sys.argv[1], "relaxjudge")

    def go(files, conf=CONF, b=None, extra=None):
        r.fresh()
        for n, t in files.items():
            r.write("run/" + n, t)
        r.write("bundle.json", b or bundle())
        for n, t in (extra or {}).items():
            r.write(n, t)
        rc, out, err = r.run("relaxjudge", conf)
        j = r.json("judge.json")
        return rc, j, {k["name"]: k for k in j.get("checks", [])}, out + err

    print("A. 잘 풀린 것")
    good = outputs()
    rc, j, k, msg = go(good)
    r.check("합격 0 · 수렴으로 끝났다", rc == 0 and j["verdict"] == "pass" and j["ended"]["by"] == "converged", msg)
    r.check("검사마다 값과 기준이 있다", all(k[n]["status"] == "pass" and k[n]["value"] is not None and k[n]["limit"] is not None for n in ("ended", "energy_ratio", "energy_rise", "drift", "force_change")), k)
    r.check("이완 끝 시각과 한도", abs(j["ended"]["relax_time"] - END) < 1e-9 and j["ended"]["relax_time_limit"] == 0.01, j.get("ended"))
    r.check("마지막 20 % 의 이동을 손 계산과 견준다", abs(k["drift"]["value"] - 0.05 * 1.2 * (math.exp(-8) - math.exp(-10))) < 2e-6, k["drift"])
    r.check("CRLF 로 내도 같다", go({n: t.replace("\n", "\r\n") for n, t in good.items()})[1].get("checks") == j["checks"])
    old = dict(good, rcforc=good["rcforc"].replace("SURFA", "slave").replace("SURFB", "master"))
    r.check("옛 이름(slave · master)의 rcforc 도 읽는다", go(old)[0] == 0)

    print("B. 끝 시각에서 끊긴 것")
    rc, j, k, msg = go(outputs(tau=4e-3, limit=END), b=bundle(limit=END))
    r.check("불합격 5 · 끝난 까닭 time", rc == 5 and j["verdict"] == "fail" and j["ended"]["by"] == "time", msg)
    r.check("이동과 반력이 걸린다", k["drift"]["status"] == "fail" and k["force_change"]["status"] == "fail" and k["ended"]["status"] == "pass", k)
    r.check("까닭이 [ERROR] 줄에 있다", "[ERROR]" in msg and "drift" in msg and "불합격" in msg, msg)
    rc, j, k, msg = go(outputs(tau=4e-4, ke_floor=4e-4, limit=END), b=bundle(limit=END))
    r.check("끝 시각에서 끝났어도 나머지를 모두 지나면 합격", rc == 0 and j["ended"]["by"] == "time", msg)

    print("C. 무너지는 것")
    rc, j, k, msg = go(outputs(rise=True))
    r.check("왜곡 운동에너지가 다시 오르면 5", rc == 5 and k["energy_rise"]["status"] == "fail" and k["energy_rise"]["value"] > 3, (msg, k.get("energy_rise")))
    bad = outputs(rise=True)
    del bad["relax"]
    rc, j, k, msg = go(bad)
    r.check("relax 가 없으면 matsum 으로 본다", rc == 5 and k["energy_rise"]["status"] == "fail" and "matsum" in k["energy_rise"]["basis"], k.get("energy_rise"))
    ride = dict(good)
    del ride["relax"]
    ride["matsum"] = matsum([(t, {10: 0.6 * s * s, 30: 1.4 * s * s}) for t, s in settle(4e-4)], rigid=50.0)
    rc, j, k, msg = go(ride)
    r.check("통째로 움직이는 몫은 빼고 본다", k["energy_rise"]["status"] == "pass", k.get("energy_rise"))

    print("D. 모자란 출력")
    for gone, name in (("glstat", "energy_ratio"), ("nodout", "drift"), ("rcforc", "force_change")):
        rc, j, k, msg = go({n: t for n, t in good.items() if n != gone})
        r.check("%s 가 없으면 판정 못 함 3" % gone, rc == 3 and j["verdict"] == "undetermined" and k[name]["status"] == "unknown" and "판정 못 함" in msg, msg)
    quiet = {n: t for n, t in good.items() if n not in ("mes0000", "d3hsp")}
    rc, j, k, msg = go(quiet)
    r.check("끝났다는 글이 없으면 3", rc == 3 and k["ended"]["status"] == "unknown", msg)
    rc, j, k, msg = go(dict(quiet, messag=messag(END, normal=False, error=True)))
    r.check("오류로 끝났으면 5", rc == 5 and j["ended"]["by"] == "error", msg)
    rc, j, k, msg = go({"binout0000": "x", "mes0000": messag(END), "relax": good["relax"]})
    r.check("binout 만 있으면 3 — 글로 내라고 말한다", rc == 3 and "binout" in msg, msg)
    r.check("빈 폴더도 3", go({"note.txt": "x"})[0] == 3)

    print("E. 이완 동안의 이력이 없을 때")
    short = outputs(history=False)
    rc, j, k, msg = go(short)
    r.check("반 주기를 덮지 못하면 3", rc == 3 and k["drift"]["status"] == "unknown" and "IDRFLG" in k["drift"]["detail"], msg)
    rc, j, k, msg = go(short, b=bundle(covers=True))
    r.check("반 주기를 덮으면 그 구간으로 본다", rc == 0 and "반 주기" in k["drift"]["basis"], msg)
    still = outputs(tau=3e-3, history=False)
    rc, j, k, msg = go(still, b=bundle(covers=True))
    r.check("덜 풀린 채 이어 흘리면 크게 움직인다 — 5", rc == 5 and k["drift"]["status"] == "fail", msg)

    print("F. 암시적 풀이")
    st = [(0.05 * i, math.exp(-0.05 * i / 0.06)) for i in range(21)]
    imp = {"mes0000": messag(None), "glstat": glstat([(t, 0.0, 5.0) for t, _ in st]), "matsum": matsum([(t, {30: 0.0}) for t, _ in st]),
           "rcforc": rcforc([(t, {c: v * (1 + 0.2 * s) for c, v in CONTACTS.items()}) for t, s in st]), "nodout": nodout([(t, {n: 0.02 * (1 - s) for n in NODES}) for t, s in st])}
    rc, j, k, msg = go(imp, b=bundle("implicit"))
    r.check("합격 — 왜곡 운동에너지는 해당 없음", rc == 0 and k["energy_rise"]["status"] == "not_applicable" and j["ended"]["by"] == "time", msg)
    rc, j, k, msg = go({n: t for n, t in imp.items() if n != "rcforc"}, b=bundle("implicit"))
    r.check("rcforc 가 없으면 3", rc == 3, msg)

    print("G. 이력")
    foam = R.Block(30, 30000, 30000, (0, 0, 0.85), (6, 6, 1.262), (6, 6, 2))
    man = {"schema": "prestress.manifest/1", "state": "pressed", "made_by": {"tool": "pressmap", "version": "x"}, "parts": [
        {"pid": 30, "method": "stress", "pressure_MPa": {"min": 0.24, "p50": 0.25, "max": 0.26}, "area_mm2": 36.0, "free_thickness_mm": 0.6, "pressed_thickness_mm": 0.41, "relaxed_thickness_mm": None}], "assumptions": []}
    ex = {"in.prestress.json": json.dumps(man)}
    conf = CONF + "manifest: in.prestress.json\n"
    files = dict(good, dynain=R.dynain([foam], lambda n, p: p, lambda q: None))
    rc, j, k, msg = go(files, conf, extra=ex)
    m = r.json("judge.prestress.json")
    r.check("압력과 두께가 기둥 모델과 맞으면 합격 · 상태 relaxed", rc == 0 and k["pressure"]["status"] == "pass" and k["thickness"]["status"] == "pass" and m.get("state") == "relaxed", (msg, k))
    p = j.get("parts", [{}])[0]
    r.check("부품마다 압력 비와 두께 · 이력에도 풀린 두께", abs(p.get("pressure_ratio", 0) - 1.0) < 1e-3 and abs(p.get("thickness_mm", 0) - 0.412) < 1e-6 and abs(m["parts"][0]["relaxed_thickness_mm"] - 0.412) < 1e-6, (p, m.get("parts")))
    r.check("이력의 judge 칸에 판정이 든다", m.get("judge", {}).get("verdict") == "pass" and m.get("made_by", {}).get("tool") == "relaxjudge" and len(m.get("inputs", [])) > 5, m.get("inputs"))
    man["parts"][0].update(pressure_MPa={"min": 0.3, "p50": 0.3, "max": 0.3}, pressed_thickness_mm=0.45)
    rc, j, k, msg = go(files, conf, extra={"in.prestress.json": json.dumps(man)})
    m = r.json("judge.prestress.json")
    r.check("하나도 안 풀린 것처럼 어긋나면 5 · 상태는 그대로", rc == 5 and k["pressure"]["status"] == "fail" and k["thickness"]["status"] == "fail" and m.get("state") == "pressed" and m["judge"]["verdict"] == "fail", (msg, k))
    rc, j, k, msg = go(good, conf, extra=ex)
    r.check("dynain 이 없으면 두께를 재지 못한다 — 3", rc == 3 and k["thickness"]["status"] == "unknown", msg)

    print("H. 기준값 · 설정")
    slow = outputs(tau=8e-4)
    rc0 = go(slow)[0]
    rc1, j, k, msg = go(slow, CONF + "limits: {drift: 0.0005, force_change: 0.2}\n")
    r.check("기준값을 바꾸면 판정이 바뀌고 쓴 기준을 적는다", rc0 == 0 and rc1 == 5 and k["drift"]["status"] == "fail" and j["limits"]["drift"] == 0.0005 and j["limits"]["energy_ratio"] == 0.01, (rc0, rc1, msg))
    for name, conf_, word in (("모르는 키", CONF + "limits: {drfit: 1}\n", "drift"), ("results 가 없다", "output: judge.json\n", "results"), ("없는 폴더", CONF.replace("run", "gone"), "gone"),
                              ("0 인 기준", CONF + "limits: {drift: 0}\n", "0 보다"), ("출력을 덮는 자리", CONF.replace("judge.json", "run/glstat"), "glstat")):
        rc, j, k, msg = go(good, conf_)
        r.check("%s — 1 · 판정을 쓰지 않는다" % name, rc == 1 and word in msg and not j, (rc, msg))
    return r.done()


if __name__ == "__main__":
    sys.exit(main())
