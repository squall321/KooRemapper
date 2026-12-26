#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 6판)
#include "matswap.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IdAllocator.h"   // 인클루드 닫힘까지 센 최대값 · 못 본 자리 경고
#include "parser/MaterialIds.h"   // 재질 번호 공용 훑기(열 재질 · 덧붙임 카드 · 쌓인 묶음 — 2026-11-08)
#include "parser/DeckWriter.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "kw_util.h"
#include "optimize.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "assembly/ModelAssembler.h"
#include "parser/KFileReader.h"   // 번들 섹션 차수 검사의 요소 차수(F5-1)
#include <fstream>
#include <sstream>
#include <algorithm>
#include <limits>
#include <map>
#include <set>
#include <string>
#include <vector>
#include <stdexcept>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/matswap]]

using namespace KooRemapper;

// =====================================================================
// msw_* helpers
// =====================================================================

static std::string msw_idType(const std::string& name) {
    std::string u = kw_upper(name);
    if (u.size() >= 5 && u.substr(0,5) == "SECID") return "SECID";
    if (u.size() >= 4 && u.substr(0,4) == "HGID")  return "HGID";
    if (u.size() >= 4 && u.substr(0,4) == "LCID")  return "LCID";
    if (u.size() >= 3 && u.substr(0,3) == "MID")   return "MID";
    if (u.size() >= 3 && u.substr(0,3) == "PID")   return "PID";
    return "";
}

struct MswParam { char type; std::string name; int ivalue; };

struct MswBundle {
    std::vector<MswParam>     params;
    std::vector<std::string>  cards;  // all lines except *PARAMETER, *PART, *END
    int bundlePid=0, bundleSecid=0, bundleMid=0, bundleHgid=0;
};

struct MswPartInfo { int pid=0,secid=0,mid=0,hgid=0,dataLine=-1,w=10; };   // w — 그 *PART 블록의 칸 폭

// 모델 덱의 10 칸 카드 폭 — LONG(20 칸)이면 20. runMatswap 이 모델을 읽은 뒤 한 번 정한다. 번들(머리 없음)은 늘 10 이다(2026-11-22)
static int msw_cw = 10;


static int msw_resolveInt(const std::string& tok, const std::vector<MswParam>& params) {
    if (!tok.empty() && tok[0]=='&') {
        std::string nm = kw_upper(tok.substr(1));
        for (const auto& p : params) if (kw_upper(p.name)==nm) return p.ivalue;
        return 0;
    }
    try { return std::stoi(tok); } catch(...){ return 0; }
}

static MswBundle msw_parseBundle(const std::string& path) {
    MswBundle bnd;
    std::ifstream f(path);
    if (!f.is_open()) throw std::runtime_error("Cannot open bundle: " + path);
    KooRemapper::yamlSkipBOM(f);   // 맨 앞 BOM 은 건너뛴다 — 안 떼면 첫 `*PARAMETER` 가 키워드로 안 읽혀 번들 값이 통째로 빠진다

    enum Sec { OTHER, PARAM, PART } sec = OTHER;
    bool partTitle=false, partData=false;
    std::string ln;

    while (std::getline(f, ln)) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) { if (sec==OTHER) bnd.cards.push_back(ln); continue; }

        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            if (up=="*PARAMETER" || up.rfind("*PARAMETER_",0)==0 || up.rfind("*PARAMETER ",0)==0)
                { sec=PARAM; continue; }
            if (up=="*PART")
                { sec=PART; partTitle=false; partData=false; continue; }
            if (up=="*END") { sec=OTHER; continue; }
            sec=OTHER;
            bnd.cards.push_back(ln);
            continue;
        }
        if (tr[0]=='$') { if (sec==OTHER) bnd.cards.push_back(ln); continue; }

        if (sec==PARAM) {
            auto toks = kw_tok10(ln);
            for (size_t i=0; i+1<toks.size(); i+=2) {
                const auto& nf = toks[i];
                if (nf.size() < 2) continue;
                MswParam p;
                p.type  = (char)std::toupper((unsigned char)nf[0]);
                p.name  = kw_trim(nf.substr(1));
                p.ivalue = 0;
                if (p.name.empty()) continue;
                try {
                    if      (p.type=='I') p.ivalue = std::stoi(toks[i+1]);
                    else if (p.type=='R') p.ivalue = (int)std::stod(toks[i+1]);
                } catch(...) {}
                bnd.params.push_back(p);
            }
        } else if (sec==PART) {
            if (!partTitle) { partTitle=true; continue; }
            if (!partData) {
                auto toks = kw_tok10(ln);
                // PID SECID MID 3필드만 쓴 PART 도 허용 (EOSID·HGID 생략 = 0)
                if (toks.size()>=3) {
                    bnd.bundlePid   = msw_resolveInt(toks[0], bnd.params);
                    bnd.bundleSecid = msw_resolveInt(toks[1], bnd.params);
                    bnd.bundleMid   = msw_resolveInt(toks[2], bnd.params);
                    if (toks.size()>=5 && !toks[4].empty())
                        bnd.bundleHgid = msw_resolveInt(toks[4], bnd.params);
                }
                partData=true;
            }
        } else {
            bnd.cards.push_back(ln);
        }
    }
    return bnd;
}

