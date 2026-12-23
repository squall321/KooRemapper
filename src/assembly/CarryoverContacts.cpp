// 이월 적용이 넣는 새 파트가 닮은 옛 파트의 접촉을 물려받는 셈 — 규칙과 까닭은 CarryoverContacts.h 머리
#include "assembly/CarryoverContacts.h"

#include "commands/contact_helpers.h"
#include "commands/deck_recipe.h"
#include "commands/kw_util.h"
#include "core/Mesh.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/GridCardWalk.h"
#include "parser/MaterialIds.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <memory>
#include <sstream>
#include <unordered_set>

namespace KooRemapper {
namespace newcontacts {
namespace {

using cards::has;
using cards::starts;
using rebind::Face;
using rebind::FaceTree;

const double kInf = std::numeric_limits<double>::infinity();

std::string num(double v) {
    std::ostringstream o;
    o.precision(6);
    o << v;
    return o.str();
}

// ── 접촉 한쪽 ────────────────────────────────────────────────────────────────
enum class Kind { None, All, Exempt, PartSet, Part, Segment, Shell, Node, Unknown };
struct Side { Kind kind = Kind::None; int id = 0; int box = 0; };

const char* kindWord(Kind k) {   // 레시피(`modeling_recipe` 의 via)와 같은 낱말
    switch (k) {
        case Kind::All: return "all";
        case Kind::Exempt: return "part_set_exempt";
        case Kind::PartSet: return "part_set";
        case Kind::Part: return "part";
        case Kind::Segment: return "segment_set";
        case Kind::Shell: return "shell_set";
        case Kind::Node: return "node_set";
        default: return "";
    }
}

struct Contact {
    ContactDef d;
    Side side[2];
    bool readable = false, single = false, transducer = false, main = false;
    bool tied = false;            // 붙이는 접촉(TIED · SPOTWELD · TIEBREAK) — 새 파트가 상대에 닿을 때만 물려준다(규칙 4)
    bool modifier = false;        // 접촉이 아니라 다른 접촉을 고치는 카드(마모 · 자동 이동 · 짝 빼기)
    bool keepsApart = false;      // 파트 사이를 막는 접촉 — TIEBREAK 도 붙지 않은 자리는 막는다(전체 접촉인지 볼 때)
    std::string why;              // readable=false 의 까닭
};

Side sideOf(int id, int styp, int box, bool singleA) {
    Side s;
    s.id = id;
    s.box = box;
    if (styp == 5 || (singleA && id == 0)) { s.kind = Kind::All; s.id = 0; return s; }   // 단일면의 SURFA 0 은 모든 파트(Vol_I *CONTACT SURFA)
    if (id == 0) return s;
    switch (styp) {
        case 0: s.kind = Kind::Segment; break;
        case 1: s.kind = Kind::Shell; break;
        case 2: s.kind = Kind::PartSet; break;
        case 3: s.kind = Kind::Part; break;
        case 4: s.kind = Kind::Node; break;
        case 6: s.kind = Kind::Exempt; break;
        default: s.kind = Kind::Unknown; break;   // 7 — 가지(*SET_PART_TREE)
    }
    return s;
}

std::vector<Contact> readContacts(const std::vector<std::string>& L, int deckFw, size_t limit, const std::function<bool(size_t)>& isMain) {
    std::vector<Contact> out;
    for (const ContactDef& d : ct_parseContacts(L)) {
        if (static_cast<size_t>(d.startLine) >= limit) break;   // 주 덱의 *END 뒤는 덱이 아니다
        Contact c;
        c.d = d;
        c.main = isMain(static_cast<size_t>(d.startLine));
        c.transducer = starts(d.type, "FORCE_TRANSDUCER");
        c.modifier = starts(d.type, "ADD_WEAR") || starts(d.type, "AUTO_MOVE") || starts(d.type, "EXCLUDE_INTERACTION");
        c.keepsApart = !c.transducer && !has(d.type, "TIED") && !has(d.type, "SPOTWELD");
        c.tied = has(d.type, "TIED") || has(d.type, "SPOTWELD") || has(d.type, "TIEBREAK");   // 파손 전까지 붙는 TIEBREAK 도 묶음이다(사용자 결정 12-22)
        c.single = has(d.type, "SINGLE_SURFACE") || d.type == "AUTOMATIC_GENERAL" || starts(d.type, "AUTOMATIC_GENERAL_");
        if (otherContactLayout(d.type)) c.why = "카드 꼴이 다른 접촉이라 파트 칸을 읽지 않는다";
        else if (d.cardLine[0] < 0) c.why = "Card 1 이 없다";
        else if (keywordFieldWidth(L[static_cast<size_t>(d.startLine)], deckFw) == 20) c.why = "20 칸 꼴(키워드 `+`)이라 고쳐 쓰지 않는다";
        else if (L[static_cast<size_t>(d.cardLine[0])].find('&') != std::string::npos) c.why = "Card 1 에 매개변수(&)가 있어 번호를 모른다";
        else if (d.sstyp < 0 || d.sstyp > 7 || d.mstyp < 0 || d.mstyp > 7 || d.ssid < 0 || d.msid < 0) c.why = "Card 1 의 칸이 접촉 꼴과 맞지 않는다";
        if (c.why.empty()) {
            c.readable = true;
            c.side[0] = sideOf(d.ssid, d.sstyp, d.sboxid, c.single);
            if (!c.single) c.side[1] = sideOf(d.msid, d.mstyp, d.mboxid, false);
        }
        out.push_back(std::move(c));
    }
    return out;
}

// ── 줄 고치기 ────────────────────────────────────────────────────────────────
// 칸 하나 바꾸기 — 쉼표 꼴이면 그 토막만(칸 수가 모자라면 채운다), 아니면 열 칸 자리에
std::string setField(const std::string& line, size_t field, const std::string& v) {
    if (line.find(',') == std::string::npos) return kw_setField(line, static_cast<int>(field) * 10, 10, v);
    std::vector<std::string> t;
    std::string cur;
    for (char c : line) {
        if (c == ',') { t.push_back(cur); cur.clear(); }
        else cur += c;
    }
    t.push_back(cur);
    while (t.size() <= field) t.emplace_back();
    t[field] = v;
    std::string out;
    for (size_t k = 0; k < t.size(); ++k) out += (k ? "," : "") + t[k];
    return out;
}

std::string padded(long long v) {
    const std::string s = std::to_string(v);
    return s.size() < 10 ? std::string(10 - s.size(), ' ') + s : s;
}

// 블록 [from, to) 의 카드 — 키워드 줄 + 주석 아닌 줄을 칸으로(끝의 빈 칸 · 빈 줄은 여백이라 뗀다). idLine(접촉의 ID 카드)은 CID 와 제목 글자 둘로 —
// 제목 안의 쉼표를 칸으로 가르지 않는다
Cards cardsOf(const std::vector<std::string>& L, size_t from, size_t to, int idLine = -1) {
    Cards c;
    c.push_back({deckscan::trim(L[from])});
    for (size_t k = from + 1; k < to; ++k) {
        if (cardcut::isCommentLine(L[k])) continue;
        if (static_cast<int>(k) == idLine) {
            const size_t comma = L[k].find(',');
            const size_t cut = comma != std::string::npos && comma < 10 ? comma : std::min<size_t>(10, L[k].size());
            c.push_back({deckscan::trim(L[k].substr(0, cut)), L[k].substr(cut)});
        } else {
            c.push_back(kw_tok10(L[k]));
        }
        while (!c.back().empty() && c.back().back().empty()) c.back().pop_back();
    }
    while (c.size() > 1 && c.back().empty()) c.pop_back();
    return c;
}

// 카드 묶음 안에서 덱 줄 `line` 이 몇째 카드인가(0 = 키워드)
size_t cardIndex(const std::vector<std::string>& L, size_t from, size_t line) {
    size_t n = 0;
    for (size_t k = from + 1; k <= line; ++k) n += cardcut::isCommentLine(L[k]) ? 0 : 1;
    return n;
}

void setToken(Cards& c, size_t card, size_t field, const std::string& v) {
    if (card >= c.size()) return;
    if (c[card].size() <= field) c[card].resize(field + 1);
    c[card][field] = v;
}

}  // namespace

void fragmentSurface(const carryover::FragmentScan& scan, double shellT, std::vector<Face>& faces, double& meanEdge) {
    faces.clear();
    meanEdge = 0;
    std::unordered_map<long long, Vector3D> xyz;
    for (const auto& n : scan.nodes) xyz[n.id] = Vector3D(n.xyz[0], n.xyz[1], n.xyz[2]);
    std::map<std::pair<long long, long long>, double> edges;
    std::map<std::array<long long, 4>, std::pair<int, Face>> solid;
    bool ok = true;
    auto at = [&](long long id) {
        auto it = xyz.find(id);
        if (it == xyz.end()) { ok = false; return Vector3D(); }
        return it->second;
    };
    auto edge = [&](long long a, long long b) {
        if (a != b) edges[{std::min(a, b), std::max(a, b)}] = (at(a) - at(b)).magnitude();
    };
    for (const auto& e : scan.elems) {
        if (e.shell) {
            std::vector<long long> u;
            for (size_t k = 0; k < 4; ++k)
                if (e.n[k] > 0 && std::find(u.begin(), u.end(), e.n[k]) == u.end()) u.push_back(e.n[k]);
            if (u.size() < 3) continue;
            Face f;
            f.n = static_cast<int>(u.size());
            f.half = shellT / 2;
            for (size_t k = 0; k < u.size(); ++k) {
                f.p[k] = at(u[k]);
                edge(u[k], u[(k + 1) % u.size()]);
            }
            faces.push_back(f);
            continue;
        }
        std::array<long long, 8> n8 = e.n;
        rebind::Form fm = rebind::formOf(n8);
        if (fm == rebind::Form::Unknown) fm = rebind::Form::Hex;   // 이름 없는 꼴로 접힌 육면체 — 여덟 칸의 면 여섯에서 겹친 절점을 하나로(아래)
        const auto& cs = rebind::cornerSlots(fm);
        auto idAt = [&](int slot) { return n8[static_cast<size_t>(cs[static_cast<size_t>(slot)])]; };
        for (const auto& [a, b] : rebind::edgeSlots(fm)) edge(idAt(a), idAt(b));
        for (const auto& fs : rebind::faceSlots(fm)) {
            Face f;
            std::array<long long, 4> key{};
            for (int slot : fs) {
                const long long id = idAt(slot);
                if (std::find(key.begin(), key.begin() + f.n, id) != key.begin() + f.n) continue;
                key[static_cast<size_t>(f.n)] = id;
                f.p[static_cast<size_t>(f.n++)] = at(id);
            }
            if (f.n < 3) continue;   // 접혀 선분 · 점이 된 면
            std::sort(key.begin(), key.end());
            auto& slot = solid[key];
            if (slot.first++ == 0) slot.second = f;
        }
    }
    if (!ok) { faces.clear(); return; }
    for (const auto& kv : solid)
        if (kv.second.first == 1) faces.push_back(kv.second.second);   // 두 요소가 나눠 쓴 면은 겉면이 아니다
    for (const auto& kv : edges) meanEdge += kv.second;
    if (!edges.empty()) meanEdge /= static_cast<double>(edges.size());
}

namespace {

// ── 겉면 · 닿음 ──────────────────────────────────────────────────────────────
class Surfaces {
public:
    explicit Surfaces(const Input& in) : thinUnknown(in.replacedThin), in_(in) {
        for (const auto& [eid, e] : in.mesh->elements) byPart_[e.partId].push_back({eid, &e});
    }

