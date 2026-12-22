// 이월 적용이 넣는 새 파트가 닮은 옛 파트의 접촉을 물려받는 셈 — 규칙과 까닭은 CarryoverContacts.h 머리
#include "assembly/CarryoverContacts.h"

#include "commands/contact_helpers.h"
#include "commands/deck_recipe.h"
#include "commands/kw_util.h"
#include "core/Mesh.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/MaterialIds.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <memory>
#include <sstream>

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
    bool readable = false, single = false, tied = false, transducer = false, main = false;
    std::string why;              // readable=false 의 까닭
};

// Card 1 이 SURFA SURFB SURFATYP SURFBTYP 꼴이 아닌 접촉(Vol_I 접촉 장의 따로 선 키워드 — 이월 적용의 참조 덮음 표와 같은 목록 + FEM_PERI — 줄마다
// CID MSID SSID FT FC 라 둘째 줄이 Card 1 로 읽힌다 · 매뉴얼에 없고 말뭉치에 있다)
bool otherLayout(const std::string& type) {
    for (const char* t : {"ENTITY", "GEBOD", "1D", "2D", "RIGID_SURFACE", "AUTO_MOVE", "COUPLING", "ADD_WEAR", "EXCLUDE_INTERACTION", "INTERIOR", "SPG",
                          "GUIDED_CABLE", "FEM_PERI"})
        if (starts(type, t)) return true;
    return false;
}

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
        c.tied = has(d.type, "TIED") || has(d.type, "SPOTWELD");   // 묶는 접촉 — deck_variants 의 마찰 판정(사용자 결정 12-19 D9)과 같은 갈래
        c.single = has(d.type, "SINGLE_SURFACE") || d.type == "AUTOMATIC_GENERAL" || starts(d.type, "AUTOMATIC_GENERAL_");
        if (otherLayout(d.type)) c.why = "카드 꼴이 다른 접촉이라 파트 칸을 읽지 않는다";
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