// *PART(· _TITLE) 줄인가 — 폭 접미사 · 꼬리글을 떼고 보고, 그 블록의 칸 폭을 cw 에 준다(조립기 `mw_partKw` 와 같다 · 2026-12-22)
static bool msw_partKw(const std::string& kwLine, int& cw) {
    cw = kw_cardWidth(kwLine, msw_cw);
    const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(kwLine));
    return kw == "*PART" || kw == "*PART_TITLE";
}

// *PART 카드 줄인가 — 첫 칸(PID)이 양수(카드 뒤 떠돌이 빈 줄 · 글 줄은 카드가 아니다 — 조립기 `mw_cardPid` 와 같다)
static bool msw_cardPid(const std::vector<std::string>& toks) {
    try { return !toks.empty() && std::stoi(toks[0]) > 0; } catch (...) { return false; }
}

static int msw_scanMaxId(const std::vector<std::string>& lines,
                          const std::string& prefix) {
    int maxId=0, cw=msw_cw;
    bool active=false; bool hasTitle=false; bool titleDone=false;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) { if (active) titleDone=true; continue; }   // 제목 자리의 빈 줄은 빈 제목
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            if (up.rfind(prefix,0)==0) {
                active=true;
                hasTitle=(up.find("_TITLE")!=std::string::npos);
                titleDone=!hasTitle;
                cw=kw_cardWidth(ln, msw_cw);
            } else { active=false; }
            continue;
        }
        if (!active || tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = kw_tok10(ln, cw);
        if (!toks.empty()) { try { int id=std::stoi(toks[0]); if(id>maxId) maxId=id; } catch(...){} }
        active=false;
    }
    return maxId;
}

static MswPartInfo msw_getPartInfo(const std::vector<std::string>& lines, int targetPid) {
    MswPartInfo info;
    bool inPart=false; bool titleDone=false; int cw=msw_cw;
    for (int i=0; i<(int)lines.size(); ++i) {
        std::string tr = kw_trim(lines[i]);
        if (tr.empty()) { if (inPart) titleDone=true; continue; }   // 제목 자리의 빈 줄은 빈 제목
        if (KooRemapper::deckscan::isKeywordLine(lines[i])) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            inPart=msw_partKw(lines[i], cw); titleDone=false; continue;
        }
        if (!inPart || tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = kw_tok10(lines[i], cw);
        // PID SECID MID 3필드만 쓴 PART 도 허용 (generate box 출력 등). EOSID·HGID 생략 = 0
        if (toks.size()>=3) {
            try {
                int pid=std::stoi(toks[0]);
                if (pid==targetPid) {
                    info.pid=pid; info.secid=std::stoi(toks[1]);
                    info.mid=std::stoi(toks[2]);
                    info.hgid=(toks.size()>=5 && !toks[4].empty()) ? std::stoi(toks[4]) : 0;
                    info.dataLine=i; info.w=cw; return info;
                }
            } catch(...) {}
        }
        if (msw_cardPid(toks)) titleDone=false;
    }
    return info;
}

static bool msw_isShared(const std::vector<std::string>& lines,
                          int fieldIdx, int targetId, int excludePid) {
    bool inPart=false; bool titleDone=false; int cw=msw_cw;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) { if (inPart) titleDone=true; continue; }   // 제목 자리의 빈 줄은 빈 제목
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            inPart=msw_partKw(ln, cw); titleDone=false; continue;
        }
        if (!inPart || tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = kw_tok10(ln, cw);
        if ((int)toks.size()>fieldIdx) {
            try {
                int pid=std::stoi(toks[0]);
                if (pid==excludePid) { titleDone=false; continue; }
                if (std::stoi(toks[fieldIdx])==targetId) return true;
            } catch(...) {}
        }
        if (msw_cardPid(toks)) titleDone=false;
    }
    return false;
}

static std::string msw_resolveLine(const std::string& line,
        const std::vector<std::pair<std::string,int>>& sortedRemap) {
    std::string r = line;
    for (const auto& kv : sortedRemap) {
        std::string pat = "&" + kv.first;
        int patLen = (int)pat.size();
        std::string val = std::to_string(kv.second);
        std::string repl = ((int)val.size()<=patLen)
            ? std::string(patLen-(int)val.size(),' ')+val : val;
        size_t pos=0;
        while ((pos=r.find(pat,pos))!=std::string::npos) {
            r.replace(pos,patLen,repl);
            pos+=repl.size();
        }
    }
    return r;
}