    // 파트의 격자 요소(메시 차례) — 파트마다 메시 전체를 다시 돌지 않게 한 번 모아 둔 것
    using Elems = std::vector<std::pair<int, const Element*>>;
    const std::map<int, Elems>& byPart() const { return byPart_; }
    const Elems& elementsOf(int pid) const {
        static const Elems none;
        const auto it = byPart_.find(pid);
        return it == byPart_.end() ? none : it->second;
    }

    // 이 파트들의 겉면 나무(after — 이 계획이 옮기고 바꿔 넣은 뒤의 자리). 없는 파트 · 격자 요소가 없는 파트는 빈 나무
    std::vector<const FaceTree*> of(const std::set<int>& pids, bool after) {
        auto& cache = cache_[after ? 1 : 0];
        std::set<int> need;
        for (int p : pids)
            if (!cache.count(p)) need.insert(p);
        if (!need.empty()) build(need, after);
        std::vector<const FaceTree*> out;
        for (int p : pids) out.push_back(cache.at(p).get());
        return out;
    }

    // 셸 요소의 두께 절반 — 요소가 실은 층의 합 → 요소가 실은 두께(THIC — 0 인 모서리는 파트의 두께) → 파트의 두께. 모르면 0 이고 그 PID 를 적는다
    double half(int eid, const Element& e, bool after) {
        if (e.type != ElementType::QUAD4) return 0;
        if (!walked_) readThickness();
        double t = 0;
        if (const auto plies = shellElementPlies(*in_.mesh, eid); !plies.empty()) {
            for (const auto& ply : plies) t += ply.thick;
            for (const auto& l : in_.mesh->variantOf(eid)->extra)
                if (l.find('&') != std::string::npos) t = kUnknown;   // 매개변수 — 두께를 모른다
        } else {
            const auto& own = own_[after ? 1 : 0];
            const auto o = own.find(eid);
            t = o != own.end() ? o->second : partThickness(e.partId, after);
        }
        if (t > 0) return t / 2;
        thinUnknown.insert(e.partId);   // 0 · 못 읽은 칸(NaN) · 음수
        return 0;
    }
    std::set<int> thinUnknown;   // 두께를 모르는 셸 PID(두께 0 으로 쟀다)

    // 세그먼트 · 절점의 두께 절반 — 그 면의 셸(절점이면 그 절점을 쓰는 셸 가운데 두꺼운 것). 셸이 없으면 0
    double halfAt(const std::array<int, 4>& n, bool after) {
        auto& at = at_[after ? 1 : 0];
        if (at.empty()) {
            at[{0, 0, 0, 0}] = 0;
            for (const auto& [eid, e] : in_.mesh->elements) {
                if (e.type != ElementType::QUAD4 || (after && in_.replaced.count(e.partId))) continue;
                const double h = half(eid, e, after);
                auto put = [&](const std::array<int, 4>& k) { double& v = at[topo::faceKey(k)]; v = std::max(v, h); };
                put({e.nodeIds[0], e.nodeIds[1], e.nodeIds[2], e.nodeIds[3]});
                for (int k = 0; k < 4; ++k) put({e.nodeIds[static_cast<size_t>(k)], 0, 0, 0});
            }
        }
        const auto it = at.find(topo::faceKey(n));
        return it == at.end() ? 0 : it->second;
    }

    // 겉면이 이 상자에서 r 안에 걸칠 수 있는 옛 PID(계획 뒤 자리 · 지우는 파트는 뺀다)
    std::vector<int> near(const Vector3D& lo, const Vector3D& hi, double r) {
        if (boxes_.empty()) {
            auto grow = [&](int pid, const Vector3D& p, double h) {
                auto [it, fresh] = boxes_.try_emplace(pid, Bounds{p, p, h});
                if (fresh) return;
                Bounds& b = it->second;
                b.lo = Vector3D(std::min(b.lo.x, p.x), std::min(b.lo.y, p.y), std::min(b.lo.z, p.z));
                b.hi = Vector3D(std::max(b.hi.x, p.x), std::max(b.hi.y, p.y), std::max(b.hi.z, p.z));
                b.half = std::max(b.half, h);
            };
            for (const auto& [eid, e] : in_.mesh->elements) {
                if (in_.deleted.count(e.partId) || in_.replaced.count(e.partId)) continue;
                const double h = half(eid, e, true);
                Vector3D p;
                in_.mesh->forEachElementNode(e, [&](int n) { if (position(n, true, p)) grow(e.partId, p, h); });
            }
            for (const auto& [pid, fs] : in_.replaced)
                for (const auto& f : fs)
                    for (int k = 0; k < f.n; ++k) grow(static_cast<int>(pid), f.p[static_cast<size_t>(k)], f.half);
        }
        std::vector<int> out;
        for (const auto& [pid, b] : boxes_) {
            const double d = r + b.half;
            if (b.lo.x - hi.x <= d && lo.x - b.hi.x <= d && b.lo.y - hi.y <= d && lo.y - b.hi.y <= d && b.lo.z - hi.z <= d && lo.z - b.hi.z <= d) out.push_back(pid);
        }
        return out;
    }

    // 절점 번호 셋 · 넷 → 면(겹친 번호는 하나로). 없는 절점이 있으면 false
    bool faceOf(const std::array<int, 4>& n, bool after, Face& f) const {
        f.n = 0;
        std::vector<int> u;
        for (int v : n)
            if (v > 0 && std::find(u.begin(), u.end(), v) == u.end()) u.push_back(v);
        if (u.empty()) return false;
        for (int v : u)
            if (!position(v, after, f.p[static_cast<size_t>(f.n)])) return false;
            else ++f.n;
        while (f.n < 3) { f.p[static_cast<size_t>(f.n)] = f.p[0]; ++f.n; }   // 점 · 선분은 넓이 0 인 삼각형으로
        return true;
    }

private:
    struct Bounds { Vector3D lo, hi; double half; };
    const Input& in_;
    static constexpr double kUnknown = std::numeric_limits<double>::quiet_NaN();
    std::map<int, std::unique_ptr<FaceTree>> cache_[2];
    std::map<std::array<int, 4>, double> at_[2];
    std::map<int, Bounds> boxes_;
    std::map<int, Elems> byPart_;
    bool walked_ = false;
    std::unordered_map<int, double> own_[2];   // 요소가 실은 두께(THIC — 코너 평균) · 계획 앞뒤
    std::unordered_map<int, double> layup_;    // *PART_COMPOSITE PID → 층 두께의 합

    // 파트의 셸 두께 — 이 계획이 바꾼 것 → *PART_COMPOSITE 의 층 합 → *SECTION_SHELL T1. 모르면 0
    double partThickness(int pid, bool after) const {
        if (auto it = in_.shellT.find(pid); after && it != in_.shellT.end()) return it->second;
        if (auto it = layup_.find(pid); it != layup_.end()) return it->second;
        const auto p = in_.mesh->parts.find(pid);
        if (p == in_.mesh->parts.end()) return 0;
        const auto sec = in_.mesh->shellSections.find(p->second.sectionId);
        return sec == in_.mesh->shellSections.end() ? 0 : sec->second.thickness;
    }

    // 덱 줄에서 *PART_COMPOSITE 의 층(Vol_I — 제목 · (OPTCARD) · PID … · _CONTACT 면 한 장 더 · 그 뒤는 블록 끝까지 층)과 요소가 실은 두께
    void readThickness() {
        walked_ = true;
        const std::vector<std::string>& L = *in_.lines;
        bool elemCards = false;
        for (const auto& b : cardcut::blocks(L)) {
            elemCards = elemCards || starts(b.kw, "*ELEMENT_SHELL_");
            if (!starts(b.kw, "*PART_COMPOSITE")) continue;   // _TSHELL · _IGA_SHELL 도 읽지만 그런 파트에는 격자 셸이 없어 쓰이지 않는다
            const int w = keywordFieldWidth(L[b.kwLine], in_.deckFw);
            size_t k = 1;
            if (k < b.data.size() && starts(L[b.data[k]], "OPTCARD")) ++k;
            if (k >= b.data.size()) continue;
            double& sum = layup_[deckscan::fieldInt(deckscan::cardFields(L[b.data[k]], w == 20 ? 20 : 10), 0)];
            for (k += has(b.kw, "_CONTACT") ? 2 : 1; k < b.data.size(); ++k) {
                if (L[b.data[k]].find('&') != std::string::npos) sum = kUnknown;
                for (const auto& ply : compositePlies(L[b.data[k]], w, has(b.kw, "_LONG"))) sum += ply.thick;
            }
        }
        if (!elemCards) return;
        forEachGridCard(L, *in_.mesh, [&](const GridCard& c) {
            if (c.family != ElemFamily::SHELL || !c.thicknessCard) return;   // 같은 번호를 두 번 정의한 덱은 앞 단계가 거절한다
            const int eid = deckscan::fieldInt(c.f, 0), pid = deckscan::fieldInt(c.f, 1);
            own_[0][eid] = shellCardMeanThickness(L, c, partThickness(pid, false));
            own_[1][eid] = in_.shellT.count(pid) ? shellCardMeanThickness(L, c, partThickness(pid, true)) : own_[0][eid];
        });
    }

    bool position(int n, bool after, Vector3D& p) const {
        if (after)
            if (auto it = in_.moved.find(n); it != in_.moved.end()) { p = it->second; return true; }
        const Node* nd = in_.mesh->getNode(n);
        if (nd) p = nd->position;
        return nd != nullptr;
    }