// ── 파트 세트를 쓰는 다른 카드 — 매뉴얼 Vol_I 에서 「part set」 칸이 있는 키워드를 훑은 표(R16) ───────────────
struct SetCell { size_t card, field; bool negative; };   // negative — 음수일 때만 파트 세트 번호다
enum class SetUse { None, Cells, Any };
SetUse partSetCells(const std::string& kwIn, std::vector<SetCell>& cells) {
    const bool title = kwIn.size() > 6 && kwIn.compare(kwIn.size() - 6, 6, "_TITLE") == 0;
    const std::string kw = title ? kwIn.substr(0, kwIn.size() - 6) : kwIn;
    auto is = [&](std::initializer_list<const char*> l) { return std::any_of(l.begin(), l.end(), [&](const char* k) { return kw == k; }); };
    auto pre = [&](std::initializer_list<const char*> l) { return std::any_of(l.begin(), l.end(), [&](const char* k) { return starts(kw, k); }); };
    // 자리를 아는 카드(번호는 카드 · 칸 0-기반)
    if (kw == "*CONTROL_ACCURACY") { cells = {{0, 2, false}}; return SetUse::Cells; }                       // PIDOSU
    if (kw == "*CONTROL_SHELL") { cells = {{2, 0, false}, {2, 0, true}, {2, 1, false}, {3, 2, false}, {3, 5, false}, {4, 1, false}}; return SetUse::Cells; }   // ±PSTUPD SIDT4TU PSNFAIL DRCPSID LISPSID
    if (kw == "*CONTROL_SOLID") { cells = {{0, 4, false}}; return SetUse::Cells; }                          // PSFAIL
    if (kw == "*CONTROL_TIMESTEP") { cells = {{1, 2, true}}; return SetUse::Cells; }   // IMSCL < 0
    if (kw == "*CONTROL_IMPLICIT_GENERAL") { cells = {{0, 4, true}}; return SetUse::Cells; }                // IGS < 0
    if (starts(kw, "*DATABASE_BINARY_")) { cells = {{0, 4, false}, {1, 5, false}}; return SetUse::Cells; }  // PSETID · PSET
    if (kw == "*INITIAL_VELOCITY") { cells = {{0, 3, false}}; return SetUse::Cells; }                       // IRIGID
    // 파트 세트 칸이 없는 카드
    if (is({"*KEYWORD", "*TITLE", "*COMMENT", "*PART", "*DAMPING_GLOBAL", "*DEFINE_CURVE", "*DEFINE_CURVE_SMOOTH", "*DEFINE_CURVE_FUNCTION", "*DEFINE_BOX",
            "*DEFINE_VECTOR", "*DEFINE_TRANSFORMATION", "*DEFINE_FUNCTION", "*CONSTRAINED_RIGID_BODIES", "*LOAD_BODY_X", "*LOAD_BODY_Y", "*LOAD_BODY_Z",
            "*LOAD_BODY_RX", "*LOAD_BODY_RY", "*LOAD_BODY_RZ", "*LOAD_BODY_VECTOR"}))
        return SetUse::None;
    if (pre({"*NODE", "*PARAMETER", "*SECTION_", "*EOS_", "*HOURGLASS", "*DEFINE_TABLE", "*DEFINE_COORDINATE_", "*BOUNDARY_SPC_", "*RIGIDWALL_",
             "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*BOUNDARY_PRESCRIBED_MOTION_SET", "*BOUNDARY_PRESCRIBED_MOTION_RIGID", "*CONSTRAINED_NODAL_RIGID_BODY",
             "*CONSTRAINED_JOINT_", "*CONSTRAINED_SPOTWELD", "*CONSTRAINED_GENERALIZED_WELD", "*CONSTRAINED_EXTRA_NODES_", "*CONSTRAINED_TIED_NODES_FAILURE",
             "*LOAD_NODE_", "*LOAD_SEGMENT", "*LOAD_SHELL_", "*INITIAL_VELOCITY_NODE", "*INITIAL_STRESS_SOLID", "*INITIAL_STRESS_SHELL",
             "*INITIAL_STRESS_BEAM", "*INITIAL_STRESS_TSHELL", "*INITIAL_STRAIN_", "*PART_INERTIA", "*PART_CONTACT", "*PART_COMPOSITE"}))
        return SetUse::None;
    if (starts(kw, "*MAT_")) return starts(kw, "*MAT_ADD_") ? SetUse::Any : SetUse::None;
    if (starts(kw, "*INCLUDE")) return starts(kw, "*INCLUDE_STAMPED") || starts(kw, "*INCLUDE_COMPENSATION") ? SetUse::Any : SetUse::None;
    if (starts(kw, "*ELEMENT_")) return has(kw, "MASS_PART_SET") || has(kw, "BLANKING") || has(kw, "LANCING") ? SetUse::Any : SetUse::None;
    if (starts(kw, "*SET_")) {   // 멤버가 파트 세트인 것(_ADD · _INTERSECT · 가지)과 옵션 줄(_GENERAL) — 목록 · 범위의 멤버는 파트 번호다
        if (starts(kw, "*SET_PART")) return has(kw, "_ADD") || has(kw, "_INTERSECT") || has(kw, "_TREE") || has(kw, "_GENERAL") ? SetUse::Any : SetUse::None;
        return has(kw, "_GENERAL") || starts(kw, "*SET_2D") ? SetUse::Any : SetUse::None;
    }
    if (starts(kw, "*DATABASE_"))
        return pre({"*DATABASE_CROSS_SECTION", "*DATABASE_EXTENT_SSSTAT", "*DATABASE_FREQUENCY", "*DATABASE_FSI", "*DATABASE_ISPHHTC", "*DATABASE_RECOVER_NODE",
                    "*DATABASE_PROFILE"}) ? SetUse::Any : SetUse::None;
    if (starts(kw, "*CONTROL_"))
        return pre({"*CONTROL_ADAPTIVE", "*CONTROL_AIRBAG", "*CONTROL_CHECK_SHELL", "*CONTROL_COARSEN", "*CONTROL_DYNAMIC_RELAXATION",
                    "*CONTROL_EXPLICIT_THERMAL", "*CONTROL_FORMING", "*CONTROL_IMPLICIT_DYNAMICS", "*CONTROL_IMPLICIT_ROTATIONAL", "*CONTROL_IMPLICIT_STATIC",
                    "*CONTROL_MPP_DECOMPOSITION", "*CONTROL_REFINE", "*CONTROL_SEGMENTS", "*CONTROL_STAGED", "*CONTROL_SUBCYCLE", "*CONTROL_2D"})
                   ? SetUse::Any : SetUse::None;
    return SetUse::Any;
}

bool parseInt(const std::string& s, long long& v) {
    long long x = 0;
    if (!carryover::integralField(s, x)) return false;
    v = x;
    return x != 0;
}

}  // namespace