// 칸 폭 · 쉼표 줄은 `kw_setField` 가 맡는다(LONG · `+` 블록이면 w 20)
static std::string msw_updatePartLine(const std::string& ln, int w,
                                       int newSecid, int newMid, int newHgid) {
    std::string r = kw_setField(ln, w, w, std::to_string(newSecid));
    r = kw_setField(r, 2*w, w, std::to_string(newMid));
    return kw_setField(r, 4*w, w, std::to_string(newHgid));
}

// =====================================================================
// runMatswap — legacy positional-args interface
// =====================================================================

int runMatswap(const std::string& modelFile, const std::string& bundleFile,
               int targetPid, const std::string& outputFile,
               ConsoleOutput& console) {

    console.println("[matswap] Model  : " + modelFile);
    console.println("[matswap] Bundle : " + bundleFile);
    console.println("[matswap] Target PID: " + std::to_string(targetPid));
    // ★쓰기 관문(2026-11-07 · output_guard) — 옛 위치 인자 꼴(설정 없음)의 산출이 모델 · 그 인클루드 · 번들과 같은 파일이면 열기 전에 거절한다
    {
        auto reads = KooRemapper::output_guard::modelInputs(modelFile);
        reads.push_back({bundleFile, "재질 번들"});
        if (KooRemapper::output_guard::refuse("matswap", {outputFile}, reads, console)) return 1;
    }

    // 1. Read model
    std::vector<std::string> modelLines;
    {
        std::ifstream f(modelFile);
        if (!f.is_open()) { console.error("Cannot open model: " + modelFile); return 1; }
        KooRemapper::yamlSkipBOM(f);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        for (std::string ln; std::getline(f,ln); ) {
            if (!ln.empty() && ln.back()=='\r') ln.pop_back();   // 쓰기(DeckWriter)가 되붙인다 — 예전엔 짧은 *PART 카드의 줄 가운데 CR 이 남았다
            modelLines.push_back(ln);
        }
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelFile); !w.empty()) console.warning("[matswap] " + w);
    msw_cw = KooRemapper::deckFieldWidth(modelLines) >= 20 ? 20 : 10;   // 모델 덱의 10 칸 카드 폭

    // 인클루드 닫힘을 읽어 그 안의 번호까지 센다(2026-10-16) — 못 본 자리만 말한다.
    const auto inclClosure = KooRemapper::include_closure::read(modelFile, modelLines);
    KooRemapper::ids::warnGaps(console, inclClosure, "그 안의 재질·이력변수·곡선·섹션 번호와 겹칠 수 있습니다");

    // 2. Parse bundle
    MswBundle bundle;
    try { bundle = msw_parseBundle(bundleFile); }
    catch (const std::exception& e) { console.error(std::string(e.what())); return 1; }

    console.println("[matswap] Bundle cards: " + std::to_string(bundle.cards.size()) +
                    "  params: " + std::to_string(bundle.params.size()));
    console.println("[matswap] Bundle PART -> MID=" + std::to_string(bundle.bundleMid) +
                    " SECID=" + std::to_string(bundle.bundleSecid) +
                    " HGID=" + std::to_string(bundle.bundleHgid));

    // 3. Get target PART info
    MswPartInfo tp = msw_getPartInfo(modelLines, targetPid);
    if (tp.dataLine < 0) {
        console.error("PID " + std::to_string(targetPid) + " not found in model");
        return 1;
    }
    console.println("[matswap] Current PART " + std::to_string(targetPid) +
                    " -> MID=" + std::to_string(tp.mid) +
                    " SECID=" + std::to_string(tp.secid) +
                    " HGID=" + std::to_string(tp.hgid));

    // 3b. ★번들 섹션의 차수가 파트 요소의 차수와 다르면 rc 1(사용자 결정 F5-1 (가) · 2026-12-12 — YAML 꼴 · assemble 과 같은 함수) — 고치기 전에
    {
        std::string bkw;
        int bef = 0;
        if (KooRemapper::ModelAssembler::matswapBundleSection(bundle.cards, bundle.bundleSecid,
                [&](const std::string& t) { return msw_resolveInt(t, bundle.params); }, bkw, bef)) {
            int kind = -1;
            const int bord = KooRemapper::ModelAssembler::matswapSectionOrder(bkw, bef, kind);
            if (bord != 0) {
                KooRemapper::Mesh mesh;
                try {
                    KooRemapper::KFileReader reader;
                    mesh = reader.readFile(modelFile);
                } catch (const std::exception& e) {
                    console.error("matswap: 모델의 요소를 읽지 못했다 — " + std::string(e.what()));
                    return 1;
                }
                std::map<int, KooRemapper::ModelAssembler::OrderTally> tallies;
                KooRemapper::ModelAssembler::matswapTallyMesh(mesh, targetPid, kind, tallies[targetPid]);
                const std::string why = KooRemapper::ModelAssembler::matswapOrderRefusal(tallies, bef, bord);
                if (!why.empty()) { console.error(why); return 1; }
            }
        }
    }

    // 4. Check which IDs are shared with other PARTs
    bool hgidShared  = msw_isShared(modelLines, 4, tp.hgid,  targetPid);
    bool secidShared = msw_isShared(modelLines, 1, tp.secid, targetPid);
    // COMPOSITE 층이 그 MID 를 가리키면 쓰이는 것이다 — 지우면 층 카드가 없는 재질을 가리킨다(D17 · 2026-12-04)
    bool midShared   = msw_isShared(modelLines, 2, tp.mid,   targetPid) || KooRemapper::compositePlyMids(modelLines).count(tp.mid) > 0;
    console.println("[matswap] ID sharing -> MID:" + std::string(midShared?"shared":"orphan") +
                    "  SECID:" + std::string(secidShared?"shared":"orphan") +
                    "  HGID:" + std::string(hgidShared?"shared":"orphan"));

    // 5. Scan model for max IDs (for new ID allocation) — 주 덱과 인클루드 파일마다 같은 훑기
    auto scanMax = [&](const char* prefix) {
        return KooRemapper::ids::maxOverClosure(modelLines, inclClosure,
            [prefix](const std::vector<std::string>& L) { return msw_scanMaxId(L, prefix); });
    };
    // HGID · SECID 는 쌓인 묶음까지(조립기와 같은 가르기 — 3차 3판 L-10). 첫 묶음만 세면 쌓인 이웃의 번호를 놓쳐 번들 카드가 그 번호를
    // 다시 받았다(옛 블록을 통째로 지운 뒤 다른 파트가 그 번호로 번들 섹션을 조용히 가리켰다)
    int maxHGID  = std::max(scanMax("*HOURGLASS"), KooRemapper::ids::maxOverClosure(modelLines, inclClosure,
        [](const std::vector<std::string>& L) { return KooRemapper::ModelAssembler::hourglassIdTop(L); }));
    std::string unknownCurve;   // 값을 모르는 곡선 번호
    std::vector<const std::vector<std::string>*> deckFiles{&modelLines};
    for (const auto& f : inclClosure.files) deckFiles.push_back(&f.lines);
    const std::set<int> curves = KooRemapper::ModelAssembler::curveIds(deckFiles, unknownCurve);   // 표 · 함수까지
    const int curveTop = curves.empty() ? 0 : *curves.rbegin();
    int maxLCID  = curveTop;
    int maxSECID = std::max(scanMax("*SECTION"), KooRemapper::ids::maxOverClosure(modelLines, inclClosure,
        [](const std::vector<std::string>& L) { return KooRemapper::ModelAssembler::sectionIdTop(L); }));
    // MID 는 공용 재질 훑기로 센다 — 열 재질의 TMID · `*MAT_ADD_*` 의 첫 칸(MID · PID)은 MID 가 아니고, 쌓인 재질 묶음은 센다(11-08 (d) ·
    // 예전 `*MAT_` 첫 카드 셈은 TMID 로 커서를 올리고 쌓인 둘째 MID 를 다시 냈다)
    int maxMID   = KooRemapper::ids::maxOverClosure(modelLines, inclClosure,
                                                    [](const std::vector<std::string>& L) { return KooRemapper::matids::maxId(L); });
    console.println("[matswap] Model max IDs -> HGID=" + std::to_string(maxHGID) +
                    " LCID=" + std::to_string(maxLCID) +
                    " SECID=" + std::to_string(maxSECID) +
                    " MID=" + std::to_string(maxMID));

    // 5b. 다른 파트가 쓰지 않는 옛 MID — 그 MID 의 **구조 재질 정의만** 지운다(11-08 (a)). 같은 번호 TMID 의 열 재질 · PID 꼴 덧붙임
    //     (`*MAT_ADD_THERMAL_EXPANSION` 등) · 같은 블록에 쌓인 다른 재질은 다른 번호 공간이거나 다른 재질이다 — 예전엔 첫 칸이 그 MID 인
    //     `*MAT_` 블록을 다 지워 그것들이 사라졌다. 번들 재질은 그 번호를 다시 받는다(MID 꼴 덧붙임 — EROSION · GISSMO … — 은 그 번호에
    //     남아 새 재질에 붙는다 · matdb 와 같다). 지운 뒤에도 그 번호가 쓰이면(길이를 모르는 블록에 쌓였다 · 인클루드에도 있다) 다시 주지
    //     않고 새 번호를 낸다 — 같은 MID 가 둘이 된다
    bool reuseMid = false;
    if (!midShared && tp.mid > 0) {
        const auto rm = KooRemapper::matids::removeDefinition(modelLines, tp.mid);
        bool inIncl = false;
        for (const auto& f : inclClosure.files)
            if (KooRemapper::matids::inUse(f.lines).count(tp.mid)) inIncl = true;
        reuseMid = !rm.stillUsed && !inIncl;
        console.println("[matswap] Removed *MAT_ MID=" + std::to_string(tp.mid) + " (구조 재질 정의 " + std::to_string(rm.sets) +
                        " — 열 재질 · 덧붙임 카드 · 쌓인 다른 재질은 둔다)");
        if (!reuseMid)
            console.warning("[matswap] MID " + std::to_string(tp.mid) + " 이 지운 뒤에도 쓰인다(" +
                            (inIncl ? std::string("인클루드") : std::string("묶음을 못 가른 재질 블록")) +
                            ") — 번들 재질에 새 MID 를 준다");
    }

    // 6. Build remap table: &PARAM_NAME -> new integer value
    std::map<std::string,int> remap;
    // 새 번호 — 정수 상한이면 올리지 않고 까닭을 적어 쓰지 않는다(2026-11-22 · 예전엔 `++최대값` 이 넘쳐 음수 SECID 를 냈다)
    std::string idWhy;
    auto bump = [&](int& c, const char* what) -> int {
        if (c >= std::numeric_limits<int>::max()) {
            if (idWhy.empty()) idWhy = KooRemapper::ids::limitWhy(what, (long long)c + 1);
            return c;
        }
        return ++c;
    };
    for (const auto& p : bundle.params) {
        if (p.type!='I' && p.type!='R') continue;
        std::string idt = msw_idType(p.name);
        int newVal;
        if      (idt=="HGID")  newVal = bump(maxHGID, "HGID");
        else if (idt=="LCID")  newVal = bump(maxLCID, "LCID");
        else if (idt=="SECID") newVal = bump(maxSECID, "섹션 번호");
        else if (idt=="MID")   newVal = reuseMid ? tp.mid : bump(maxMID, "재질 번호");
        else if (idt=="PID")   continue;
        else                   newVal = p.ivalue;
        remap[p.name] = newVal;
        console.println("[matswap]   &" + p.name + " (" + idt + ") " +
                        std::to_string(p.ivalue) + " -> " + std::to_string(newVal));
    }

    if (!idWhy.empty()) {
        console.error("[matswap] " + idWhy + " — 출력 파일을 쓰지 않았습니다");
        return 1;
    }
    if (!unknownCurve.empty() && maxLCID > curveTop) console.warning("[matswap] " + KooRemapper::ModelAssembler::curveIdDoubt(unknownCurve, curveTop + 1, maxLCID));
    // Sort by name length descending to avoid prefix collisions
    std::vector<std::pair<std::string,int>> sortedRemap(remap.begin(), remap.end());
    std::sort(sortedRemap.begin(), sortedRemap.end(),
              [](const auto& a, const auto& b){ return a.first.size() > b.first.size(); });

    // 7. Resolve bundle cards
    std::vector<std::string> resolvedCards;
    for (const auto& c : bundle.cards)
        resolvedCards.push_back(msw_resolveLine(c, sortedRemap));

    // 8. Remove orphaned old cards from model
    //    그 번호의 **묶음만** 지운다(3차 3판 L-10 — 예전엔 첫 묶음이 같으면 블록을 통째로 지워 쌓인 다른 파트의 섹션 · 모래시계를 잃었다)
    if (!hgidShared  && tp.hgid >0) {
        int kept = 0;
        const int n = KooRemapper::ModelAssembler::removeHourglassSets(modelLines, tp.hgid, kept);
        if (n > 0) console.println("[matswap] Removed *HOURGLASS HGID=" + std::to_string(tp.hgid) + " (묶음 " + std::to_string(n) + ")");
        if (kept > 0) console.warning("[matswap] *HOURGLASS HGID=" + std::to_string(tp.hgid) + " 은 줄 수를 모르는 묶음이라 지우지 않았다");
    }
    if (!secidShared && tp.secid>0) {
        int kept = 0;
        const int n = KooRemapper::ModelAssembler::removeSectionSets(modelLines, tp.secid, kept);
        if (n > 0) console.println("[matswap] Removed *SECTION SECID=" + std::to_string(tp.secid) + " (묶음 " + std::to_string(n) + ")");
        if (kept > 0) console.warning("[matswap] *SECTION SECID=" + std::to_string(tp.secid) + " 은 줄 수를 모르는 묶음이라 지우지 않았다(쌓인 이웃을 잃지 않게)");
    }

    // 9. Update target PART data line with new IDs
    int newSecid=tp.secid, newMid=tp.mid, newHgid=tp.hgid;
    for (const auto& p : bundle.params) {
        if (!remap.count(p.name)) continue;
        std::string idt = msw_idType(p.name);
        if (idt=="SECID") newSecid = remap.at(p.name);
        if (idt=="MID")   newMid   = remap.at(p.name);
        if (idt=="HGID")  newHgid  = remap.at(p.name);
    }
    MswPartInfo tp2 = msw_getPartInfo(modelLines, targetPid);
    if (tp2.dataLine >= 0) {
        modelLines[tp2.dataLine] = msw_updatePartLine(modelLines[tp2.dataLine], tp2.w,
                                                      newSecid, newMid, newHgid);
        console.println("[matswap] Updated PART " + std::to_string(targetPid) +
                        " -> SECID=" + std::to_string(newSecid) +
                        " MID=" + std::to_string(newMid) +
                        " HGID=" + std::to_string(newHgid));
    }

    // 10. Insert resolved bundle cards just before the first *END — 공용 첫 *END 찾기(1열 규칙 · 들여쓴 「  *END」 는 끝이 아니다)
    KooRemapper::widenGeneratedCards(resolvedCards, KooRemapper::deckFieldWidth(modelLines));   // 번들 카드는 표준 폭 — LONG 덱이면 20 칸으로
    std::vector<std::string> output = modelLines;
    output.insert(output.begin() + static_cast<std::ptrdiff_t>(KooRemapper::deckscan::firstEndLine(output)),
                  resolvedCards.begin(), resolvedCards.end());

    // 11. Write output file
    {
        KooRemapper::DeckWriter fout_w(outputFile, KooRemapper::deck_newline::detect(modelFile));
        if (!fout_w.ok()) { console.error("Cannot write: " + outputFile); return 1; }
        std::ostream& fout = fout_w.stream();
        for (const auto& ln : output) fout << ln << "\n";
        fout_w.close();
    }
    console.println("[matswap] Done -> " + outputFile);
    return 0;
}