    void build(const std::set<int>& need, bool after) {
        struct Slot { int n = 0, eid = 0; std::array<int, 4> f{}; };
        for (int p : need) {
            std::vector<Face> fs;
            if (auto r = in_.replaced.find(p); after && r != in_.replaced.end()) {
                fs = r->second;
            } else {
                std::map<std::array<int, 4>, Slot> count;
                for (const auto& [eid, e] : elementsOf(p))
                    for (int fi : e->getValidFaceIndices()) {
                        const auto fn = e->getFaceNodeIds(fi);
                        const std::array<int, 4> w = {fn[0], fn[1], fn[2], fn[3]};
                        Slot& slot = count[topo::faceKey(w)];
                        if (slot.n++ == 0) { slot.f = w; slot.eid = eid; }
                    }
                for (const auto& kv : count) {
                    if (kv.second.n != 1) continue;
                    Face f;
                    if (!faceOf(kv.second.f, after, f)) continue;
                    f.half = half(kv.second.eid, *in_.mesh->getElement(kv.second.eid), after);
                    fs.push_back(f);
                }
            }
            cache_[after ? 1 : 0][p] = std::make_unique<FaceTree>(std::move(fs));
        }
    }
};

double reach(const std::vector<Face>& a, const std::vector<const FaceTree*>& trees) {
    double d = kInf;
    for (const FaceTree* t : trees) d = t->distance(a, d);
    return d;
}

// 매개변수(&이름) — 이름은 대문자로
std::vector<std::string> paramNames(const std::string& line) {
    std::vector<std::string> out;
    for (size_t k = line.find('&'); k != std::string::npos; k = line.find('&', k + 1)) {
        std::string n;
        for (size_t j = k + 1; j < line.size() && (std::isalnum(static_cast<unsigned char>(line[j])) || line[j] == '_'); ++j) n += line[j];
        out.push_back(kw_upper(n));
    }
    return out;
}
}  // namespace

void eachParam(const std::vector<std::string>& L, const cardcut::Block& b, const std::function<void(const std::string&, const std::string&)>& fn) {
    const bool expr = has(b.kw, "_EXPRESSION");
    auto pairs = [&](const std::vector<std::string>& f) {
        for (size_t k = 0; k + 1 < f.size() && !(expr && k); k += 2)
            if (f[k].size() > 1) fn(kw_upper(deckscan::trim(f[k].substr(1))), f[k + 1]);
    };
    for (size_t j : b.data) {
        pairs(kw_tok10(L[j], keywordFieldWidth(L[b.kwLine], 8) == 20 ? 20 : 10));
        std::vector<std::string> f;   // 칸이 어긋난 줄 — 빈칸으로 가른 「형 이름 값」 도 본다(넘쳐도 번호를 더 띄울 뿐이다)
        std::istringstream is(L[j]);
        for (std::string t; is >> t;) {
            if (!f.empty() && f.back().size() == 1 && f.size() % 2 == 1) f.back() += t;
            else f.push_back(t);
        }
        pairs(f);
    }
}

Result plan(const Input& in, const std::vector<NewPart>& parts) {
    const std::vector<std::string>& L = *in.lines;
    Result res;
    res.rows.resize(parts.size());
    res.noContact.assign(parts.size(), false);
    res.doubt.assign(parts.size(), 0);
    res.touching.resize(parts.size());
    res.noVelocity.resize(parts.size());
    res.velocity.resize(parts.size());
    res.velocityOpen.assign(parts.size(), false);

    // 주 덱의 첫 *END 앞만 덱이다(넣는 블록도 그 앞에 나간다)
    size_t limit = L.size();
    for (size_t i = 0; i < L.size(); ++i)
        if (cardcut::isKeywordLine(L[i]) && in.isMain(i) && starts(deckscan::kwBare(deckscan::keywordToken(L[i])), "*END")) { limit = i; break; }
    const std::vector<std::string> body(L.begin(), L.begin() + static_cast<long>(limit));
    const std::vector<cardcut::Block> blocks = cardcut::blocks(body);
    std::vector<Contact> contacts = readContacts(L, in.deckFw, limit, in.isMain);
    std::vector<SetDef> sets;
    for (auto& s : ct_parseSets(L))
        if (static_cast<size_t>(s.startLine) < limit) sets.push_back(std::move(s));
    ct_resolveSetRanges(sets, *in.mesh);
    Surfaces surfaces(in);
    std::set<int> allPids;   // 요소가 있는 파트(*PART 말고 *PART_COMPOSITE 따위로 정의한 것도 든다)
    for (const auto& kv : surfaces.byPart()) allPids.insert(kv.first);

    // 레시피 — 연결(점용접 · CNRB · 볼트 · 강체 묶음 · 접착층)
    recipe::DeckHalf half;
    if (std::any_of(parts.begin(), parts.end(), [](const NewPart& p) { return p.hasLike && !p.likeGone; })) half = recipe::build(L, *in.mesh, in.secDefs);
    // 점용접 재질(*MAT_SPOTWELD · *MAT_100)인 MID — 그 파트는 「모든 파트」 접촉에서 빠진다(Vol_I *CONTACT 주석 2)
    std::set<long long> weldMids;
    for (const auto& blk : matids::scan(L).blocks) {
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[blk.keyword]));
        if (!starts(kw, "*MAT_SPOTWELD") && kw != "*MAT_100" && !starts(kw, "*MAT_100_")) continue;
        for (const auto& st : blk.sets) weldMids.insert(st.mid);
    }
    // 인클루드의 *PARAMETER_LOCAL 이름 — 그 파일을 다 읽으면 사라져(Vol_I) 그 이름을 쓰는 카드는 주 덱으로 베끼지 못한다
    std::set<std::string> localParams;
    for (const auto& b : blocks)
        if (starts(b.kw, "*PARAMETER") && has(b.kw, "_LOCAL") && !in.isMain(b.kwLine))
            eachParam(L, b, [&](const std::string& n, const std::string&) { localParams.insert(n); });
    auto localParam = [&](int from, int to) {   // [from, to) 줄이 쓰는 그런 이름(없으면 빈 글자)
        for (size_t k = static_cast<size_t>(from); !localParams.empty() && k < static_cast<size_t>(to); ++k)
            if (!cardcut::isCommentLine(L[k]))
                for (const auto& n : paramNames(L[k]))
                    if (localParams.count(n)) return n;
        return std::string();
    };

    // 세트 멤버 · 파트의 절점과 요소 — 한 번 읽어 둔다
    std::map<std::pair<std::string, int>, SetMembers> memberCache;
    auto membersOf = [&](const char* type, int id) -> const SetMembers& {
        auto [it, fresh] = memberCache.try_emplace({type, id});
        if (fresh) it->second = ct_setMembers(sets, id, type);
        return it->second;
    };
    struct Ids { std::unordered_set<int> nodes, elems; };
    std::map<int, Ids> idCache;
    auto idsOf = [&](int pid) -> const Ids& {
        auto [it, fresh] = idCache.try_emplace(pid);
        if (fresh)
            for (const auto& [eid, e] : surfaces.elementsOf(pid)) {
                it->second.elems.insert(eid);
                in.mesh->forEachElementNode(*e, [&](int n) { it->second.nodes.insert(n); });
            }
        return it->second;
    };
    auto typeOf = [](Kind k) { return k == Kind::Segment ? "SEGMENT" : k == Kind::Node ? "NODE" : "SHELL"; };
    // 세그먼트 · 절점 · 셸 세트가 옛 파트의 것을 하나라도 담나(세트를 풀지 못하면 -1)
    auto listHas = [&](Kind k, int id, int pid) {
        const SetMembers& m = membersOf(typeOf(k), id);
        if (!m.found || !m.resolved) return -1;
        const Ids& own = idsOf(pid);
        if (k == Kind::Segment)
            return std::any_of(m.segments.begin(), m.segments.end(), [&](const std::array<int, 4>& g) {
                return std::all_of(g.begin(), g.end(), [&](int n) { return n <= 0 || own.nodes.count(n) != 0; });
            }) ? 1 : 0;
        const auto& of = k == Kind::Node ? own.nodes : own.elems;
        return std::any_of(m.ids.begin(), m.ids.end(), [&](int v) { return of.count(v) != 0; }) ? 1 : 0;
    };

    // 파트가 덱의 그 쪽에 드나 — 상자가 붙은 쪽은 드는지 모른다. old=false 는 새 파트(절점 · 요소 목록에는 들 수 없다)
    auto inside = [&](const Side& s, int pid, long long mid, bool old) {
        int in1 = 0;
        switch (s.kind) {
            case Kind::None: return 0;
            case Kind::Unknown: return -1;
            case Kind::All: in1 = weldMids.count(mid) ? 0 : 1; break;
            case Kind::Exempt: {
                const int out = ct_setHas(sets, s.id, "PART", pid);
                in1 = weldMids.count(mid) || out == 1 ? 0 : out < 0 ? -1 : 1;
                break;
            }
            case Kind::PartSet: in1 = ct_setHas(sets, s.id, "PART", pid); break;
            case Kind::Part: in1 = s.id == pid ? 1 : 0; break;
            default: in1 = old ? listHas(s.kind, s.id, pid) : 0; break;
        }
        return s.box != 0 ? both(in1, -1) : in1;
    };
    auto insideNew = [&](const Side& s, size_t pi) { return inside(s, static_cast<int>(parts[pi].pid), parts[pi].mid, false); };
    auto insideOld = [&](const Side& s, int pid) {
        const auto it = in.mesh->parts.find(pid);
        return inside(s, pid, it == in.mesh->parts.end() ? 0 : it->second.materialId, true);
    };
    auto wholeModel = [&](const Side& s, size_t pi) { return (s.kind == Kind::All || s.kind == Kind::Exempt) && insideNew(s, pi) == 1; };

    // 베끼는 접촉 — side[s] 가 새 파트로 바뀐다. 상대 쪽 세트가 옛 파트를 담으면(옛 파트가 자신과도 닿던 접촉) 새 파트를 더한 사본(newSet)을 가리킨다
    struct Copy {
        size_t contact = 0, part = 0;
        bool side[2] = {false, false};
        bool widen[2] = {false, false};
        std::set<size_t> who;            // 그 사본에 더한 새 파트들
        int newSet = 0;
    };
    std::vector<Copy> copies;
    std::map<std::pair<size_t, int>, std::set<size_t>> joins;      // (접촉, 쪽) → 그 파트 세트에 들 새 파트들
    std::map<std::pair<size_t, size_t>, double> gaps;              // (접촉, 새 파트) → 닿지 않았으나 옛 파트의 거리 안이라 물려받은 거리
    auto reviewOf = [&](const Contact& c, const std::string& what, const std::string& why) {
        carryover::ContactReview r;
        r.what = what;
        r.why = why;
        r.hasId = c.d.hasId && c.d.idCid > 0;
        r.id = c.d.idCid;
        r.line = in.place(static_cast<size_t>(c.d.startLine), r.file);
        return r;
    };
    auto note = [](const std::string& what, const std::string& why, const std::string& keyword = "", long long other = 0) {   // 접촉 하나에 매이지 않는 줄
        carryover::ContactReview r;
        r.what = what;
        r.why = why;
        r.keyword = keyword;
        r.other = other;
        return r;
    };
    auto carryOf = [&](size_t ci, size_t pi, const char* how, int otherSide) {
        const Contact& c = contacts[ci];
        carryover::ContactCarry e;
        e.hasFrom = c.d.hasId && c.d.idCid > 0;
        e.from = c.d.idCid;
        e.type = c.d.type;
        e.how = how;
        e.line = in.place(static_cast<size_t>(c.d.startLine), e.file);
        if (otherSide >= 0) {
            const Side& o = c.side[otherSide];
            e.otherType = kindWord(o.kind);
            e.hasOther = o.id > 0;
            e.other = o.id;
        }
        if (auto g = gaps.find({ci, pi}); g != gaps.end()) { e.hasGap = true; e.gap = g->second; }
        return e;
    };