std::map<int, std::string> otherSetUsers(const std::vector<std::string>& L, int deckFw, const std::set<int>& sids) {
    std::map<int, std::string> out;
    auto note = [&](long long v, const std::string& kw) {
        if (v < 0) v = -v;
        if (v <= std::numeric_limits<int>::max() && sids.count(static_cast<int>(v))) out.emplace(static_cast<int>(v), kw);
    };
    for (size_t i = 0; i < L.size() && out.size() < sids.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (starts(kw, "*CONTACT_") && !otherLayout(kw.substr(9))) continue;   // 접촉은 부르는 쪽이 Card 1 로 본다
        std::vector<SetCell> cells;
        const SetUse use = partSetCells(kw, cells);
        if (use == SetUse::None) continue;
        const int w = keywordFieldWidth(L[i], deckFw);
        size_t card = 0;
        for (size_t j = i + 1; j < L.size() && !cardcut::isKeywordLine(L[j]); ++j) {
            if (cardcut::isCommentLine(L[j])) continue;
            long long v = 0;
            const auto f10 = kw_tok10(L[j], w == 20 ? 20 : 10);
            if (use == SetUse::Cells) {
                for (const auto& c : cells)
                    if (c.card == card && c.field < f10.size() && parseInt(f10[c.field], v) && (v < 0) == c.negative) note(v, kw);
            } else {   // 칸 폭을 모른다 — 10 칸 · 8 칸 · 빈칸으로 가른 토막을 다 본다
                for (const auto& t : f10) if (parseInt(t, v)) note(v, kw);
                for (const auto& t : kw_tok10(L[j], 8)) if (parseInt(t, v)) note(v, kw);
                std::istringstream is(L[j]);
                for (std::string t; is >> t;) if (parseInt(t, v)) note(v, kw);
            }
            ++card;
        }
    }
    return out;
}

void fragmentSurface(const carryover::FragmentScan& scan, std::vector<Face>& faces, double& meanEdge) {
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
            for (size_t k = 0; k < u.size(); ++k) {
                f.p[k] = at(u[k]);
                edge(u[k], u[(k + 1) % u.size()]);
            }
            faces.push_back(f);
            continue;
        }
        std::array<long long, 8> n8 = e.n;
        const rebind::Form fm = rebind::formOf(n8);
        if (fm == rebind::Form::Unknown) { ok = false; break; }
        const auto& cs = rebind::cornerSlots(fm);
        auto idAt = [&](int slot) { return n8[static_cast<size_t>(cs[static_cast<size_t>(slot)])]; };
        for (const auto& [a, b] : rebind::edgeSlots(fm)) edge(idAt(a), idAt(b));
        for (const auto& fs : rebind::faceSlots(fm)) {
            Face f;
            f.n = static_cast<int>(fs.size());
            std::array<long long, 4> key{};
            for (size_t k = 0; k < fs.size(); ++k) {
                key[k] = idAt(fs[k]);
                f.p[k] = at(key[k]);
            }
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
    explicit Surfaces(const Input& in) : in_(in) {}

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
    bool position(int n, bool after, Vector3D& p) const {
        if (after)
            if (auto it = in_.moved.find(n); it != in_.moved.end()) { p = it->second; return true; }
        const Node* nd = in_.mesh->getNode(n);
        if (nd) p = nd->position;
        return nd != nullptr;
    }

private:
    const Input& in_;
    std::map<int, std::unique_ptr<FaceTree>> cache_[2];

    void build(const std::set<int>& need, bool after) {
        std::map<int, std::map<std::array<int, 4>, std::pair<int, std::array<int, 4>>>> count;
        for (const auto& [eid, e] : in_.mesh->elements) {
            (void)eid;
            if (!need.count(e.partId) || (after && in_.replaced.count(e.partId))) continue;
            auto& m = count[e.partId];
            for (int fi : e.getValidFaceIndices()) {
                const auto fn = e.getFaceNodeIds(fi);
                const std::array<int, 4> w = {fn[0], fn[1], fn[2], fn[3]};
                auto& slot = m[topo::faceKey(w)];
                if (slot.first++ == 0) slot.second = w;
            }
        }
        for (int p : need) {
            std::vector<Face> fs;
            if (auto r = in_.replaced.find(p); after && r != in_.replaced.end()) fs = r->second;
            for (const auto& kv : count[p])
                if (kv.second.first == 1) {
                    Face f;
                    if (faceOf(kv.second.second, after, f)) fs.push_back(f);
                }
            cache_[after ? 1 : 0][p] = std::make_unique<FaceTree>(std::move(fs));
        }
    }

public:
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
};

double reach(const std::vector<Face>& a, const std::vector<const FaceTree*>& trees) {
    double d = kInf;
    for (const FaceTree* t : trees) d = t->distance(a, d);
    return d;
}

}  // namespace