// =====================================================================
// runMatswapYaml — YAML-based interface (multiple swaps + optimize)
// =====================================================================

int runMatswapYaml(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("matswap", tabLine));
            return 1;
        }
    }
    // Simple YAML parser for matswap config
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    // Config directory for relative paths
    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    auto trim = [](const std::string& s) -> std::string {
        size_t a=0, b=s.size();
        while (a<b && std::isspace((unsigned char)s[a])) ++a;
        while (b>a && std::isspace((unsigned char)s[b-1])) --b;
        return s.substr(a,b-a);
    };
    auto countIndent = [](const std::string& s) -> int {
        int n=0; while (n<(int)s.size() && s[n]==' ') ++n; return n;
    };
    // 예전엔 따옴표를 떼지 않아 output: "x.k" 가 '"x.k".k', bundle: "rubber.k" 가 Cannot open bundle 이었다
    // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
    //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
    auto stripQuotes = [](const std::string& s) -> std::string {
        return KooRemapper::yamlDecodeQuotedScalar(s);
    };

    // PID · MID 칸은 값 전체가 정수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 'pid:'/'mid:' 를
    //   std::stoi 로 읽어 앞머리 수만 받았고(「5,0」 → 5), 목록 칸(pids · mids · 블록 목록)은 못 읽는 칸을 말없이 버렸다(「[1, 2x]」 → [1])
    auto parseId = [&](const std::string& key, const std::string& v, std::vector<int>& out) {
        out = { KooRemapper::yamlInt(key, v) };
    };
    auto parseIL = [&](const std::string& key, const std::string& v, std::vector<int>& out) {
        std::string lv=v;
        if (!lv.empty()&&lv.front()=='[') lv=lv.substr(1);
        if (!lv.empty()&&lv.back()==']') lv.pop_back();
        std::istringstream ss(lv); std::string tok;
        while (std::getline(ss,tok,',')) { std::string t=trim(tok); if(!t.empty()) out.push_back(KooRemapper::yamlInt(key, t)); }
    };

    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    std::string optimizeMode;
    double optimizeTssfac = 0.67;
    std::string optimizeAnalysisType;
    std::vector<MatswapOperation> swaps;
    bool inSwapsList = false;
    int swapsIndent = 0;
    bool inSwapItem = false;
    int swapItemIndent = 0;
    std::vector<int>* blockList = nullptr;  // 값 없는 'pids:'/'mids:' 다음 '- 1' 줄들이 채울 목록
    std::string blockKey;                   // 그 목록의 키(pids · mids) — 못 읽는 칸의 글에 쓴다
    // D12(2026-12-03) — 맨 위 키와 swaps[] 항목 키(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("matswap", {"model", "flatten_includes", "output", "swaps", "bundle", "pid", "pids", "mid", "mids",
                                               "swap_all", "optimize", "tssfac", "analysis_type"});
    KooRemapper::YamlKeyGuard swapG("matswap", {"bundle", "swap_all", "pid", "pids", "mid", "mids"});

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        std::string tr = trim(ln);
        if (tr.empty() || tr[0]=='#') continue;

        int indent = countIndent(ln);

        // 'pids:'/'mids:' 아래 '- 1' 블록 목록 — 예전엔 이 줄을 새 swap 항목으로 세어
        // 'Swaps : 3' 이 되고 정작 첫 항목은 'no target PIDs' 로 끝났다
        if (blockList && tr[0]=='-' && (!inSwapItem || indent > swapItemIndent)) {
            std::string t = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(1))));
            if (!t.empty()) blockList->push_back(KooRemapper::yamlInt(blockKey, t));
            continue;
        }
        blockList = nullptr;

        // New swap item
        if (inSwapsList && indent > swapsIndent && tr[0]=='-') {
            swaps.push_back(MatswapOperation{});
            inSwapItem = true;
            swapItemIndent = indent;
            std::string rest = trim(tr.substr(1));
            size_t cp = rest.find(':');
            if (cp != std::string::npos) {
                std::string key = trim(rest.substr(0,cp));
                std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(rest.substr(cp+1))));
                if (key=="bundle") swaps.back().bundleFile = val;
                else if (key=="swap_all") swaps.back().swapAll = (val=="true"||val=="yes"||val=="1");
                else if (key=="pid")  parseId("pid", val, swaps.back().pids);
                else if (key=="pids") { parseIL("pids", val, swaps.back().pids); if (val.empty()) { blockList = &swaps.back().pids; blockKey = "pids"; } }
                else if (key=="mid")  parseId("mid", val, swaps.back().mids);
                else if (key=="mids") { parseIL("mids", val, swaps.back().mids); if (val.empty()) { blockList = &swaps.back().mids; blockKey = "mids"; } }
                else if (auto m = swapG.check(key, "swaps[] 항목"); !m.empty()) console.warning(m);   // D12
            }
            continue;
        }

        // Sub-keys of current swap item
        if (inSwapItem && !swaps.empty() && indent > swapItemIndent) {
            size_t cp = tr.find(':');
            if (cp != std::string::npos) {
                std::string key = trim(tr.substr(0,cp));
                std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));
                if (key=="bundle") swaps.back().bundleFile = val;
                else if (key=="swap_all") swaps.back().swapAll=(val=="true"||val=="yes"||val=="1");
                else if (key=="pid")  parseId("pid", val, swaps.back().pids);
                else if (key=="pids") { parseIL("pids", val, swaps.back().pids); if (val.empty()) { blockList = &swaps.back().pids; blockKey = "pids"; } }
                else if (key=="mid")  parseId("mid", val, swaps.back().mids);
                else if (key=="mids") { parseIL("mids", val, swaps.back().mids); if (val.empty()) { blockList = &swaps.back().mids; blockKey = "mids"; } }
                else if (auto m = swapG.check(key, "swaps[] 항목"); !m.empty()) console.warning(m);   // D12
            }
            continue;
        }

        // Exit lists if indent drops
        if (inSwapsList && indent <= swapsIndent) { inSwapsList=false; inSwapItem=false; }

        // Top-level keys
        size_t cp = tr.find(':');
        if (cp != std::string::npos) {
            std::string key = trim(tr.substr(0,cp));
            std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));
            if      (key=="model")  modelFile  = val;
            else if (key=="flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key=="output") outputFile = val;
            else if (key=="swaps")  { inSwapsList=true; swapsIndent=indent; }
            else if (key=="bundle") {
                if (swaps.empty()) swaps.push_back(MatswapOperation{});
                swaps.back().bundleFile = val;
            }
            else if (key=="pid") {
                if (swaps.empty()) swaps.push_back(MatswapOperation{});
                parseId("pid", val, swaps.back().pids);
            }
            else if (key=="pids") {
                if (swaps.empty()) swaps.push_back(MatswapOperation{});
                parseIL("pids", val, swaps.back().pids);
                if (val.empty()) { blockList = &swaps.back().pids; blockKey = "pids"; }
            }
            else if (key=="mid") {
                if (swaps.empty()) swaps.push_back(MatswapOperation{});
                parseId("mid", val, swaps.back().mids);
            }
            else if (key=="mids") {
                if (swaps.empty()) swaps.push_back(MatswapOperation{});
                parseIL("mids", val, swaps.back().mids);
                if (val.empty()) { blockList = &swaps.back().mids; blockKey = "mids"; }
            }
            else if (key=="swap_all") {
                if (swaps.empty()) swaps.push_back(MatswapOperation{});
                swaps.back().swapAll = (val=="true"||val=="yes"||val=="1");
            }
            else if (key=="optimize")       optimizeMode = val;
            else if (key=="tssfac")         { optimizeTssfac = KooRemapper::yamlReal("tssfac", val); }   // 값 전체가 수(Q3 · U4)
            else if (key=="analysis_type")  optimizeAnalysisType = val;
            else if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12
        }
    }

    if (modelFile.empty())  { console.error("matswap YAML: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("matswap YAML: 'output' not specified"); return 1; }
    if (swaps.empty())      { console.error("matswap YAML: no swaps defined");        return 1; }

    // configDir 는 bundle 에만 쓰여, 저장소 루트에서 'matswap examples/matswap/01_single_pid.yaml' 을
    // 돌리면 model/output 이 현재 폴더 기준이라 모델을 못 찾았다 — optimize 와 같게 YAML 폴더 기준으로 푼다
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    modelFile  = resolvePath(modelFile);
    outputFile = resolvePath(outputFile);

    console.println("[matswap] Model  : " + modelFile);
    console.println("[matswap] Output : " + outputFile);
    console.println("[matswap] Swaps  : " + std::to_string(swaps.size()));

    ModelAssembler assembler;
    assembler.noteInput(yamlFile, "설정 YAML");   // 쓰기 관문(writeOutput)이 output 과 견준다(2026-11-07)
    assembler.setFlattenIncludes(flattenIncludes);
    if (!assembler.loadBaseModel(modelFile)) {
        console.error(assembler.getErrorMessage()); return 1;
    }

    for (size_t i=0; i<swaps.size(); ++i) {
        console.println("[matswap] --- Swap " + std::to_string(i+1) + "/" + std::to_string(swaps.size()) + " ---");
        if (!assembler.applyMatswap(swaps[i], configDir)) {
            console.error(assembler.getErrorMessage()); return 1;
        }
        for (const auto& msg : assembler.infoMessages) console.println(msg);
        assembler.infoMessages.clear();
    }

    // writeOutput appends ".k" - strip trailing ".k" from outputFile if present
    std::string outputPrefix = outputFile;
    if (outputPrefix.size() >= 2 &&
        outputPrefix.substr(outputPrefix.size()-2) == ".k") {
        outputPrefix = outputPrefix.substr(0, outputPrefix.size()-2);
    }

    if (!assembler.writeOutput(outputPrefix)) {
        console.error(assembler.getErrorMessage()); return 1;
    }
    console.println("[matswap] Done -> " + outputPrefix + ".k");

    // Apply optimize if specified
    if (!optimizeMode.empty()) {
        console.println("");
        console.println("[optimize] Applying '" + optimizeMode + "' optimization...");

        OptimizeConfig optCfg;
        optCfg.mode = optimizeMode;
        optCfg.tssfac = optimizeTssfac;
        optCfg.analysisType = optimizeAnalysisType;
        for (const auto& sw : swaps) {
            for (int pid : sw.pids) optCfg.pids.push_back(pid);
        }

        std::string outputPath = outputPrefix + ".k";
        // 이 op 은 **자기 입력 파일을 덮어쓴다** — 개행은 덮어쓰기 전에 봐 둬야 한다.
        const KooRemapper::DeckNewline outNl = KooRemapper::deck_newline::detect(outputPath);
        std::vector<std::string> lines;
        {
            std::ifstream fin(outputPath);
            if (!fin.is_open()) { console.error("Cannot re-read: " + outputPath); return 1; }
            std::string l;
            while (std::getline(fin, l)) {
                if (!l.empty() && l.back()=='\r') l.pop_back();
                lines.push_back(l);
            }
        }

        std::vector<std::string> msgs;
        if (optCfg.mode == "rubber") {
            msgs = opt_applyRubber(lines, optCfg);
        } else {
            console.error("Unknown optimize mode: " + optCfg.mode);
            return 1;
        }
        for (const auto& m : msgs) console.println(m);

        {
            KooRemapper::DeckWriter fout_w(outputPath, outNl);
            if (!fout_w.ok()) { console.error("Cannot write: " + outputPath); return 1; }
            std::ostream& fout = fout_w.stream();
            for (const auto& l : lines) fout << l << "\n";
            fout_w.close();
        }
        console.println("[optimize] Done -> " + outputPath);
    }

    return 0;
}