    // 상대 쪽의 겉면 — 재는 파트 자신(self)과 이 계획이 지우는 파트는 뺀다(처음부터 없는 것처럼 잰다). 못 풀거나 남는 겉면이 없으면 false
    auto sideTrees = [&](const Side& s, long long self, bool after, std::vector<const FaceTree*>& trees, std::vector<std::unique_ptr<FaceTree>>& own, bool& thin) {
        std::set<int> pids;
        if (s.kind == Kind::Part) pids.insert(s.id);
        else if (s.kind == Kind::All) pids = allPids;
        else if (s.kind == Kind::PartSet || s.kind == Kind::Exempt) {
            const SetMembers& m = membersOf("PART", s.id);
            if (!m.found || !m.resolved) return false;
            if (s.kind == Kind::PartSet) pids.insert(m.ids.begin(), m.ids.end());
            else {
                pids = allPids;
                for (int v : m.ids) pids.erase(v);
            }
        } else if (s.kind == Kind::Segment || s.kind == Kind::Node || s.kind == Kind::Shell) {
            const SetMembers& m = membersOf(typeOf(s.kind), s.id);
            if (!m.found || !m.resolved) return false;
            std::vector<Face> fs;
            auto put = [&](const std::array<int, 4>& n) {
                Face f;
                if (!surfaces.faceOf(n, after, f)) return false;
                f.half = surfaces.halfAt(n, after);
                fs.push_back(f);
                return true;
            };
            for (const auto& g : m.segments) if (!put(g)) return false;
            for (int v : m.ids) {
                if (s.kind == Kind::Node) { if (!put({v, 0, 0, 0})) return false; continue; }
                const Element* e = in.mesh->getElement(v);
                if (!e || e->type != ElementType::QUAD4 || !put({e->nodeIds[0], e->nodeIds[1], e->nodeIds[2], e->nodeIds[3]})) return false;
            }
            own.push_back(std::make_unique<FaceTree>(std::move(fs)));
            trees.push_back(own.back().get());
            return !own.back()->empty();
        } else {
            return false;
        }
        pids.erase(static_cast<int>(self));
        for (long long d : in.deleted) pids.erase(static_cast<int>(d));
        trees = surfaces.of(pids, after);
        thin = thin || std::any_of(pids.begin(), pids.end(), [&](int v) { return surfaces.thinUnknown.count(v) != 0; });
        return std::any_of(trees.begin(), trees.end(), [](const FaceTree* t) { return !t->empty(); });
    };
    // 닿음의 여유 — 조각 좌표를 덱 글자로 되읽은 반올림(rebind 의 덱 잣대)
    auto roundOff = [](const NewPart& p) {
        double absMax = 0;
        for (const auto& f : p.faces)
            for (int k = 0; k < f.n; ++k)
                absMax = std::max({absMax, std::fabs(f.p[static_cast<size_t>(k)].x), std::fabs(f.p[static_cast<size_t>(k)].y), std::fabs(f.p[static_cast<size_t>(k)].z)});
        return rebind::deckTolerance(p.meanEdge, absMax);
    };
    auto basis = [&](size_t pi) { return parts[pi].hasLike && !parts[pi].likeGone; };

    for (size_t pi = 0; pi < parts.size(); ++pi) {
        const NewPart& p = parts[pi];
        carryover::AddedContacts& row = res.rows[pi];
        row.present = true;
        row.hasLike = p.hasLike;
        row.likePid = p.like;
        row.hasDistance = p.hasDistance;
        row.distance = p.distance;
        for (const auto& c : contacts)
            if (c.readable && c.keepsApart && wholeModel(c.side[0], pi) && (c.single || wholeModel(c.side[1], pi))) row.coveredByAll = true;

        if (!basis(pi)) {
            row.review.push_back(note("no_basis", !p.hasLike ? "계획에 닮은 옛 파트의 덱 PID 가 없다 — 물려받을 근거가 없다"
                                                             : "닮은 옛 파트 PID " + std::to_string(p.like) + " 가 덱에 없거나 이 계획이 지운다 — 물려받을 근거가 없다"));
            continue;
        }
        const int B = static_cast<int>(p.like), N = static_cast<int>(p.pid);
        const double eps = roundOff(p), touchD = 0.05 * p.meanEdge + eps;

        std::map<std::string, std::pair<size_t, std::string>> unread;   // 읽지 못한 접촉 키워드 → (수, 까닭)
        for (size_t ci = 0; ci < contacts.size(); ++ci) {
            const Contact& c = contacts[ci];
            if (!c.readable) {
                auto& u = unread["*CONTACT_" + c.d.type];
                ++u.first;
                u.second = c.why;
                continue;
            }
            bool asPart[2] = {false, false}, asSet[2] = {false, false}, named = false;
            for (int s = 0; s < 2; ++s) {
                const Side& sd = c.side[s];
                const std::string pre = c.tied ? "tied_" : "";
                if (sd.kind == Kind::Part && sd.id == B) {
                    asPart[s] = named = true;
                } else if (sd.kind == Kind::PartSet) {
                    const int in1 = ct_setHas(sets, sd.id, "PART", B);
                    if (in1 < 0) row.review.push_back(reviewOf(c, "part_set", "파트 세트 " + std::to_string(sd.id) + " 의 멤버를 풀지 못해 옛 파트가 드는지 모른다"));
                    if (in1 != 1) continue;
                    named = true;
                    asSet[s] = ct_setHas(sets, sd.id, "PART", N) != 1;
                } else if (sd.kind == Kind::Segment || sd.kind == Kind::Node || sd.kind == Kind::Shell) {
                    const int in1 = listHas(sd.kind, sd.id, B);
                    if (in1 == 0) continue;
                    const std::string what = pre + (sd.kind == Kind::Segment ? "segment" : sd.kind == Kind::Node ? "node_set" : "shell_set");
                    row.review.push_back(reviewOf(c, what, in1 < 0 ? std::string("세트 ") + std::to_string(sd.id) + " 를 풀지 못해 옛 파트가 드는지 모른다"
                                                                   : std::string("옛 파트의 ") + (sd.kind == Kind::Segment ? "면" : sd.kind == Kind::Node ? "절점" : "요소") +
                                                                         " 목록이라 옮길 수 없다"));
                } else if (sd.kind == Kind::Exempt && ct_setHas(sets, sd.id, "PART", B) == 1) {
                    row.review.push_back(reviewOf(c, "part_set_exempt", "옛 파트는 이 접촉에서 빠져 있다(뺀 파트 세트 " + std::to_string(sd.id) +
                                                                            ") — 새 파트는 그 세트에 없어 든다 · 뺄지 사람이 정한다"));
                } else if ((sd.kind == Kind::All || sd.kind == Kind::Exempt) && sd.box != 0) {
                    row.review.push_back(reviewOf(c, "contact_box", "모든 파트를 상자 " + std::to_string(sd.box) + " 안에서만 받는 접촉이라 새 파트가 드는지 재지 않았다"));
                } else if (sd.kind == Kind::Unknown) {
                    row.review.push_back(reviewOf(c, "contact_unread", "SURFATYP 7(가지 — *SET_PART_TREE)은 파트로 풀지 않는다"));
                }
            }
            if (!named) continue;
            if (c.transducer) {
                row.review.push_back(reviewOf(c, "force_transducer", "힘을 재는 카드라 파트 사이를 막지 않는다 — 새 파트의 힘도 잴지 사람이 정한다"));
                continue;
            }
            if (row.coveredByAll && !c.tied) {   // 규칙 1 — 일반 접촉은 물려주지 않고 그렇다고 적는다. 묶음은 전체 접촉이 대신하지 않아 규칙 4 로 간다(사용자 결정 12-22)
                row.review.push_back(reviewOf(c, "covered_by_all", "전체 접촉이 이미 새 파트를 품어 일반 접촉은 물려주지 않았다"));
                continue;
            }
            for (int s = 0; s < 2; ++s) {   // 규칙 7 — 상대가 이 계획에서 지워진다
                const Side& opp = c.side[1 - s];
                if (asPart[s] && !c.single && opp.kind == Kind::Part && opp.id != B && in.deleted.count(opp.id)) {
                    row.review.push_back(reviewOf(c, "other_deleted", "상대 PID " + std::to_string(opp.id) + " 를 이 계획이 지운다"));
                    asPart[s] = false;
                }
            }
            if (c.tied) {   // 규칙 4 — 새 파트가 상대에 닿을 때만
                double gap = -1;
                for (int s = 0; s < 2; ++s)
                    if (asPart[s]) asSet[1 - s] = false;   // 한쪽이 옛 파트 · 상대 세트에도 옛 파트 — 베낀 접촉이 이미 둘을 묶는다(이중 짝)
                for (int s = 0; s < 2; ++s) {
                    if (!asPart[s] && !asSet[s]) continue;
                    const Side& opp = c.single ? c.side[s] : c.side[1 - s];
                    if (opp.kind == Kind::Part && opp.id == B) continue;   // 옛 파트가 자신과 묶인다 — 베끼면 새 파트가 자신과 묶인다
                    std::vector<std::unique_ptr<FaceTree>> own;
                    std::vector<const FaceTree*> before, after;
                    std::string why;
                    bool thin = p.thinUnknown;
                    double dn = kInf;
                    if (p.faces.empty() || !sideTrees(opp, p.pid, true, after, own, thin)) {
                        why = "겉면을 재지 못해 새 파트가 상대에 닿는지 모른다";
                    } else {
                        const double db = sideTrees(opp, p.like, false, before, own, thin) ? reach(surfaces.of({B}, false)[0]->faces(), before) : kInf;
                        dn = reach(p.faces, after);
                        const double limitD = std::max(std::isfinite(db) ? db + eps : 0.0, touchD);
                        if (dn > limitD)
                            why = "새 파트의 겉면이 상대에서 " + num(dn) + " 떨어져 묶지 않았다(허용 " + num(limitD) +
                                  " — 옛 파트의 거리와 새 파트 평균 모서리의 5 % 가운데 큰 값 · 셸은 두께의 절반을 뺀다" +
                                  (thin || surfaces.thinUnknown.count(B) ? " · 두께를 모르는 셸은 0 으로 쟀다)" : ")");
                    }
                    if (why.empty()) {
                        if (dn > touchD) gap = std::max(gap, dn);
                        continue;
                    }
                    row.review.push_back(reviewOf(c, std::isfinite(dn) ? "tied_apart" : "tied_unmeasured", why));
                    asPart[s] = asSet[s] = false;
                }
                if (gap >= 0) gaps[{ci, pi}] = gap;
            }
            for (int s = 0; s < 2; ++s)
                if ((asPart[s] || asSet[s]) && c.side[s].box != 0)
                    row.review.push_back(reviewOf(c, "contact_box", "옛 파트 쪽에 상자 " + std::to_string(c.side[s].box) +
                                                                        " 가 붙어 있어 새 파트는 상자 안의 것만 든다 — 상자 안에 있는지는 재지 않았다"));
            if (asPart[0] || asPart[1]) {
                const std::string local = c.main ? std::string() : localParam(c.d.startLine, c.d.endLine);
                if (!local.empty()) {
                    row.review.push_back(reviewOf(c, "include_contact", "접촉이 인클루드의 *PARAMETER_LOCAL 이름 &" + local + " 를 써 주 덱에 베끼면 값이 없다"));
                    continue;
                }
                Copy k;
                k.contact = ci;
                k.part = pi;
                for (int s = 0; s < 2; ++s) {
                    k.side[s] = asPart[s];
                    k.widen[s] = asSet[s] && asPart[1 - s];
                    if (k.widen[s]) asSet[s] = false;
                }
                copies.push_back(k);
            }
            for (int s = 0; s < 2; ++s)
                if (asSet[s]) joins[{ci, s}].insert(pi);
        }
        for (const auto& [kw, u] : unread)
            row.review.push_back(note("contact_unread", kw + " " + std::to_string(u.first) + " 개 — " + u.second + " · 옛 파트가 걸렸는지 모른다", kw));
        // 규칙 5 — 연결은 짓지 않는다. 묶는 접촉(tie)은 위에서 보았고 질량(mass)은 잇는 것이 아니다
        for (const auto& r : half.parts) {
            if (r.pid != p.like) continue;
            for (const auto& cn : r.connections) {
                if (cn.type == "mass" || (cn.type == "tie" && !has(cn.rule, "*CONSTRAINED_"))) continue;
                row.review.push_back(note(cn.type, "옛 파트에 닿은 연결 " + std::to_string(cn.count) + " 개 — 새 파트에는 짓지 않았다(" + cn.rule + ")"));
            }
        }
        std::map<std::string, std::string> open;
        for (const auto& u : half.unresolved)
            if (u.what == "connection") open.emplace(u.keyword, u.why);
        for (const auto& [kw, why] : open) row.review.push_back(note("connection_unread", kw + " — " + why + " · 옛 파트가 이어졌는지 모른다", kw));
    }

