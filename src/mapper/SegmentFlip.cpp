// 비친 솔리드의 면(세그먼트) 절점 차례 뒤집기의 구현 — 면 줄은 noderefs 의 표에서, 뒤집을지는 솔리드의 부호 있는 부피에서
#include "mapper/SegmentFlip.h"

#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"
#include "parser/NodeRefs.h"

#include <algorithm>
#include <array>
#include <functional>
#include <set>

namespace KooRemapper {

namespace {

// 요소의 부호 있는 부피(축 가운데의 야코비안) — 코너 여덟(사면체 · 쐐기 · 피라미드는 겹친 칸째). 절점이 없으면 0
double signedVolume(const Element& e, const Mesh& at, bool mappedPosition) {
    std::array<Vector3D, 8> c;
    for (size_t k = 0; k < 8; ++k) {
        const Node* n = at.getNode(e.nodeIds[k]);
        if (!n) return 0.0;
        c[k] = mappedPosition ? n->getEffectivePosition() : n->position;
    }
    const Vector3D u = (c[1] + c[2] + c[5] + c[6]) - (c[0] + c[3] + c[4] + c[7]);
    const Vector3D v = (c[2] + c[3] + c[6] + c[7]) - (c[0] + c[1] + c[4] + c[5]);
    const Vector3D w = (c[4] + c[5] + c[6] + c[7]) - (c[0] + c[1] + c[2] + c[3]);
    return u.dot(v.cross(w));
}

// 묶음마다 뒤집은 면 수 — 처음 나온 차례로
struct Tally {
    std::vector<std::pair<std::string, size_t>> groups;
    size_t total = 0;
    void add(const std::string& kw, int set) {
        const std::string name = set > 0 ? kw + " " + std::to_string(set) : kw;
        auto it = std::find_if(groups.begin(), groups.end(), [&](const auto& g) { return g.first == name; });
        if (it == groups.end()) it = groups.insert(groups.end(), {name, 0});
        ++it->second;
        ++total;
    }
    std::string text() const {
        std::string t;
        for (size_t k = 0; k < groups.size() && k < 12; ++k) t += (k ? " · " : "") + groups[k].first + "(" + std::to_string(groups[k].second) + " 면)";
        if (groups.size() > 12) t += " · 외 " + std::to_string(groups.size() - 12) + " 묶음";
        return t;
    }
};

}  // namespace

SegmentFlip flipSegments(const std::string& deckPath, const std::vector<std::string>& lines, const Mesh& flat, const Mesh& mapped,
                         bool inputMirrored, std::unordered_map<size_t, std::string>& newLine) {
    SegmentFlip out;
    const std::string tail = " — 출력 파일을 쓰지 않았습니다";

    // 요소가 비쳤나 — 1 비쳤다 · 0 그대로 · -1 잴 수 없다(부피 0). 같은 절점 차례로 앞 · 뒤 자리를 잰다
    std::unordered_map<int, int> known;
    auto mirrored = [&](const Element& e) {
        const auto it = known.find(e.id);
        if (it != known.end()) return it->second;
        const double a = signedVolume(e, flat, false), b = signedVolume(e, mapped, true);
        const int m = a == 0.0 || b == 0.0 ? -1 : ((a > 0) != (b > 0)) != inputMirrored ? 1 : 0;
        known.emplace(e.id, m);
        return m;
    };
    int any = -1;   // 비친 요소가 하나라도 있나 — 물을 때만 센다
    auto anyMirrored = [&] {
        if (any < 0) any = std::any_of(flat.elements.begin(), flat.elements.end(), [&](const auto& p) {
            return p.second.type != ElementType::QUAD4 && mirrored(p.second) == 1; }) ? 1 : 0;
        return any == 1;
    };

    // 주 덱과 인클루드 파일의 면 — 인클루드는 매핑이 고쳐 쓰지 않으므로 뒤집을 면이 있는지만 본다
    struct Source { const std::vector<std::string>* lines; std::string path; noderefs::FaceScan scan; };
    std::vector<Source> sources;
    const int fw = deckFieldWidth(lines);
    sources.push_back({&lines, std::string(), noderefs::faces(lines, fw)});
    include_closure::Closure closure;
    const bool hasInclude = std::any_of(lines.begin(), lines.end(), [](const std::string& l) {
        return deckscan::isKeywordLine(l) && deckscan::keywordToken(l).rfind("*INCLUDE", 0) == 0; });
    if (hasInclude && anyMirrored()) {
        closure = include_closure::read(deckPath, lines);
        for (const auto& f : closure.files)
            sources.push_back({&f.lines, f.path, noderefs::faces(f.lines, hasKeywordCard(f.lines) ? deckFieldWidth(f.lines) : fw)});
    }

    // 면의 절점 → 그 절점을 쓰는 솔리드
    std::unordered_map<int, std::vector<const Element*>> users;
    for (const auto& s : sources)
        for (const auto& f : s.scan.faces)
            for (const auto& c : f.nodes) users[c.value];
    if (!users.empty())
        for (const auto& [eid, e] : flat.elements) {
            (void)eid;
            if (e.type == ElementType::QUAD4) continue;
            flat.forEachElementNode(e, [&](int n) {
                const auto it = users.find(n);
                if (it != users.end() && (it->second.empty() || it->second.back() != &e)) it->second.push_back(&e);
            });
        }
    // 면이 비쳤나 — 절점을 모두 가진 솔리드가 정하고, 없으면 그 절점을 쓰는 솔리드가 모두 같은 답일 때만(아니면 -1)
    auto faceMirrored = [&](const noderefs::Face& f) {
        std::set<int> nodes;
        for (const auto& c : f.nodes) nodes.insert(c.value);
        std::unordered_map<const Element*, size_t> hits;
        std::vector<const Element*> order;
        for (int n : nodes)
            for (const Element* e : users[n])
                if (hits[e]++ == 0) order.push_back(e);
        std::sort(order.begin(), order.end(), [](const Element* a, const Element* b) { return a->id < b->id; });
        for (const Element* e : order)
            if (hits[e] == nodes.size() && mirrored(*e) >= 0) return mirrored(*e);
        std::set<int> votes;
        for (const Element* e : order) votes.insert(mirrored(*e));
        return votes.size() == 1 ? *votes.begin() : -1;
    };

    Tally done;
    size_t undecided = 0;
    std::string firstUndecided;
    for (const auto& s : sources) {
        const bool main = s.path.empty();
        Tally inInclude;
        for (const auto& f : s.scan.faces) {
            std::set<int> nodes;
            for (const auto& c : f.nodes) nodes.insert(c.value);
            if (nodes.size() < 3) continue;   // 2 차원 덱의 선분 — 면이 아니다
            const std::string kw = deckscan::kwBare(deckscan::keywordToken((*s.lines)[f.kwLine]));
            const int m = faceMirrored(f);
            if (m < 0 && main && undecided++ == 0)
                for (const auto& c : f.nodes) firstUndecided += (firstUndecided.empty() ? kw + " 절점 " : "-") + std::to_string(c.value);
            if (m != 1) continue;
            if (!main) { inInclude.add(kw, f.set); continue; }
            if (!noderefs::reverseFace(lines, f, newLine)) {
                out.refusal = kw + " 의 면 하나가 " + std::to_string(f.nodes.size()) + " 절점이라(줄 " + std::to_string(f.nodes[0].line + 1) +
                              ") 요소와 함께 뒤집을 차례를 모른다" + tail;
                return out;
            }
            done.add(kw, f.set);
        }
        if (inInclude.total > 0) {
            out.refusal = "인클루드 「" + s.path + "」 의 면 묶음 " + inInclude.text() + " 이 뒤집히는 요소에 붙어 있다 — 주 덱만 고쳐 쓰므로 그 면의 절점 "
                          "차례를 함께 뒤집지 못한다(압력이 반대로 작용한다) · 닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)" + tail;
            return out;
        }
    }
    for (const auto& s : sources) {
        const std::string where = s.path.empty() ? std::string() : "인클루드 「" + s.path + "」 의 ";
        for (const auto& b : s.scan.byNumber) {
            // 요소의 몇째 면은 요소의 절점 차례가 바뀌면 다른 면이 된다(입력 거울을 되돌린 요소는 원래 차례다). 면의 변은 둘째 · 넷째가 서로 바뀐다
            const bool moved = b.edge ? done.total > 0 && (b.option == "EF2" || b.option == "EF4")
                                      : std::any_of(flat.elements.begin(), flat.elements.end(), [&](const auto& p) {
                                            const Element* r = mapped.getElement(p.first);
                                            return r && p.second.type != ElementType::QUAD4 && (r->nodeIds != p.second.nodeIds) != inputMirrored; });
            if (!moved) continue;
            out.refusal = where + b.keyword + " 의 " + b.option + "(줄 " + std::to_string(b.line + 1) + ")는 " +
                          (b.edge ? "면의 몇째 변을 번호로 적어, 면의 절점 차례를 뒤집으면 다른 변이 된다" : "요소의 몇째 면을 번호로 적어, 절점 차례를 바꾼 요소에서는 다른 면이 된다") +
                          " — 면을 절점으로 적은 *SET_SEGMENT 로 바꿔 주십시오" + tail;
            return out;
        }
        if (!s.scan.unread.empty() && anyMirrored()) {
            std::string names;
            for (const auto& n : s.scan.unread) names += (names.empty() ? "" : " · ") + n;
            out.refusal = where + names + " 에 절점을 읽지 못한 면이 있다(& 칸 · 중간이 빈 줄) — 뒤집히는 요소에 붙었는지 모른다" + tail;
            return out;
        }
    }
    if (done.total > 0) out.reversed = "면 묶음의 절점 차례도 요소와 함께 뒤집었다(압력 방향 유지) — " + done.text();
    if (undecided > 0 && anyMirrored())
        out.warning = "면 " + std::to_string(undecided) + " 개(첫 " + firstUndecided + ")는 붙은 솔리드로 뒤집을지 정할 수 없어 절점 차례를 그대로 두었다 — 그 면에 건 압력의 방향을 보라";
    const std::string gaps = include_closure::unreadText(closure, nullptr);
    if (!gaps.empty()) out.warning += (out.warning.empty() ? "" : " · ") + gaps + " — 그 파일의 면 묶음은 보지 못했다(뒤집히는 요소에 붙었으면 압력이 반대로 작용한다)";
    return out;
}

}  // namespace KooRemapper