Result plan(const Input& in, const std::vector<NewPart>& parts) {
    const std::vector<std::string>& L = *in.lines;
    Result res;
    res.rows.resize(parts.size());
    res.noContact.assign(parts.size(), false);

    // 주 덱의 첫 *END 앞만 덱이다(넣는 블록도 그 앞에 나간다)
    size_t limit = L.size();
    for (size_t i = 0; i < L.size(); ++i)
        if (cardcut::isKeywordLine(L[i]) && in.isMain(i) && starts(deckscan::kwBare(deckscan::keywordToken(L[i])), "*END")) { limit = i; break; }
    std::vector<Contact> contacts = readContacts(L, in.deckFw, limit, in.isMain);
    std::vector<SetDef> sets;
    for (auto& s : ct_parseSets(L))
        if (static_cast<size_t>(s.startLine) < limit) sets.push_back(std::move(s));
    ct_resolveSetRanges(sets, *in.mesh);
    Surfaces surfaces(in);
    std::set<int> allPids;
    for (const auto& kv : in.mesh->parts) allPids.insert(kv.first);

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

    std::set<int> likeNodes, likeElems;   // 지금 보는 B 의 절점 · 요소(세그먼트 · 절점 · 셸 세트가 B 를 가리키나)
    auto segmentHits = [&](const SetMembers& m) {
        return std::any_of(m.segments.begin(), m.segments.end(), [&](const std::array<int, 4>& g) {
            return std::all_of(g.begin(), g.end(), [&](int n) { return n <= 0 || likeNodes.count(n); });
        });
    };
    auto memberHits = [](const SetMembers& m, const std::set<int>& of) { return std::any_of(m.ids.begin(), m.ids.end(), [&](int v) { return of.count(v) != 0; }); };

    // 새 파트 N 이 그 쪽에 (덱을 고치지 않아도) 드나 — 상자가 붙은 「모든 파트」 는 단정하지 않는다
    auto holdsNew = [&](const Side& s, const NewPart& p) {
        const int n = static_cast<int>(p.pid);
        switch (s.kind) {
            case Kind::All: return s.box == 0 && !weldMids.count(p.mid);
            case Kind::Exempt: return s.box == 0 && !weldMids.count(p.mid) && ct_setHas(sets, s.id, "PART", n) == 0;
            case Kind::PartSet: return ct_setHas(sets, s.id, "PART", n) == 1;
            case Kind::Part: return s.id == n;
            default: return false;
        }
    };
    auto wholeModel = [&](const Side& s, const NewPart& p) { return (s.kind == Kind::All || s.kind == Kind::Exempt) && holdsNew(s, p); };

    struct Copy { size_t contact = 0, part = 0; bool side[2] = {false, false}; };
    std::vector<Copy> copies;
    std::map<std::pair<size_t, int>, std::set<size_t>> joins;      // (접촉, 쪽) → 그 파트 세트에 들 새 파트들
    auto reviewOf = [&](const Contact& c, const std::string& what, const std::string& why) {
        carryover::ContactReview r;
        r.what = what;
        r.why = why;
        r.hasId = c.d.hasId && c.d.idCid > 0;
        r.id = c.d.idCid;
        r.line = in.place(static_cast<size_t>(c.d.startLine), r.file);
        return r;
    };
    auto carryOf = [&](size_t ci, const char* how, int otherSide) {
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
        return e;
    };

    // 상대 쪽의 겉면 — 재는 파트 자신(self)은 뺀다. 못 풀거나 남는 겉면이 없으면 false
    auto sideTrees = [&](const Side& s, long long self, bool after, std::vector<const FaceTree*>& trees, std::vector<std::unique_ptr<FaceTree>>& own) {
        std::set<int> pids;
        if (s.kind == Kind::Part) pids.insert(s.id);
        else if (s.kind == Kind::All) pids = allPids;
        else if (s.kind == Kind::PartSet || s.kind == Kind::Exempt) {
            const SetMembers m = ct_setMembers(sets, s.id, "PART");
            if (!m.found || !m.resolved) return false;
            if (s.kind == Kind::PartSet) pids.insert(m.ids.begin(), m.ids.end());
            else {
                pids = allPids;
                for (int v : m.ids) pids.erase(v);
            }
        } else {
            const char* type = s.kind == Kind::Segment ? "SEGMENT" : s.kind == Kind::Node ? "NODE" : s.kind == Kind::Shell ? "SHELL" : nullptr;
            if (!type) return false;
            const SetMembers m = ct_setMembers(sets, s.id, type);
            if (!m.found || !m.resolved) return false;
            std::vector<Face> fs;
            auto put = [&](const std::array<int, 4>& n) {
                Face f;
                if (!surfaces.faceOf(n, after, f)) return false;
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
        }
        pids.erase(static_cast<int>(self));
        trees = surfaces.of(pids, after);
        return std::any_of(trees.begin(), trees.end(), [](const FaceTree* t) { return !t->empty(); });
    };

    for (size_t pi = 0; pi < parts.size(); ++pi) {
        const NewPart& p = parts[pi];
        carryover::AddedContacts& row = res.rows[pi];
        row.present = true;
        row.hasLike = p.hasLike;
        row.likePid = p.like;
        row.hasDistance = p.hasDistance;
        row.distance = p.distance;
        for (const auto& c : contacts)
            if (c.readable && !c.transducer && !c.tied && wholeModel(c.side[0], p) && (c.single || wholeModel(c.side[1], p))) row.coveredByAll = true;

        if (!p.hasLike || p.likeGone) {
            row.review.push_back({"no_basis", "", !p.hasLike ? "계획에 닮은 옛 파트의 덱 PID 가 없다 — 물려받을 근거가 없다"
                                                             : "닮은 옛 파트 PID " + std::to_string(p.like) + " 가 덱에 없거나 이 계획이 지운다 — 물려받을 근거가 없다",
                                  false, 0, 0});
            continue;
        }
        const int B = static_cast<int>(p.like), N = static_cast<int>(p.pid);
        likeNodes.clear();
        likeElems.clear();
        std::vector<Face> likeFaces;   // B 의 겉면(고치기 전 자리) — 묶음 접촉의 거리 잣대
        for (const auto& [eid, e] : in.mesh->elements)
            if (e.partId == B) {
                likeElems.insert(eid);
                in.mesh->forEachElementNode(e, [&](int n) { likeNodes.insert(n); });
            }
        for (const auto& f : ct_extractSurface(*in.mesh, B)) {
            Face g;
            if (surfaces.faceOf(f, false, g)) likeFaces.push_back(g);
        }
        // 닿음의 여유 — 조각 좌표를 덱 글자로 되읽은 반올림(rebind 의 덱 잣대)
        double absMax = 0;
        for (const auto& f : p.faces)
            for (int k = 0; k < f.n; ++k)
                absMax = std::max({absMax, std::fabs(f.p[static_cast<size_t>(k)].x), std::fabs(f.p[static_cast<size_t>(k)].y), std::fabs(f.p[static_cast<size_t>(k)].z)});
        const double eps = rebind::deckTolerance(p.meanEdge, absMax);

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
                    const char* type = sd.kind == Kind::Segment ? "SEGMENT" : sd.kind == Kind::Node ? "NODE" : "SHELL";
                    const SetMembers m = ct_setMembers(sets, sd.id, type);
                    const bool open = !m.found || !m.resolved;
                    if (!open && !(sd.kind == Kind::Segment ? segmentHits(m) : memberHits(m, sd.kind == Kind::Node ? likeNodes : likeElems))) continue;
                    const std::string what = pre + (sd.kind == Kind::Segment ? "segment" : sd.kind == Kind::Node ? "node_set" : "shell_set");
                    row.review.push_back(reviewOf(c, what, open ? std::string("세트 ") + std::to_string(sd.id) + " 를 풀지 못해 옛 파트가 드는지 모른다"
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
            if (row.coveredByAll) {   // 규칙 1 — 아무것도 하지 않고 그렇다고 적는다
                row.review.push_back(reviewOf(c, "covered_by_all", std::string("전체 단일면 접촉이 이미 새 파트를 품어 물려주지 않았다") +
                                                                       (c.tied ? " — 묶음은 전체 접촉이 대신하지 않는다" : "")));
                continue;
            }
            if (c.tied) {   // 규칙 4 — 새 파트가 상대에 닿을 때만
                for (int s = 0; s < 2; ++s) {
                    if (!asPart[s] && !asSet[s]) continue;
                    const Side& opp = c.single ? c.side[s] : c.side[1 - s];
                    if (asPart[s] && opp.kind == Kind::Part && opp.id == B) continue;   // 옛 파트가 자신과 묶인다 — 베끼면 새 파트가 자신과 묶인다
                    std::vector<std::unique_ptr<FaceTree>> own;
                    std::vector<const FaceTree*> before, after;
                    std::string why;
                    double dn = kInf;
                    if (p.faces.empty() || !sideTrees(opp, p.pid, true, after, own)) {
                        why = "겉면을 재지 못해 새 파트가 상대에 닿는지 모른다";
                    } else {
                        const double db = sideTrees(opp, p.like, false, before, own) ? reach(likeFaces, before) : kInf;
                        dn = reach(p.faces, after);
                        const double limitD = std::max(std::isfinite(db) ? db : 0.0, 0.05 * p.meanEdge) + eps;
                        if (dn > limitD)
                            why = "새 파트의 겉면이 상대에서 " + num(dn) + " 떨어져 묶지 않았다(허용 " + num(limitD) + " — 옛 파트의 거리와 새 파트 평균 모서리의 5 % 가운데 큰 값)";
                    }
                    if (why.empty()) continue;
                    row.review.push_back(reviewOf(c, std::isfinite(dn) ? "tied_apart" : "tied_unmeasured", why));
                    asPart[s] = asSet[s] = false;
                }
            }
            for (int s = 0; s < 2; ++s) {   // 규칙 7 — 상대가 이 계획에서 지워진다
                const Side& opp = c.side[1 - s];
                if (asPart[s] && !c.single && opp.kind == Kind::Part && opp.id != B && in.deleted.count(opp.id)) {
                    row.review.push_back(reviewOf(c, "other_deleted", "상대 PID " + std::to_string(opp.id) + " 를 이 계획이 지운다"));
                    asPart[s] = false;
                }
            }
            if (asPart[0] || asPart[1]) {
                Copy k;
                k.contact = ci;
                k.part = pi;
                k.side[0] = asPart[0];
                k.side[1] = asPart[1];
                copies.push_back(k);
            }
            for (int s = 0; s < 2; ++s)
                if (asSet[s]) joins[{ci, s}].insert(pi);
        }
        for (const auto& [kw, u] : unread)
            row.review.push_back({"contact_unread", "", kw + " " + std::to_string(u.first) + " 개 — " + u.second + " · 옛 파트가 걸렸는지 모른다", false, 0, 0});
        // 규칙 5 — 연결은 짓지 않는다. 묶는 접촉(tie)은 위에서 보았고 질량(mass)은 잇는 것이 아니다
        for (const auto& r : half.parts) {
            if (r.pid != p.like) continue;
            for (const auto& cn : r.connections) {
                if (cn.type == "mass" || (cn.type == "tie" && !has(cn.rule, "*CONSTRAINED_"))) continue;
                row.review.push_back({cn.type, "", "옛 파트에 닿은 연결 " + std::to_string(cn.count) + " 개 — 새 파트에는 짓지 않았다(" + cn.rule + ")", false, 0, 0});
            }
        }
        std::map<std::string, std::string> open;
        for (const auto& u : half.unresolved)
            if (u.what == "connection") open.emplace(u.keyword, u.why);
        for (const auto& [kw, why] : open)
            row.review.push_back({"connection_unread", "", kw + " — " + why + " · 옛 파트가 이어졌는지 모른다", false, 0, 0});
    }

    // ── 파트 세트(규칙 3) — 그 세트를 쓰는 것이 모두 같은 새 파트를 받는 접촉이면 더하고, 아니면 세트를 베껴 접촉이 가리키게 한다 ──
    std::map<std::pair<size_t, int>, int> repoint;    // (접촉, 쪽) → 새 SID(report 면 0)
    std::map<std::pair<size_t, int>, std::string> joinHow;
    std::map<int, std::set<size_t>> addTo;            // 제자리에 더할 세트 → 새 파트들
    struct SetCopy { int from = 0, to = 0; std::set<size_t> who; };
    std::vector<SetCopy> setCopies;
    {
        std::set<int> sids;
        for (const auto& kv : joins) sids.insert(contacts[kv.first.first].side[kv.first.second].id);
        const std::vector<std::string> body(L.begin(), sids.empty() ? L.begin() : L.begin() + static_cast<long>(limit));
        const auto others = otherSetUsers(body, in.deckFw, sids);
        for (int sid : sids) {
            std::vector<const SetDef*> defs;
            for (const auto& s : sets)
                if (s.type == "PART" && s.id == sid) defs.push_back(&s);
            auto drop = [&](const std::pair<size_t, int>& key, const std::string& what, const std::string& why) {
                for (size_t pi : joins[key]) res.rows[pi].review.push_back(reviewOf(contacts[key.first], what, why));
                joins.erase(key);
            };
            std::vector<std::pair<size_t, int>> keys;
            std::set<std::set<size_t>> groups;
            bool onlyContacts = !others.count(sid);
            for (size_t ci = 0; ci < contacts.size(); ++ci)
                for (int s = 0; s < 2; ++s) {
                    const Side& sd = contacts[ci].side[s];
                    if (!contacts[ci].readable || sd.id != sid || (sd.kind != Kind::PartSet && sd.kind != Kind::Exempt)) continue;
                    const auto it = joins.find({ci, s});
                    if (it == joins.end()) { onlyContacts = false; continue; }   // 새 파트를 받지 않는 접촉도 그 세트를 쓴다
                    keys.push_back({ci, s});
                    groups.insert(it->second);
                }
            const std::string name = "파트 세트 " + std::to_string(sid);
            std::string bad;
            if (defs.size() != 1) bad = name + " 의 정의가 " + std::to_string(defs.size()) + " 개다";
            else if (!defs[0]->dialect.empty() && defs[0]->dialect != "GENERATE") bad = name + " 는 _" + defs[0]->dialect + " 꼴이라 파트를 더하지 않는다";
            else if (keywordFieldWidth(L[static_cast<size_t>(defs[0]->startLine)], in.deckFw) == 20) bad = name + " 는 20 칸 꼴(키워드 `+`)이라 고쳐 쓰지 않는다";
            if (!bad.empty()) {
                for (const auto& k : keys) drop(k, "part_set", bad);
                continue;
            }
            if (onlyContacts && groups.size() == 1) {
                if (!in.isMain(static_cast<size_t>(defs[0]->startLine))) {
                    for (const auto& k : keys) drop(k, "include_set", name + " 가 인클루드 파일에 있다 — 주 덱만 고친다");
                    continue;
                }
                addTo[sid] = *groups.begin();
                for (const auto& k : keys) joinHow[k] = "set_add";
                continue;
            }
            for (const auto& k : keys)
                if (!contacts[k.first].main) drop(k, "include_contact", name + " 를 다른 카드도 써서 접촉이 새 세트를 가리켜야 하는데 그 접촉이 인클루드 파일에 있다 — 주 덱만 고친다");
            for (const auto& g : groups) {
                std::vector<std::pair<size_t, int>> mine;
                for (const auto& k : keys)
                    if (auto it = joins.find(k); it != joins.end() && it->second == g) mine.push_back(k);
                if (mine.empty()) continue;
                const int to = in.inherit ? in.newSid() : 0;
                setCopies.push_back({sid, to, g});
                for (const auto& k : mine) { repoint[k] = to; joinHow[k] = "set_copy"; }
            }
        }
    }

    // ── 보고 줄 · 새 CID ──
    std::vector<int> copyCid(copies.size(), 0);
    for (size_t k = 0; k < copies.size(); ++k) {
        const Contact& c = contacts[copies[k].contact];
        const bool both = copies[k].side[0] && copies[k].side[1];
        carryover::ContactCarry e = carryOf(copies[k].contact, "copy", c.single ? -1 : both ? 1 : copies[k].side[0] ? 1 : 0);
        if (both) e.other = parts[copies[k].part].pid;   // 옛 파트가 자신과 닿던 접촉 — 상대도 새 파트가 된다
        if (in.inherit && c.d.hasId) {
            copyCid[k] = in.newCid();
            e.hasTo = true;
            e.to = copyCid[k];
        }
        (in.inherit ? res.rows[copies[k].part].inherited : res.rows[copies[k].part].inheritable).push_back(e);
    }
    for (const auto& [key, who] : joins) {
        const Contact& c = contacts[key.first];
        carryover::ContactCarry e = carryOf(key.first, joinHow[key].c_str(), c.single ? -1 : 1 - key.second);
        e.set = c.side[key.second].id;
        if (auto it = repoint.find(key); it != repoint.end()) e.newSet = it->second;
        if (in.inherit) { e.hasTo = e.hasFrom; e.to = e.from; }
        for (size_t pi : who) (in.inherit ? res.rows[pi].inherited : res.rows[pi].inheritable).push_back(e);
    }

    // ── 규칙 7 — 새 파트 둘이 서로 닿는데 둘을 함께 받는 접촉이 (물려받은 뒤에도) 없다 ──
    auto holds = [&](size_t ci, int s, size_t pi) {
        if (contacts[ci].side[s].kind != Kind::None && holdsNew(contacts[ci].side[s], parts[pi])) return true;
        const auto it = joins.find({ci, s});
        return it != joins.end() && it->second.count(pi) != 0;
    };
    auto shared = [&](size_t a, size_t b) {
        for (size_t ci = 0; ci < contacts.size(); ++ci) {
            const Contact& c = contacts[ci];
            if (!c.readable || c.transducer) continue;
            if (c.single ? holds(ci, 0, a) && holds(ci, 0, b) : (holds(ci, 0, a) && holds(ci, 1, b)) || (holds(ci, 0, b) && holds(ci, 1, a))) return true;
        }
        for (const auto& k : copies)
            for (int s = 0; s < 2; ++s) {
                if (!k.side[s] || contacts[k.contact].single) continue;
                if ((k.part == a && holds(k.contact, 1 - s, b)) || (k.part == b && holds(k.contact, 1 - s, a))) return true;
            }
        return false;
    };
    for (size_t a = 0; a < parts.size(); ++a)
        for (size_t b = a + 1; b < parts.size(); ++b) {
            if (parts[a].faces.empty() || parts[b].faces.empty() || shared(a, b)) continue;
            const double limitD = 0.05 * std::max(parts[a].meanEdge, parts[b].meanEdge);
            if (FaceTree(parts[b].faces).distance(parts[a].faces, kInf) > limitD) continue;
            for (const auto& [me, other] : {std::make_pair(a, b), std::make_pair(b, a)})
                res.rows[me].review.push_back({"new_parts_touch", "", "새 파트 PID " + std::to_string(parts[other].pid) + " 과 닿는데 둘을 함께 받는 접촉이 없다 — "
                                                                          "새 파트끼리의 접촉은 짓지 않는다", false, 0, 0});
        }
    for (size_t pi = 0; pi < parts.size(); ++pi) {
        bool any = in.inherit && !res.rows[pi].inherited.empty();
        for (const auto& c : contacts)
            any = any || (c.readable && !c.transducer && (holdsNew(c.side[0], parts[pi]) || holdsNew(c.side[1], parts[pi])));
        res.noContact[pi] = !any;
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
    auto setDef = [&](int sid) -> const SetDef& {
        return *std::find_if(sets.begin(), sets.end(), [&](const SetDef& s) { return s.type == "PART" && s.id == sid; });
    };
    auto dataLines = [&](const SetDef& s) {   // 카드 줄(주석 · 빈 줄 뺌) — 정본 해석기와 같은 셈
        std::vector<size_t> d;
        for (size_t k = static_cast<size_t>(s.startLine) + 1; k < static_cast<size_t>(s.endLine); ++k)
            if (!cardcut::isCommentLine(L[k]) && !cardcut::isBlank(L[k])) d.push_back(k);
        return d;
    };
    for (const auto& [sid, who] : addTo) res.append[dataLines(setDef(sid)).back()] = memberLines(setDef(sid), who);
    auto namesOf = [&](const std::set<size_t>& who) {
        std::string s;
        for (size_t pi : who) s += (s.empty() ? "" : ", ") + std::to_string(parts[pi].pid);
        return s;
    };
    for (const auto& sc : setCopies) {
        const SetDef& s = setDef(sc.from);
        const auto d = dataLines(s);
        const size_t head = d[s.hasTitle ? 1 : 0];
        std::string b = "$\n$ === apply_carryover_plan — 파트 세트 " + std::to_string(sc.from) + " 을 베껴 새 파트 " + namesOf(sc.who) + " 를 더했다 ===\n";
        for (size_t k = static_cast<size_t>(s.startLine); k <= d.back(); ++k) b += (k == head ? setField(L[k], 0, std::to_string(sc.to)) : L[k]) + "\n";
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
                    if (copies[k].side[s]) l = setField(l, static_cast<size_t>(s), std::to_string(p.pid));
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
            if (copies[k].side[s])
                setToken(v, cardIndex(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.cardLine[0])), static_cast<size_t>(s), std::to_string(parts[copies[k].part].pid));
        if (d.hasId && d.idLine >= 0) setToken(v, cardIndex(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.idLine)), 0, std::to_string(copyCid[k]));
        ex.contacts.push_back(v);
    }
    auto setCards = [&](const SetDef& s, const std::set<size_t>* who, int sid) {
        Cards v = cardsOf(L, static_cast<size_t>(s.startLine), static_cast<size_t>(s.endLine));
        if (!who) return v;
        for (const auto& l : memberLines(s, *who)) v.push_back(kw_tok10(l));
        if (sid) setToken(v, cardIndex(L, static_cast<size_t>(s.startLine), dataLines(s)[s.hasTitle ? 1 : 0]), 0, std::to_string(sid));
        return v;
    };
    for (const auto& s : sets) {
        if (s.type != "PART" || !in.isMain(static_cast<size_t>(s.startLine))) continue;
        const auto it = addTo.find(s.id);
        ex.partSets.push_back(setCards(s, it == addTo.end() ? nullptr : &it->second, 0));
    }
    for (const auto& sc : setCopies) ex.partSets.push_back(setCards(setDef(sc.from), &sc.who, sc.to));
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
    for (const auto& d : ct_parseContacts(L))
        if (static_cast<size_t>(d.startLine) < limit) cs.push_back(cardsOf(L, static_cast<size_t>(d.startLine), static_cast<size_t>(d.endLine), d.hasId ? d.idLine : -1));
    for (const auto& s : ct_parseSets(L))
        if (s.type == "PART" && static_cast<size_t>(s.startLine) < limit) ss.push_back(cardsOf(L, static_cast<size_t>(s.startLine), static_cast<size_t>(s.endLine)));
    compare(cs, e.contacts, "접촉");
    compare(ss, e.partSets, "파트 세트");
    return out;
}

}  // namespace newcontacts
}  // namespace KooRemapper