    // ── 파트 세트(규칙 3) — 주 덱의 세트이고 쓰는 것이 모두 같은 새 파트를 받는 접촉이면 더하고, 아니면(인클루드의 세트도 — 사용자 결정 12-22)
    //    세트를 주 덱에 베껴 접촉이 가리키게 한다 ──
    std::map<std::pair<size_t, int>, int> repoint;    // (접촉, 쪽) → 새 SID(report 면 0)
    std::map<std::pair<size_t, int>, std::string> joinHow;
    std::map<int, std::set<size_t>> addTo;            // 제자리에 더할 세트 → 새 파트들
    struct SetCopy { int from = 0, to = 0; std::set<size_t> who; };
    std::vector<SetCopy> setCopies;
    auto badSet = [&](int sid) {                      // 고치거나 베낄 수 없는 꼴의 까닭(없으면 빈 글자)
        std::vector<const SetDef*> defs;
        for (const auto& s : sets)
            if (s.type == "PART" && s.id == sid) defs.push_back(&s);
        const std::string name = "파트 세트 " + std::to_string(sid);
        if (defs.size() != 1) return name + " 의 정의가 " + std::to_string(defs.size()) + " 개다";
        const SetDef& d = *defs[0];
        if (!d.dialect.empty() && d.dialect != "GENERATE") return name + " 는 _" + d.dialect + " 꼴이라 파트를 더하지 않는다";
        if (keywordFieldWidth(L[static_cast<size_t>(d.startLine)], in.deckFw) == 20) return name + " 는 20 칸 꼴(키워드 `+`)이라 고쳐 쓰지 않는다";
        if (!in.isMain(static_cast<size_t>(d.startLine)))
            if (const std::string local = localParam(d.startLine, d.endLine); !local.empty())
                return name + " 가 인클루드의 *PARAMETER_LOCAL 이름 &" + local + " 를 써 주 덱에 베끼면 값이 없다";
        return std::string();
    };
    auto setDef = [&](int sid) -> const SetDef& {
        return *std::find_if(sets.begin(), sets.end(), [&](const SetDef& s) { return s.type == "PART" && s.id == sid; });
    };
    auto copySet = [&](int sid, const std::set<size_t>& who) {
        const int to = in.inherit ? in.newSid() : 0;
        setCopies.push_back({sid, to, who});
        return to;
    };
    {
        std::set<int> sids;
        for (const auto& kv : joins) sids.insert(contacts[kv.first.first].side[kv.first.second].id);
        const auto others = otherSetUsers(body, in.deckFw, sids);
        for (int sid : sids) {
            auto drop = [&](const std::pair<size_t, int>& key, const std::string& what, const std::string& why) {
                for (size_t pi : joins[key]) res.rows[pi].review.push_back(reviewOf(contacts[key.first], what, why));
                joins.erase(key);
            };
            std::vector<std::pair<size_t, int>> keys;
            std::set<std::set<size_t>> groups;
            bool onlyContacts = !others.count(sid);
            for (size_t ci = 0; ci < contacts.size(); ++ci) {
                const Contact& c = contacts[ci];
                if (!c.readable && c.d.cardLine[0] >= 0 && !otherContactLayout(c.d.type)) {   // 읽지 못한 접촉도 이 세트를 쓸 수 있다
                    const std::string& card = L[static_cast<size_t>(c.d.cardLine[0])];
                    if (card.find('&') != std::string::npos) onlyContacts = false;
                    looseNumbers(card, keywordFieldWidth(L[static_cast<size_t>(c.d.startLine)], in.deckFw), [&](long long v) { if (v == sid) onlyContacts = false; });
                }
                for (int s = 0; s < 2; ++s) {
                    const Side& sd = c.side[s];
                    if (!c.readable || sd.id != sid || (sd.kind != Kind::PartSet && sd.kind != Kind::Exempt)) continue;
                    const auto it = joins.find({ci, s});
                    if (it == joins.end()) { onlyContacts = false; continue; }   // 새 파트를 받지 않는 접촉도 그 세트를 쓴다
                    keys.push_back({ci, s});
                    groups.insert(it->second);
                }
            }
            if (const std::string bad = badSet(sid); !bad.empty()) {
                for (const auto& k : keys) drop(k, "part_set", bad);
                continue;
            }
            if (onlyContacts && groups.size() == 1 && in.isMain(static_cast<size_t>(setDef(sid).startLine))) {
                addTo[sid] = *groups.begin();
                for (const auto& k : keys) joinHow[k] = "set_add";
                continue;
            }
            for (const auto& k : keys)
                if (!contacts[k.first].main)
                    drop(k, "include_contact", "파트 세트 " + std::to_string(sid) + " 에 더할 수 없어(다른 카드도 쓰거나 인클루드에 있다) 접촉이 새 세트를 가리켜야 하는데 그 접촉이 "
                                                   "인클루드 파일에 있다 — 주 덱만 고친다");
            for (const auto& g : groups) {
                std::vector<std::pair<size_t, int>> mine;
                for (const auto& k : keys)
                    if (auto it = joins.find(k); it != joins.end() && it->second == g) mine.push_back(k);
                if (mine.empty()) continue;
                const int to = copySet(sid, g);
                for (const auto& k : mine) { repoint[k] = to; joinHow[k] = "set_copy"; }
            }
        }
        // 한쪽이 옛 파트 · 상대 세트에도 옛 파트가 든 접촉 — 원래 세트에 더하면 같은 짝이 두 접촉에 든다. 베낀 접촉만 새 파트를 더한 사본을 가리킨다
        std::map<std::pair<size_t, int>, std::set<size_t>> before;   // 같은 접촉을 먼저 베낀 새 파트들(둘 사이는 뒤의 접촉이 한 번 받는다)
        for (auto& k : copies)
            for (int s = 0; s < 2; ++s) {
                if (!k.widen[s]) continue;
                const int sid = contacts[k.contact].side[s].id;
                if (const std::string bad = badSet(sid); !bad.empty()) {
                    res.rows[k.part].review.push_back(reviewOf(contacts[k.contact], "part_set", bad + " — 베낀 접촉에 새 파트 자신은 들지 않는다"));
                    k.widen[s] = false;
                    continue;
                }
                auto& who = before[{k.contact, s}];
                who.insert(k.part);
                k.who = who;
                if (auto it = joins.find({k.contact, s}); it != joins.end()) k.who.insert(it->second.begin(), it->second.end());
                k.newSet = copySet(sid, k.who);
            }
    }

    // ── 보고 줄 · 새 CID ──
    // 새 CID 는 덱의 CID(매개변수의 값까지)와 CID 없는 접촉의 차례 번호(Vol_I *CONTACT ID 카드) 위로 매긴다
    int cidFloor = 0;
    std::string cidParam;                             // 값을 못 찾은 CID 매개변수
    const bool anyNoId = std::any_of(contacts.begin(), contacts.end(), [](const Contact& c) { return !c.d.hasId; });
    const int total = static_cast<int>(contacts.size() + copies.size());
    if (anyNoId) cidFloor = total;
    std::set<long long> cids;
    for (const auto& c : contacts) {
        if (!c.d.hasId) continue;
        cids.insert(c.d.idCid);
        if (c.d.idCid > 0 || c.d.idLine < 0) continue;
        const std::string cell = kw_tok10(L[static_cast<size_t>(c.d.idLine)]).empty() ? std::string() : kw_tok10(L[static_cast<size_t>(c.d.idLine)])[0];
        for (const auto& name : paramNames(cell)) {
            bool found = false;
            for (const auto& b : blocks)
                if (starts(b.kw, "*PARAMETER"))
                    eachParam(L, b, [&](const std::string& n, const std::string& v) {
                        long long x = 0;
                        if (n != name || !carryover::integralField(v, x) || x <= 0 || x > std::numeric_limits<int>::max()) return;
                        found = true;
                        cids.insert(x);
                        cidFloor = std::max(cidFloor, static_cast<int>(x));
                    });
            if (!found) cidParam = name;
        }
    }
    std::vector<int> copyCid(copies.size(), 0);
    for (size_t k = 0; k < copies.size(); ++k) {
        const Copy& cp = copies[k];
        const Contact& c = contacts[cp.contact];
        const bool two = cp.side[0] && cp.side[1];
        carryover::ContactCarry e = carryOf(cp.contact, cp.part, "copy", c.single ? -1 : two ? 1 : cp.side[0] ? 1 : 0);
        if (two) e.other = parts[cp.part].pid;   // 옛 파트가 자신과 닿던 접촉 — 상대도 새 파트가 된다
        if (cp.widen[0] || cp.widen[1]) { e.set = c.side[cp.widen[0] ? 0 : 1].id; e.newSet = cp.newSet; }
        if (in.inherit && c.d.hasId) {
            copyCid[k] = in.newCid(cidFloor);
            e.hasTo = true;
            e.to = copyCid[k];
        }
        (in.inherit ? res.rows[cp.part].inherited : res.rows[cp.part].inheritable).push_back(e);
        if (!in.inherit) continue;
        if (c.d.hasId && !cidParam.empty())
            res.rows[cp.part].review.push_back(reviewOf(c, "contact_id", "덱에 CID 를 매개변수 &" + cidParam + " 로 준 접촉이 있는데 그 값을 찾지 못했다 — 새 CID " +
                                                                             std::to_string(copyCid[k]) + " 와 겹치는지 모른다"));
        if (!c.d.hasId) {   // 베낀 접촉도 CID 가 없다 — LS-DYNA 가 매기는 차례 번호가 덱의 CID 와 겹칠 수 있다
            const auto hit = std::find_if(cids.begin(), cids.end(), [&](long long v) { return v > static_cast<long long>(contacts.size()) && v <= total; });
            if (hit != cids.end())
                res.rows[cp.part].review.push_back(reviewOf(c, "contact_id", "베낀 접촉에 CID 가 없어 LS-DYNA 가 차례 번호를 매긴다 — 덱의 CID " + std::to_string(*hit) +
                                                                                 " 와 겹칠 수 있다"));
        }
    }
    for (const auto& [key, who] : joins) {
        const Contact& c = contacts[key.first];
        for (size_t pi : who) {
            carryover::ContactCarry e = carryOf(key.first, pi, joinHow[key].c_str(), c.single ? -1 : 1 - key.second);
            e.set = c.side[key.second].id;
            if (auto it = repoint.find(key); it != repoint.end()) e.newSet = it->second;
            if (in.inherit) { e.hasTo = e.hasFrom; e.to = e.from; }
            (in.inherit ? res.rows[pi].inherited : res.rows[pi].inheritable).push_back(e);
        }
    }

