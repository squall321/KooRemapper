// 솔버 내보내기 대상 등록 — 대상을 더할 때 고치는 자리는 여기 한 줄이다. 이름 짓기 도우미도 여기 둔다
#include "export/ExportTarget.h"

#include "core/Element.h"   // topo::faceKey — 면 열쇠 정본

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cstdio>
#include <map>
#include <unordered_map>
#include <unordered_set>

namespace KooRemapper {
namespace solver_export {

const std::vector<const Target*>& targets() {
    static const std::vector<const Target*> t = {&abaqusTarget(), &ansysTarget(), &gmshTarget(), &openradiossTarget()};
    return t;
}

const Target* findTarget(const std::string& name) {
    for (const Target* t : targets())
        if (name == t->name) return t;
    return nullptr;
}

std::string modelOnlyWhy(const Model& m) {
    if (!m.deck.analysisUnread.empty()) return "해석 종류를 정하는 칸(" + m.deck.analysisUnread + ")을 읽지 못했다. 모델만 옮겼다";
    return "이 대상은 이 해석 종류를 풀지 못한다. 모델만 옮겼다";
}

bool modelOnly(const Target& t, const Model& m) { return std::find(t.cannot.begin(), t.cannot.end(), m.deck.analysis) != t.cannot.end(); }

std::string safeName(const std::string& prefix, int id, const std::string& title, size_t maxLen) {
    std::string out = prefix + std::to_string(id);
    std::string tail;
    for (char ch : title) {
        const unsigned char u = static_cast<unsigned char>(ch);
        if (u < 0x80 && std::isalnum(u)) tail += ch;
        else if (!tail.empty() && tail.back() != '_') tail += '_';
    }
    while (!tail.empty() && tail.back() == '_') tail.pop_back();
    if (tail.empty()) return out;
    out += '_' + tail;
    if (out.size() > maxLen) out.resize(maxLen);
    while (out.back() == '_') out.pop_back();
    return out;
}

std::string setName(const Set& s, size_t maxLen) {
    const char* head = "SET";
    switch (s.kind) {
        case Set::Kind::Node:     head = "NSET"; break;
        case Set::Kind::Part:     head = "PSET"; break;
        case Set::Kind::Segment:  head = "SEG"; break;
        case Set::Kind::Solid:    head = "ESET_SOLID"; break;
        case Set::Kind::Shell:    head = "ESET_SHELL"; break;
        case Set::Kind::Beam:     head = "ESET_BEAM"; break;
        case Set::Kind::TShell:   head = "ESET_TSHELL"; break;
        case Set::Kind::Discrete: head = "ESET_DISCRETE"; break;
        case Set::Kind::Other:    break;
    }
    return safeName(head, s.id, s.title, maxLen);
}

bool elementSetFamily(Set::Kind k, Family& f) {
    switch (k) {
        case Set::Kind::Solid:    f = Family::Solid; return true;
        case Set::Kind::Shell:    f = Family::Shell; return true;
        case Set::Kind::Beam:     f = Family::Beam; return true;
        case Set::Kind::TShell:   f = Family::TShell; return true;
        case Set::Kind::Discrete: f = Family::Discrete; return true;
        default: return false;
    }
}

std::string otherFormulation(const Section& s) {
    if (s.keyword.rfind("*SECTION_SOLID", 0) != 0) return std::string();
    const char* what = nullptr;
    switch (s.elform) {                                              // Vol_I *SECTION_SOLID ELFORM
        case 5: case 6: case 7: case 11: case 12: what = "ALE · 오일러 정식"; break;
        case 8: case 14: what = "음향 정식"; break;
        case 41: case 42: case 43: case 45: case 47: what = "무요소 정식(EFG · SPG)"; break;
        case 48: what = "페리다이나믹스 정식"; break;
        default: return std::string();
    }
    return std::string(what) + "은 옮기지 않았다 — 요소는 여느 연속체 요소로 냈다(ELFORM " + std::to_string(s.elform) + ")";
}

void ledgerNodes(Ledger& led, const Model& m) {
    std::map<int, size_t> kept;
    for (const Node& n : m.nodes) ++kept[n.block];
    for (size_t b = 0; b < m.deck.blocks.size(); ++b) {
        if (m.deck.blocks[b].keyword != "*NODE") continue;
        const int bi = static_cast<int>(b);
        const size_t n = kept[bi];
        led.wrote(bi, n);
        if (m.deck.blocks[b].items > n) led.leave(bi, Cls::Approx, "", m.deck.blocks[b].items - n);   // 두 번 적은 번호의 앞 정의 — 까닭은 읽는 쪽이 붙였다
    }
}

void ledgerSet(Ledger& led, const Set& s, size_t missing, size_t total, const std::string& missingWhat) {
    for (int b : s.blocks) {
        if (missing == total) { led.mark(b, Cls::Dropped, total ? missingWhat + " 뿐이다 — 세트를 짓지 않았다" : "멤버가 없는 세트다 — 짓지 않았다"); continue; }
        led.wrote(b);
        if (missing) led.mark(b, Cls::Approx, missingWhat + " " + std::to_string(missing) + " 개를 뺐다");
    }
}

namespace {
struct KeyHash {
    size_t operator()(const std::array<int, 4>& k) const {
        size_t h = 1469598103934665603ULL;
        for (int v : k) h = (h ^ static_cast<size_t>(static_cast<unsigned>(v))) * 1099511628211ULL;
        return h;
    }
};
// 면 열쇠 — 겹친 절점을 하나로(삼각은 넷째 0) · 위상 정본의 것과 같다
std::array<int, 4> keyOf(const int* n, size_t count) {
    std::array<int, 4> k{{n[0], n[1], n[2], count > 3 ? n[3] : n[2]}};
    return topo::faceKey(k);
}
// 두 고리가 같은 쪽으로 도나 — 첫 고리의 첫 두 절점이 둘째 고리에서 이웃한 차례로 나오면 같다
bool sameWinding(const std::vector<int>& a, const std::vector<int>& b) {
    for (size_t i = 0; i < b.size(); ++i) if (b[i] == a[0]) return b[(i + 1) % b.size()] == a[1];
    return false;
}
std::vector<int> ringOf(const std::array<int, 4>& g) {
    std::vector<int> r;
    for (int v : g) if (v > 0 && std::find(r.begin(), r.end(), v) == r.end()) r.push_back(v);
    return r;
}
}  // namespace

std::vector<std::vector<FaceHit>> segmentFaces(const Model& m, const std::vector<size_t>& setIndex) {
    std::vector<const Segments*> lists;
    for (const size_t i : setIndex) lists.push_back(&m.sets[i].segments);
    return facesOfSegments(m, lists);
}

std::vector<std::vector<FaceHit>> facesOfSegments(const Model& m, const std::vector<const Segments*>& lists) {
    std::vector<std::vector<FaceHit>> out(lists.size());
    std::unordered_map<std::array<int, 4>, std::vector<std::pair<uint32_t, uint32_t>>, KeyHash> want;   // 면 → (세트, 세그먼트)
    for (size_t s = 0; s < lists.size(); ++s) {
        const auto& segs = *lists[s];
        out[s].resize(segs.size());
        for (size_t g = 0; g < segs.size(); ++g)
            if (const auto r = ringOf(segs[g]); r.size() >= 3) want[keyOf(r.data(), r.size())].push_back({static_cast<uint32_t>(s), static_cast<uint32_t>(g)});
    }
    if (want.empty()) return out;
    auto offer = [&](const std::vector<int>& ring, size_t ei, int face, bool shell) {
        const auto it = want.find(keyOf(ring.data(), ring.size()));
        if (it == want.end()) return;
        for (const auto& [s, g] : it->second) {
            FaceHit& h = out[s][g];
            const bool same = sameWinding(ringOf((*lists[s])[g]), ring);
            const bool heldShell = h.elem >= 0 && m.elems[static_cast<size_t>(h.elem)].family == Family::Shell;
            if (shell) {
                if (h.elem >= 0) { h.shared = h.shared || !heldShell; continue; }
                h.elem = static_cast<int>(ei);
                h.face = same ? 0 : 1;
            } else if (h.elem < 0 || heldShell || same) {
                h.shared = h.shared || heldShell;
                h.elem = static_cast<int>(ei);
                h.face = face;
                h.reversed = !same;
            }
        }
    };
    std::vector<int> ring;
    for (size_t ei = 0; ei < m.elems.size(); ++ei) {
        const Elem& e = m.elems[ei];
        const int* n = m.nodesOf(e);
        if (e.family == Family::Shell) {
            ring.assign(n, n + shapeCorners(e.shape));
            offer(ring, ei, 0, true);
            continue;
        }
        const auto& faces = shapeFaces(e.shape);
        for (size_t f = 0; f < faces.size(); ++f) {
            ring.clear();
            for (int k : faces[f]) ring.push_back(n[k]);
            offer(ring, ei, static_cast<int>(f), false);
        }
    }
    return out;
}

std::string sixDigits(double v) {
    char b[32];
    std::snprintf(b, sizeof(b), "%.6g", v);
    return b;
}

std::string real(double v) {
    char b[40];
    const auto r = std::to_chars(b, b + sizeof(b), v);
    std::string s(b, r.ptr);
    for (int digits = 16; s.size() > 20 && digits > 5; --digits) {   // 실수 칸을 20 글자까지만 읽는 솔버가 있다(ccx — f20.0). 자릿수를 줄여 지수가 잘리지 않게
        std::snprintf(b, sizeof(b), "%.*E", digits, v);
        s = b;
    }
    for (char& c : s) if (c == 'e') c = 'E';                         // Abaqus UG 1.2.1 — 지수는 E 나 D
    if (s.find_first_of(".Ein") == std::string::npos) s += '.';      // 정수로 보이지 않게
    return s;
}

int Numbering::nodeOf(const Model& m, int deckId) const {
    const Node* n = m.node(deckId);
    return n ? node[static_cast<size_t>(n - m.nodes.data())] : 0;
}

Numbering numberFor(const Model& m, int maxNumber, Ledger& led, std::string& why) {
    Numbering n;
    n.node.reserve(m.nodes.size());
    if (m.nodes.size() > static_cast<size_t>(maxNumber)) { why = "절점 수가 대상의 번호 상한 " + std::to_string(maxNumber) + " 을 넘는다"; return n; }
    const bool renumberNodes = !m.nodes.empty() && m.nodes.back().id > maxNumber;
    for (size_t i = 0; i < m.nodes.size(); ++i) n.node.push_back(renumberNodes ? static_cast<int>(i + 1) : m.nodes[i].id);
    if (renumberNodes) {
        n.nodesChanged = m.nodes.size();
        for (size_t b = 0; b < m.deck.blocks.size(); ++b)
            if (m.deck.blocks[b].keyword == "*NODE")
                led.mark(static_cast<int>(b), Cls::Approx, "번호 상한 " + std::to_string(maxNumber) + " 을 넘는 절점이 있어 절점 번호를 1 부터 다시 매겼다(보고 target_detail)");
    }
    int top = 0;
    for (const Elem& e : m.elems) if (e.id <= maxNumber) top = std::max(top, e.id);
    n.nextElem = static_cast<long long>(top) + 1;
    std::unordered_set<int> used;
    used.reserve(m.elems.size());
    std::map<int, size_t> changed;   // 블록 → 수
    std::vector<size_t> later;
    n.elem.assign(m.elems.size(), 0);
    for (size_t i = 0; i < m.elems.size(); ++i) {
        const int id = m.elems[i].id;
        if (id > 0 && id <= maxNumber && used.insert(id).second) n.elem[i] = id;
        else later.push_back(i);
    }
    int hole = 1;                    // 맨 위가 상한에 닿았으면 빈 번호를 아래에서 찾는다
    for (size_t i : later) {
        if (n.nextElem <= maxNumber) n.elem[i] = static_cast<int>(n.nextElem++);
        else {
            while (hole <= maxNumber && used.count(hole)) ++hole;
            if (hole > maxNumber) { why = "요소 수가 대상의 번호 상한 " + std::to_string(maxNumber) + " 을 넘는다"; return n; }
            n.elem[i] = hole;
            used.insert(hole);
        }
        ++changed[m.elems[i].block];
    }
    n.elemsChanged = later.size();
    for (const auto& [b, c] : changed)
        led.mark(b, Cls::Approx, "다른 족과 겹치거나 상한을 넘는 요소 번호 " + std::to_string(c) + " 개에 새 번호를 줬다(보고 target_detail)");
    return n;
}

std::string renumberJson(const Model& m, const Numbering& n) {
    std::string o = "{\"nodes\": [";
    if (n.nodesChanged)
        for (size_t i = 0; i < m.nodes.size();) {        // 이어진 번호는 한 줄로 — 큰 덱의 지도가 덱만큼 커지지 않게
            size_t j = i + 1;
            while (j < m.nodes.size() && m.nodes[j].id - m.nodes[i].id == static_cast<int>(j - i) && n.node[j] - n.node[i] == static_cast<int>(j - i)) ++j;
            o += (i ? ", [" : "[") + std::to_string(m.nodes[i].id) + ", " + std::to_string(n.node[i]) + ", " + std::to_string(j - i) + "]";
            i = j;
        }
    o += "], \"elements\": [";
    bool first = true;
    for (size_t i = 0; i < m.elems.size(); ++i)
        if (n.elem[i] != m.elems[i].id) {
            o += std::string(first ? "" : ", ") + "[\"" + familyName(m.elems[i].family) + "\", " + std::to_string(m.elems[i].id) + ", " + std::to_string(n.elem[i]) + "]";
            first = false;
        }
    return o + "]}";
}

}  // namespace solver_export
}  // namespace KooRemapper