    // ── 둘을 함께 받는 접촉이 있나 — 덱에 있는 것과(carried 면) 물려받는 것까지 ──
    auto holds = [&](size_t ci, int s, size_t pi, bool carried) {
        const Side& sd = contacts[ci].side[s];
        const auto it = joins.find({ci, s});
        if (carried && it != joins.end() && it->second.count(pi)) return sd.box != 0 ? -1 : 1;
        return insideNew(sd, pi);
    };
    // 새 파트 a 와 상대(in2(접촉, 쪽) 가 드는지 답한다)를 함께 받는 접촉 — tiedOnly 면 붙이는 접촉만. doubt 는 모르는 접촉 수
    using Holds = std::function<int(size_t, int)>;
    auto shared = [&](size_t a, const Holds& in2, const std::function<bool(const Copy&, int)>& inCopy, bool carried, bool tiedOnly, int& doubt) {
        doubt = 0;
        for (size_t ci = 0; ci < contacts.size(); ++ci) {
            const Contact& c = contacts[ci];
            if (c.transducer || c.modifier || (tiedOnly && !c.tied)) continue;
            const int h = !c.readable ? -1
                          : c.single  ? both(holds(ci, 0, a, carried), in2(ci, 0))
                                      : either(both(holds(ci, 0, a, carried), in2(ci, 1)), both(holds(ci, 1, a, carried), in2(ci, 0)));
            if (h == 1) return true;
            doubt += h < 0 ? 1 : 0;
        }
        for (const auto& k : copies) {
            const Contact& c = contacts[k.contact];
            if (!carried || (tiedOnly && !c.tied)) continue;
            for (int s = 0; s < 2; ++s) {
                if (!k.side[s] || k.part != a || c.single) continue;
                const int h = both(c.side[s].box != 0 ? -1 : 1, inCopy(k, 1 - s) ? 1 : k.side[1 - s] ? 0 : in2(k.contact, 1 - s));
                if (h == 1) return true;
                doubt += h < 0 ? 1 : 0;
            }
        }
        return false;
    };
    auto sharedNew = [&](size_t a, size_t b, bool tiedOnly) {
        int d1 = 0, d2 = 0;
        auto one = [&](size_t x, size_t y, int& d) {
            return shared(x, [&](size_t ci, int s) { return holds(ci, s, y, true); },
                          [&](const Copy& k, int s) { return k.widen[s] && k.who.count(y) != 0; }, true, tiedOnly, d);
        };
        return one(a, b, d1) || one(b, a, d2);
    };
    auto sharedOld = [&](size_t a, int q, bool carried, int& doubt) {
        return shared(a, [&](size_t ci, int s) { return insideOld(contacts[ci].side[s], q); }, [](const Copy&, int) { return false; }, carried, false, doubt);
    };
    // 옛 파트 둘을 붙이던 접촉이 있나
    auto tiedOld = [&](int a, int b) {
        return a != b && std::any_of(contacts.begin(), contacts.end(), [&](const Contact& c) {
            if (!c.readable || !c.tied) return false;
            if (c.single) return insideOld(c.side[0], a) == 1 && insideOld(c.side[0], b) == 1;
            return (insideOld(c.side[0], a) == 1 && insideOld(c.side[1], b) == 1) || (insideOld(c.side[0], b) == 1 && insideOld(c.side[1], a) == 1);
        });
    };

    // ── 규칙 7 — 새 파트 둘이 서로 닿는데 둘을 함께 받는 접촉이 (물려받은 뒤에도) 없다. 함께 받아도 닮은 옛 파트 둘을 붙이던 접촉이 없으면 그렇다고 적는다 ──
    for (size_t a = 0; a < parts.size(); ++a)
        for (size_t b = a + 1; b < parts.size(); ++b) {
            if (parts[a].faces.empty() || parts[b].faces.empty()) continue;
            const bool apart = !sharedNew(a, b, false);
            const bool loose = !apart && basis(a) && basis(b) && tiedOld(static_cast<int>(parts[a].like), static_cast<int>(parts[b].like)) && !sharedNew(a, b, true);
            if (!apart && !loose) continue;
            const double limitD = 0.05 * std::max(parts[a].meanEdge, parts[b].meanEdge);
            if (FaceTree(parts[b].faces).distance(parts[a].faces, kInf) > limitD) continue;
            for (const auto& [me, other] : {std::make_pair(a, b), std::make_pair(b, a)})
                res.rows[me].review.push_back(note("new_parts_touch",
                                                   "새 파트 PID " + std::to_string(parts[other].pid) +
                                                       (apart ? " 과 닿는데 둘을 함께 받는 접촉이 없다 — 새 파트끼리의 접촉은 짓지 않는다"
                                                              : " 과 닿는데 닮은 옛 파트 둘(PID " + std::to_string(parts[me].like) + " · " + std::to_string(parts[other].like) +
                                                                    ")을 붙이던 접촉이 새 파트 둘은 붙이지 않는다 — 새 파트끼리의 묶음은 짓지 않는다"),
                                                   "", parts[other].pid));
        }

    // ── 닿은 이웃(사용자 결정 12-22) — 새 파트가 닿은 옛 파트마다 둘을 함께 받는 접촉이 없으면 적는다. 어떤 접촉을 걸지는 사람이 정한다 ──
    auto touching = [&](size_t pi) {
        const NewPart& p = parts[pi];
        auto unmeasured = [&](const std::string& why, long long q) { res.rows[pi].review.push_back(note("touch_unmeasured", why, "", q)); };
        if (p.faces.empty()) return unmeasured("새 파트의 겉면을 재지 못해 어느 옛 파트에 닿는지 모른다", 0);
        const double touchD = 0.05 * p.meanEdge + roundOff(p);
        Vector3D lo = p.faces[0].p[0], hi = lo;
        double thick = 0;
        for (const auto& f : p.faces) {
            thick = std::max(thick, f.half);
            for (int k = 0; k < f.n; ++k) {
                const Vector3D& v = f.p[static_cast<size_t>(k)];
                lo = Vector3D(std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z));
                hi = Vector3D(std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z));
            }
        }
        for (int q : surfaces.near(lo, hi, touchD + thick)) {
            int doubt = 0, later = 0;
            const bool shared = sharedOld(pi, q, in.inherit, doubt);
            if (shared && !in.velocity) continue;
            const double d = reach(p.faces, surfaces.of({q}, true));
            if (!(d <= touchD)) continue;
            res.velocity[pi].from.push_back(q);
            if (shared) continue;
            res.touching[pi].push_back(q);
            const bool thin = p.thinUnknown || surfaces.thinUnknown.count(q);
            res.rows[pi].review.push_back(note("old_part_touch",
                                               "옛 파트 PID " + std::to_string(q) + " 와 닿는데(겉면 사이 " + num(d) + (thin ? " · 두께를 모르는 셸은 0 으로 쟀다" : "") + ") 둘을 함께 받는 접촉이 " +
                                                   (doubt ? "읽은 접촉 가운데 없다(드는지 모르는 접촉 " + std::to_string(doubt) + " 개)" : std::string("없다")) +
                                                   " — 어떤 접촉을 걸지 사람이 정한다" +
                                                   (!in.inherit && sharedOld(pi, q, true, later) ? " · 물려받는 접촉(inherit)은 둘을 함께 받는다" : ""),
                                               "", q));
        }
        // 두께를 모르는 셸은 0 으로 쟀으니 「안 닿는다」 를 믿을 수 없다 — 함께 받는 접촉이 없는 것만 한 줄로
        std::string thin;
        size_t count = 0;
        long long closest = 0;
        double best = kInf;
        for (int q : surfaces.near(lo, hi, kInf)) {
            int doubt = 0;
            if (!p.thinUnknown && !surfaces.thinUnknown.count(q)) continue;
            if (std::count(res.touching[pi].begin(), res.touching[pi].end(), q) || sharedOld(pi, q, in.inherit, doubt)) continue;
            if (!count++ && p.thinUnknown) break;   // 새 파트 자신의 두께를 모른다 — 이웃을 하나씩 대지 않는다
            if (count <= 8) thin += (count > 1 ? " · " : "") + std::to_string(q);
            const double d = surfaces.of({q}, true)[0]->distance(p.faces, best);
            if (d < best) { best = d; closest = q; }
        }
        if (count && p.thinUnknown) unmeasured("새 파트의 셸 두께를 몰라 0 으로 쟀다 — 닿는 옛 파트가 더 있을 수 있다", 0);
        else if (count) unmeasured("두께를 모르는 셸 PID " + thin + (count > 8 ? " … 모두 " + std::to_string(count) + " 개" : "") + " 를 두께 0 으로 쟀다 — 닿는지 모른다(가장 가까운 PID " +
                                       std::to_string(closest) + " 까지 " + num(best) + ")", closest);
    };
    for (size_t pi = 0; pi < parts.size(); ++pi) {
        touching(pi);
        bool any = false;
        for (size_t ci = 0; ci < contacts.size(); ++ci) {
            const Contact& c = contacts[ci];
            if (c.transducer || c.modifier) continue;
            const int h = !c.readable ? -1 : either(holds(ci, 0, pi, in.inherit), holds(ci, 1, pi, in.inherit));
            any = any || h == 1;
            res.doubt[pi] += h < 0 ? 1 : 0;
        }
        for (const auto& k : copies) {
            if (!in.inherit || k.part != pi) continue;
            const bool box = contacts[k.contact].side[k.side[0] ? 0 : 1].box != 0;
            any = any || !box;
            res.doubt[pi] += box ? 1 : 0;
        }
        res.noContact[pi] = !any;
    }

    // ── 접촉 밖의 카드(사용자 결정 12-22) — 옛 파트를 담은 카드 가운데 새 파트가 빠진 것. 덱은 고치지 않는다 ──
    for (size_t pi = 0; pi < parts.size(); ++pi) {
        if (!basis(pi)) continue;
        const NewPart& p = parts[pi];
        const int B = static_cast<int>(p.like), N = static_cast<int>(p.pid);
        carryover::AddedContacts& row = res.rows[pi];
        // 카드의 한 칸이 그 파트를 담나(1 · 0 · -1)
        auto inOld = [&](const CardRef& r) {
            const int id = r.id > std::numeric_limits<int>::max() ? 0 : static_cast<int>(r.id);
            switch (r.by) {
                case CardRef::By::All: return 1;
                case CardRef::By::Part: return id == B ? 1 : 0;
                case CardRef::By::PartSet: return ct_setHas(sets, id, "PART", B);
                case CardRef::By::NodeSet: return listHas(Kind::Node, id, B);
                case CardRef::By::Node: return idsOf(B).nodes.count(id) ? 1 : 0;
                default: return -1;
            }
        };
        auto inNew = [&](const CardRef& r) {
            const int id = r.id > std::numeric_limits<int>::max() ? 0 : static_cast<int>(r.id);
            switch (r.by) {
                case CardRef::By::All: return 1;
                case CardRef::By::Part: return id == N ? 1 : 0;
                case CardRef::By::PartSet: return ct_setHas(sets, id, "PART", N);
                case CardRef::By::NodeSet: return both(ct_setHas(sets, id, "NODE", static_cast<int>(p.nodeLo)), ct_setHas(sets, id, "NODE", static_cast<int>(p.nodeHi)));
                case CardRef::By::Node: return r.id >= p.nodeLo && r.id <= p.nodeHi ? 1 : 0;
                default: return -1;
            }
        };
        std::set<int> only;   // 옛 파트는 들고 새 파트는 없는 파트 세트
        for (const auto& s : sets)
            if (s.type == "PART" && ct_setHas(sets, s.id, "PART", B) == 1 && ct_setHas(sets, s.id, "PART", N) != 1) only.insert(s.id);
        std::map<std::string, std::pair<size_t, std::string>> unknown;   // 키워드 → (수, 까닭)
        std::set<std::string> velocity;
        bool moves = false;
        for (const auto& b : blocks) {
            std::set<std::string> lack;
            std::string open;
            const bool known = cardRefs(body, b, in.deckFw, [&](const CardRef& r) {
                if (r.still) return;
                const int o = inOld(r), n = inNew(r);
                const std::string name = r.by == CardRef::By::All       ? "모든 파트"
                                         : r.by == CardRef::By::Part    ? "PID " + std::to_string(r.id)
                                         : r.by == CardRef::By::PartSet ? "파트 세트 " + std::to_string(r.id)
                                         : r.by == CardRef::By::NodeSet ? "절점 세트 " + std::to_string(r.id)
                                                                        : std::string("절점");
                if (r.by == CardRef::By::Unread) open = "번호 칸을 읽지 못했다(매개변수 등)";
                else if (o < 0 || (o == 1 && n < 0)) open = name + " 의 멤버를 풀지 못했다";
                else if (o == 1 && n == 0) lack.insert((r.except ? "빼는 " : "") + name);
                else if (o == 1 && r.box != 0) open = name + " 가운데 상자 안의 것만 담는다";
                if (r.except || !isInitialVelocity(b.kw)) return;
                if (o == 1) velocity.insert(b.kw);
                moves = moves || n == 1;
            });
            if (known) {
                if (!lack.empty()) {
                    std::string names;
                    for (const auto& s : lack) names += (names.empty() ? "" : " · ") + s;
                    carryover::ContactReview r = note("missing_in_card", "옛 파트는 이 카드의 " + names + " 에 있는데 새 파트는 없다 — 이 카드가 새 파트에는 걸리지 않는다", b.kw);
                    r.line = in.place(b.kwLine, r.file);
                    row.review.push_back(r);
                }
                if (!open.empty()) { auto& u = unknown[b.kw]; ++u.first; u.second = open; }
                continue;
            }
            // 출력(*INTERFACE_SPRINGBACK 도) · 세트 · 연결(레시피가 낸다) · 마찰 표(아래)는 여기서 말하지 않는다
            if (starts(b.kw, "*DATABASE_") || starts(b.kw, "*INTERFACE_SPRINGBACK") || starts(b.kw, "*SET_") || starts(b.kw, "*CONSTRAINED_") || b.kw == "*DEFINE_FRICTION") continue;
            partSetNumbers(body, b, in.deckFw, only, [&](int sid) {
                auto& u = unknown[b.kw];
                ++u.first;
                u.second = "옛 파트가 든 파트 세트 번호 " + std::to_string(sid) + " 가 있는데 칸 뜻을 모른다";
            });
        }
        for (const auto& [kw, u] : unknown)
            row.review.push_back(note("card_unread", kw + " " + std::to_string(u.first) + " 개 — " + u.second + " · 새 파트도 걸리는지 모른다", kw));
        if (!moves) res.noVelocity[pi] = velocity;

        // 파트마다 준 마찰 — FS -2 는 *DEFINE_FRICTION 의 짝 줄 · FS -1 은 *PART_CONTACT. 새 파트의 것이 없으면 기본값(또는 0)이다
        std::set<std::string> said;
        for (size_t ci = 0; ci < contacts.size(); ++ci) {
            const Contact& c = contacts[ci];
            if (!c.readable || (c.d.fs != -2 && c.d.fs != -1)) continue;
            const bool mine = holds(ci, 0, pi, true) == 1 || holds(ci, 1, pi, true) == 1 ||
                              std::any_of(copies.begin(), copies.end(), [&](const Copy& k) { return k.contact == ci && k.part == pi; });
            if (!mine || either(insideOld(c.side[0], B), insideOld(c.side[1], B)) != 1) continue;
            if (c.d.fs == -1) {
                for (const auto& b : blocks) {
                    if (b.kw != "*PART_CONTACT") continue;
                    for (size_t k = 1; k < b.data.size(); k += 3) {   // 제목 · PID · 접촉 값
                        long long v = 0;
                        const auto f = kw_tok10(body[b.data[k]]);
                        if (!f.empty() && carryover::integralField(f[0], v) && v == B && said.insert(b.kw).second)
                            row.review.push_back(note("part_friction", "옛 파트의 마찰은 *PART_CONTACT 에 있는데(FS -1) 새 파트의 *PART 에는 없다", b.kw));
                    }
                }
                continue;
            }
            const size_t tables = static_cast<size_t>(std::count_if(blocks.begin(), blocks.end(), [](const cardcut::Block& b) { return b.kw == "*DEFINE_FRICTION"; }));
            for (const auto& b : blocks) {
                if (b.kw != "*DEFINE_FRICTION" || b.data.empty()) continue;
                long long id = 0;
                const auto head = kw_tok10(body[b.data[0]]);
                if (!head.empty()) carryover::integralField(head[0], id);
                if (tables > 1 && static_cast<double>(id) != c.d.fd) continue;   // 표가 여럿이면 FD 가 표 번호다
                std::set<std::string> lack, fresh;   // 옛 파트 · 새 파트의 짝(상대 칸의 글자 · 파트 세트면 표지까지)
                for (size_t k = 1; k < b.data.size(); ++k) {
                    const auto f = kw_tok10(body[b.data[k]]);
                    auto has1 = [&](size_t s, int pid) {
                        long long v = 0;
                        if (f.size() <= s || !carryover::integralField(f[s], v) || v <= 0 || v > std::numeric_limits<int>::max()) return false;
                        return f.size() > 6 + s && f[6 + s] == "PSET" ? ct_setHas(sets, static_cast<int>(v), "PART", pid) == 1 : v == pid;
                    };
                    for (size_t s : {size_t(0), size_t(1)}) {
                        const std::string mate = (f.size() > 1 - s ? f[1 - s] : "") + (f.size() > 7 - s ? f[7 - s] : "");
                        if (has1(s, B)) lack.insert(mate);
                        if (has1(s, N)) fresh.insert(mate);
                    }
                }
                for (const auto& m : fresh) lack.erase(m);
                if (!lack.empty() && said.insert(b.kw + std::to_string(id)).second)
                    row.review.push_back(note("part_friction", "마찰 표 " + std::to_string(id) + " 에 있는 옛 파트의 짝 " + std::to_string(lack.size()) +
                                                                   " 개가 새 파트에는 없다 — 표의 기본값으로 미끄러진다", b.kw));
            }
        }
    }

    // ── 맞닿은 이웃의 초기 속도(사용자 결정 12-23) — 이웃들의 속도가 하나로 정해질 때만 새 카드로 건다. 원래 카드 · 묶음은 두고, 못 정하면 까닭을 적는다 ──
    if (in.velocity) {
        InitialVelocities speeds(body, in.deckFw, sets, [&](size_t i) { return !localParam(static_cast<int>(i), static_cast<int>(i) + 1).empty(); });
        for (size_t pi = 0; pi < parts.size(); ++pi) {
            const NewPart& p = parts[pi];
            carryover::AddedVelocity& row = res.velocity[pi];
            row.present = true;
            if (!speeds.any()) { row.why = "덱에 초기 속도 카드가 없다"; continue; }
            const int mine = speeds.covers(static_cast<int>(p.pid), static_cast<int>(p.nodeLo), static_cast<int>(p.nodeHi), row.why);
            if (mine > 0) { row.why = "초기 속도 카드가 이미 새 파트를 담는다"; continue; }
            if (mine == 0 && p.faces.empty()) row.why = "새 파트의 겉면을 재지 못해 이웃을 모른다";
            else if (mine == 0 && row.from.empty()) row.why = "맞닿은 옛 파트가 없다";
            VelocityGiven g;
            std::string all;
            bool same = true;
            for (size_t k = 0; row.why.empty() && k < row.from.size(); ++k) {
                const int q = static_cast<int>(row.from[k]);
                std::vector<int> nodes(idsOf(q).nodes.begin(), idsOf(q).nodes.end());
                std::sort(nodes.begin(), nodes.end());
                const PartVelocity v = speeds.of(q, nodes);
                if (!v.why.empty()) { row.why = "맞닿은 이웃 PID " + std::to_string(q) + " 의 초기 속도를 정하지 못한다 — " + v.why; break; }
                if (k == 0) g.v = v;
                same = same && v.same(g.v);
                all += (k ? " · PID " : "PID ") + std::to_string(q) + " " + v.say();
            }
            if (row.why.empty() && !same) row.why = "맞닿은 이웃들의 초기 속도가 다르다 — " + all;
            if (!row.why.empty()) { res.velocityOpen[pi] = true; continue; }
            if (g.v.v.empty()) { row.why = "맞닿은 이웃에도 초기 속도가 없다"; continue; }
            g.pid = p.pid;
            g.nodes = p.nodes;
            g.generation = speeds.generation();
            if (!g.generation) row.set = g.sid = in.newSid();
            row.inherited = true;
            row.keyword = g.generation ? "*INITIAL_VELOCITY_GENERATION" : "*INITIAL_VELOCITY";
            res.noVelocity[pi].clear();
            for (auto& r : res.rows[pi].review)
                if (r.what == "missing_in_card" && isInitialVelocity(r.keyword)) r.why += " · 초기 속도는 맞닿은 이웃의 것을 새 카드로 걸었다(added[].velocity)";
            res.velocityBlocks.push_back("$\n$ === apply_carryover_plan — 새 파트 PID " + std::to_string(p.pid) + " 이 맞닿은 이웃의 초기 속도를 물려받았다(" + all + ") ===\n" +
                                         velocityBlocks(g));
            res.velocityGiven.push_back(std::move(g));
        }
    }
    if (!in.inherit || (copies.empty() && joins.empty())) return res;

    // ── 덱 편집(inherit) ──
    auto memberLines = [&](const SetDef& s, const std::set<size_t>& who) {   // 목록은 한 줄에 여덟 · 범위(_GENERATE)는 PID PID 짝 넷
        std::vector<std::string> out;
        size_t n = 0;
        for (size_t pi : who) {
            const bool gen = s.dialect == "GENERATE";
            if (n++ % (gen ? 4 : 8) == 0) out.emplace_back();
            out.back() += padded(parts[pi].pid) + (gen ? padded(parts[pi].pid) : std::string());
        }
        return out;
    };
    auto lastCard = [&](const SetDef& s) {   // 새 멤버를 이을 줄 — 끝의 주석 · 빈 줄 앞
        size_t k = static_cast<size_t>(s.endLine) - 1;
        while (k > static_cast<size_t>(s.headerLine) && (cardcut::isCommentLine(L[k]) || cardcut::isBlank(L[k]))) --k;
        return k;
    };
    for (const auto& [sid, who] : addTo) res.append[lastCard(setDef(sid))] = memberLines(setDef(sid), who);
    auto namesOf = [&](const std::set<size_t>& who) {
        std::string s;
        for (size_t pi : who) s += (s.empty() ? "" : ", ") + std::to_string(parts[pi].pid);
        return s;
    };
    for (const auto& sc : setCopies) {
        const SetDef& s = setDef(sc.from);
        std::string b = "$\n$ === apply_carryover_plan — 파트 세트 " + std::to_string(sc.from) + " 을 베껴 새 파트 " + namesOf(sc.who) + " 를 더했다 ===\n";
        for (size_t k = static_cast<size_t>(s.startLine); k <= lastCard(s); ++k) b += (static_cast<int>(k) == s.headerLine ? setField(L[k], 0, std::to_string(sc.to)) : L[k]) + "\n";
        for (const auto& l : memberLines(s, sc.who)) b += l + "\n";
        res.blocks.push_back(b);
    }
    for (const auto& [key, sid] : repoint) {
        const size_t line = static_cast<size_t>(contacts[key.first].d.cardLine[0]);
        auto it = res.replace.emplace(line, L[line]).first;
        it->second = setField(it->second, static_cast<size_t>(key.second), std::to_string(sid));
    }
    for (size_t k = 0; k < copies.size(); ++k) {
        const Contact& c = contacts[copies[k].contact];
        const NewPart& p = parts[copies[k].part];
        size_t end = static_cast<size_t>(c.d.endLine);
        while (end > static_cast<size_t>(c.d.startLine) + 1 && cardcut::isCommentLine(L[end - 1])) --end;   // 끝 주석은 다음 블록의 머리말이다
        const std::string old = c.d.hasId ? "CID " + std::to_string(c.d.idCid) : "CID 없음";
        std::string b = "$\n$ === apply_carryover_plan — 새 파트 PID " + std::to_string(p.pid) + " 이 닮은 옛 파트 PID " + std::to_string(p.like) +
                        " 의 접촉(" + old + ")을 물려받았다 ===\n";
        for (size_t i = static_cast<size_t>(c.d.startLine); i < end; ++i) {
            std::string l = L[i];
            if (auto r = res.replace.find(i); r != res.replace.end()) l = r->second;
            if (static_cast<int>(i) == c.d.cardLine[0])
                for (int s = 0; s < 2; ++s)
                    if (copies[k].side[s] || copies[k].widen[s]) l = setField(l, static_cast<size_t>(s), std::to_string(copies[k].side[s] ? p.pid : copies[k].newSet));
            if (static_cast<int>(i) == c.d.idLine && c.d.hasId) {
                const size_t comma = l.find(',');   // 자유 형식은 첫 토막 · 고정폭은 앞 열 칸(제목은 그대로)
                if (comma != std::string::npos && comma < 10) l = std::to_string(copyCid[k]) + l.substr(comma);
                else l = padded(copyCid[k]) + (l.size() > 10 ? l.substr(10) : std::string());
            }
            b += l + "\n";
        }
        res.blocks.push_back(b);
    }

    // ── 되읽기의 기대 — 편집 글자와 따로, 원본 카드의 칸에서 짓는다 ──
    Expect& ex = res.expect;
    ex.active = true;
    auto contactCards = [&](size_t ci) {
        const ContactDef& d = contacts[ci].d;
        Cards v = cardsOf(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.endLine), d.hasId ? d.idLine : -1);
        for (int s = 0; s < 2; ++s)
            if (auto it = repoint.find({ci, s}); it != repoint.end())
                setToken(v, cardIndex(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.cardLine[0])), static_cast<size_t>(s), std::to_string(it->second));
        return v;
    };
    for (size_t ci = 0; ci < contacts.size(); ++ci)
        if (contacts[ci].main) ex.contacts.push_back(contactCards(ci));
    for (size_t k = 0; k < copies.size(); ++k) {
        const ContactDef& d = contacts[copies[k].contact].d;
        Cards v = contactCards(copies[k].contact);
        for (int s = 0; s < 2; ++s)
            if (copies[k].side[s] || copies[k].widen[s])
                setToken(v, cardIndex(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.cardLine[0])), static_cast<size_t>(s),
                         std::to_string(copies[k].side[s] ? parts[copies[k].part].pid : copies[k].newSet));
        if (d.hasId && d.idLine >= 0) setToken(v, cardIndex(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.idLine)), 0, std::to_string(copyCid[k]));
        ex.contacts.push_back(v);
    }
    auto setCards = [&](const SetDef& s, const std::set<size_t>* who, int sid) {
        Cards v = cardsOf(L, static_cast<size_t>(s.startLine), static_cast<size_t>(s.endLine));
        if (!who) return v;
        for (const auto& l : memberLines(s, *who)) v.push_back(kw_tok10(l));
        if (sid) setToken(v, cardIndex(L, static_cast<size_t>(s.startLine), static_cast<size_t>(s.headerLine)), 0, std::to_string(sid));
        return v;
    };
    auto setRead = [&](const SetDef& s, const std::set<size_t>* who, int sid) {   // 정본 해석기가 산출에서 읽을 SID · 멤버(범위 꼴이면 범위)
        Expect::SetRead r{sid ? sid : s.id, s.ranges.empty() ? s.ids : std::vector<int>(), s.ranges};
        for (size_t pi : who ? *who : std::set<size_t>()) {
            const int pid = static_cast<int>(parts[pi].pid);
            if (s.dialect == "GENERATE") r.ranges.push_back({pid, pid, 1});
            else r.ids.push_back(pid);
        }
        return r;
    };
    for (const auto& s : sets) {
        if (s.type != "PART" || !in.isMain(static_cast<size_t>(s.startLine))) continue;
        const auto it = addTo.find(s.id);
        const std::set<size_t>* who = it == addTo.end() ? nullptr : &it->second;
        ex.partSets.push_back(setCards(s, who, 0));
        ex.setReads.push_back(setRead(s, who, 0));
    }
    for (const auto& sc : setCopies) {
        ex.partSets.push_back(setCards(setDef(sc.from), &sc.who, sc.to));
        ex.setReads.push_back(setRead(setDef(sc.from), &sc.who, sc.to));
    }
    return res;
}

std::vector<std::string> verify(const std::vector<std::string>& L, const Expect& e) {
    std::vector<std::string> out;
    if (!e.active) return out;
    size_t limit = L.size();
    for (size_t i = 0; i < L.size(); ++i)
        if (cardcut::isKeywordLine(L[i]) && starts(deckscan::kwBare(deckscan::keywordToken(L[i])), "*END")) { limit = i; break; }
    auto compare = [&](const std::vector<Cards>& got, const std::vector<Cards>& want, const std::string& what) {
        if (got.size() != want.size()) {
            out.push_back("쓴 덱의 " + what + " 수 " + std::to_string(got.size()) + " 가 기대 " + std::to_string(want.size()) + " 와 다르다");
            return;
        }
        for (size_t k = 0; k < got.size(); ++k) {
            if (got[k] == want[k]) continue;
            size_t c = 0;
            while (c < got[k].size() && c < want[k].size() && got[k][c] == want[k][c]) ++c;
            out.push_back("쓴 덱의 " + std::to_string(k + 1) + "째 " + what + "(" + (got[k].empty() ? std::string() : got[k][0][0]) + ")의 " + std::to_string(c) +
                          "째 카드가 원본에서 PID · CID · SID 만 바꾼 것이 아니다");
        }
    };
    std::vector<Cards> cs, ss;
    std::vector<SetDef> read;
    for (const auto& d : ct_parseContacts(L))
        if (static_cast<size_t>(d.startLine) < limit) cs.push_back(cardsOf(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.endLine), d.hasId ? d.idLine : -1));
    for (const auto& s : ct_parseSets(L))
        if (s.type == "PART" && static_cast<size_t>(s.startLine) < limit) {
            ss.push_back(cardsOf(L, static_cast<size_t>(s.startLine), static_cast<size_t>(s.endLine)));
            read.push_back(s);
        }
    compare(cs, e.contacts, "접촉");
    compare(ss, e.partSets, "파트 세트");
    // 카드 칸이 맞아도 뜻이 맞는지는 다른 길로 본다 — 정본 해석기가 산출에서 읽은 SID · 멤버(칸 자리를 잘못 세면 쓰는 쪽과 기대가 함께 틀린다)
    for (size_t k = 0; out.empty() && k < read.size() && k < e.setReads.size(); ++k)
        if (const auto& w = e.setReads[k]; read[k].id != w.sid || read[k].ids != w.ids || read[k].ranges != w.ranges)
            out.push_back("쓴 덱의 " + std::to_string(k + 1) + "째 파트 세트를 다시 읽으니 SID " + std::to_string(read[k].id) + " · 멤버 " +
                          std::to_string(read[k].ids.size() + read[k].ranges.size()) + " 개다 — SID " + std::to_string(w.sid) + " 와 원본의 멤버(+ 새 파트)가 아니다");
    return out;
}

}  // namespace newcontacts
}  // namespace KooRemapper
