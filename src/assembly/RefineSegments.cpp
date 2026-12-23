// refine 이 쪼갠 요소의 면(세그먼트)을 자식 면으로 바꾸기(RefineSegments.h)의 구현 — 면 하나를 격자로 나눠 카드 줄을 늘린다
#include "assembly/RefineSegments.h"

#include "assembly/RefineForms.h"
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"   // realField — 실수 칸 읽기
#include "parser/ElementCardLayout.h"
#include "parser/NodeRefs.h"

#include <algorithm>
#include <cmath>
#include <unordered_map>

namespace KooRemapper {
namespace refinesegs {

namespace {

// 자식 면 하나 — 부모 줄의 절점 칸마다 새 절점과 그 자리의 가중(부모 고리의 꼭짓점마다 — 딸린 값 보간)
struct Kid {
    std::vector<int> node;
    std::vector<std::array<double, 4>> weight;
};
struct Grid { int node = 0; std::array<double, 4> weight{}; };

// 적힌 절점 → 고리(이어진 같은 절점은 하나) · 칸마다 고리의 몇째인가. 고리에 같은 절점이 떨어져 있으면(꼬인 면) 빈 고리
struct Ring { std::vector<int> node, at; };
Ring ringOf(const std::vector<int>& v) {
    Ring r;
    for (size_t k = 0; k < v.size(); ++k) {
        if (!r.node.empty() && v[k] == r.node.back()) { r.at.push_back(static_cast<int>(r.node.size()) - 1); continue; }
        if (k + 1 == v.size() && r.node.size() > 1 && v[k] == r.node.front()) { r.at.push_back(0); continue; }
        if (std::find(r.node.begin(), r.node.end(), v[k]) != r.node.end()) return Ring();
        r.at.push_back(static_cast<int>(r.node.size()));
        r.node.push_back(v[k]);
    }
    return r;
}

// 두 고리가 같은 면인가 — 같은 절점이고 마주 보는 짝도 같다(감김은 어느 쪽이든)
bool sameFace(const std::vector<int>& a, const std::vector<int>& b) {
    if (a.size() != b.size()) return false;
    for (int v : a) if (std::find(b.begin(), b.end(), v) == b.end()) return false;
    if (a.size() < 4) return true;
    const auto k = std::find(b.begin(), b.end(), a[0]) - b.begin();
    return b[static_cast<size_t>((k + 2) % 4)] == a[2];
}

// 면의 칸들을 부모 c 의 자식 면으로 — 그 부모의 면이 아니거나 새 절점을 못 찾으면 빈 것
std::vector<Kid> kidsOf(const Ring& r, const Cut& c, const Mesh& mesh, const NewNodes& nn) {
    const Element& e = mesh.elements.at(c.eid);
    const int n = c.ratio;
    const std::vector<int>& q = r.node;
    std::vector<std::pair<int, int>> whole;   // 나뉘지 않은 모서리 — 응집 요소의 두께 방향
    if (e.type == ElementType::QUAD4) {
        const std::vector<int> own = ringOf(e.nodeIds[3] == 0 ? std::vector<int>(e.nodeIds.begin(), e.nodeIds.begin() + 3)
                                                              : std::vector<int>(e.nodeIds.begin(), e.nodeIds.begin() + 4)).node;
        bool edge = false;   // 2 차원 덱의 선분 — 셸의 변
        for (size_t k = 0; q.size() == 2 && k < own.size(); ++k) {
            const int a = own[k], b = own[(k + 1) % own.size()];
            edge = edge || (a == q[0] && b == q[1]) || (a == q[1] && b == q[0]);
        }
        if (!edge && !sameFace(q, own)) return {};
    } else {
        const auto card = mesh.cardNodes(e);
        const refineforms::Shape s = c.layer ? refineforms::layerShape(card) : refineforms::classify(card);
        bool found = false;
        for (const auto& f : refineforms::faces(s.form)) {
            std::vector<int> ids;
            for (int k : f) ids.push_back(s.corner[static_cast<size_t>(k)]);
            found = found || sameFace(q, ringOf(ids).node);
        }
        if (!found || q.size() < 3) return {};
        for (size_t k = 0, half = s.corner.size() / 2; c.layer && k < half; ++k) whole.push_back({s.corner[k], s.corner[k + half]});
    }
    auto isWhole = [&](int a, int b) {
        return std::any_of(whole.begin(), whole.end(), [&](const auto& w) { return (w.first == a && w.second == b) || (w.first == b && w.second == a); });
    };

    std::vector<Kid> out;
    bool lost = false;
    auto add = [&](const std::vector<Grid>& corner) {
        Kid kid;
        for (int k : r.at) {
            const Grid& g = corner[static_cast<size_t>(k)];
            lost = lost || g.node <= 0;
            kid.node.push_back(g.node);
            kid.weight.push_back(g.weight);
        }
        out.push_back(std::move(kid));
    };
    if (q.size() == 2) {
        auto at = [&](int i) {
            const double t = static_cast<double>(i) / n;
            return Grid{i == 0 ? q[0] : i == n ? q[1] : nn.edge(q[0], q[1], i, n), {1.0 - t, t, 0.0, 0.0}};
        };
        for (int i = 0; i < n; ++i) add({at(i), at(i + 1)});
    } else if (q.size() == 3) {
        if (isWhole(q[0], q[1]) || isWhole(q[1], q[2]) || isWhole(q[2], q[0])) return {};   // 균열 끝에서 접힌 응집 요소의 옆면
        for (const auto& cell : refineforms::triangleCells(n)) {
            std::vector<Grid> g;
            for (const auto& t : cell) {
                std::vector<size_t> on;
                for (size_t k = 0; k < 3; ++k) if (t[k] > 0) on.push_back(k);
                const int id = on.size() == 1 ? q[on[0]] : on.size() == 2 ? nn.edge(q[on[0]], q[on[1]], t[on[1]], n) : nn.tri(q[0], q[1], q[2]);
                g.push_back({id, {static_cast<double>(t[0]) / n, static_cast<double>(t[1]) / n, static_cast<double>(t[2]) / n, 0.0}});
            }
            add(g);
        }
    } else {
        const std::array<int, 4> ring = {q[0], q[1], q[2], q[3]};
        const int nx = isWhole(q[0], q[1]) ? 1 : n, ny = isWhole(q[1], q[2]) ? 1 : n;
        auto at = [&](int i, int j) {
            const double s = static_cast<double>(i) / nx, t = static_cast<double>(j) / ny;
            const bool left = i == 0, right = i == nx, low = j == 0, high = j == ny;
            const int id = (left || right) && (low || high) ? (low ? (left ? q[0] : q[1]) : (left ? q[3] : q[2]))
                           : low                            ? nn.edge(q[0], q[1], i, nx)
                           : high                           ? nn.edge(q[3], q[2], i, nx)
                           : left                           ? nn.edge(q[0], q[3], j, ny)
                           : right                          ? nn.edge(q[1], q[2], j, ny)
                                                            : nn.quad(ring, i, j, n);
            return Grid{id, {(1.0 - s) * (1.0 - t), s * (1.0 - t), s * t, (1.0 - s) * t}};
        };
        for (int j = 0; j < ny; ++j)
            for (int i = 0; i < nx; ++i) add({at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)});
    }
    return lost ? std::vector<Kid>() : out;
}

// 자식 하나의 카드 줄 — 부모의 줄을 베껴 절점 칸과 딸린 값만 바꾼다. 값을 못 읽으면(매개변수) 거짓
bool kidRows(const std::vector<std::string>& L, const noderefs::Face& f, const Ring& r, const Kid& kid, std::vector<std::string>& rows) {
    rows.clear();
    for (size_t l : f.rows) rows.push_back(L[l]);
    auto row = [&](size_t line) -> std::string& { return rows[static_cast<size_t>(std::find(f.rows.begin(), f.rows.end(), line) - f.rows.begin())]; };
    for (size_t k = 0; k < f.nodes.size(); ++k)
        cardcut::setField(row(f.nodes[k].line), f.nodes[k].width, static_cast<size_t>(f.nodes[k].field), std::to_string(kid.node[k]));
    if (f.values.empty()) return true;
    const auto cells = cardcut::cut(L[f.values[0].line], f.values[0].width).f;
    auto text = [&](size_t k) { const size_t q = static_cast<size_t>(f.values[k].field); return q < cells.size() ? cells[q] : std::string(); };
    bool same = true;
    for (size_t k = 1; k < f.values.size(); ++k) same = same && (text(k) == text(0) || (r.at[k] == r.at[k - 1] && text(k).empty()));
    if (same) return true;   // 고른 값 — 부모의 글 그대로
    std::array<double, 4> at{};   // 고리 꼭짓점마다의 값(겹쳐 적은 칸은 앞 칸이 정한다)
    for (size_t k = f.values.size(); k-- > 0;) {
        double v = 0.0;
        const std::string t = text(k);
        if (!t.empty() && !carryover::realField(t, v)) return false;
        at[static_cast<size_t>(r.at[k])] = v;
    }
    for (size_t k = 0; k < f.values.size(); ++k) {
        if (text(k).empty() && k > 0 && r.at[k] == r.at[k - 1]) continue;   // 삼각형의 겹친 넷째 칸을 비워 둔 줄
        double v = 0.0, big = 0.0;
        for (size_t c = 0; c < 4; ++c) { v += kid.weight[k][c] * at[c]; big += std::abs(at[c]); }
        if (std::abs(v) < 1e-12 * big) v = 0.0;
        cardcut::setField(row(f.values[k].line), f.values[k].width, static_cast<size_t>(f.values[k].field), deckscan::trim(newnoderefs::realField(v, f.values[k].width - 1)));
    }
    return true;
}

}  // namespace

std::vector<Edit> split(const std::vector<newnoderefs::Source>& sources, int deckFw, const Mesh& mesh, const std::vector<Cut>& cuts,
                        const NewNodes& nn, Report& rep) {
    std::vector<Edit> out(sources.size());
    std::vector<noderefs::FaceScan> scans;
    std::unordered_map<int, std::vector<size_t>> users;   // 면의 절점 → 그 절점을 쓰는 부모(cuts 의 자리)
    for (size_t s = 0; s < sources.size(); ++s) {
        const auto& L = *sources[s].lines;
        const int fw = s == 0 ? deckFw : sources[s].editable ? std::min(deckFw, 10) : hasKeywordCard(L) ? deckFieldWidth(L) : deckFw;
        scans.push_back(noderefs::faces(L, fw, true));
        for (const auto& f : scans.back().faces)
            for (const auto& c : f.nodes) users[c.value];
    }
    bool solids = false;
    std::set<int> pids;   // 쪼갠 솔리드의 파트
    for (size_t k = 0; k < cuts.size(); ++k) {
        const Element& e = mesh.elements.at(cuts[k].eid);
        if (e.type != ElementType::QUAD4) { solids = true; pids.insert(e.partId); }
        if (users.empty()) continue;
        for (size_t q = 0; q < (e.type == ElementType::QUAD4 ? 4u : 8u); ++q) {
            const auto it = users.find(e.nodeIds[q]);
            if (it != users.end() && (it->second.empty() || it->second.back() != k)) it->second.push_back(k);
        }
    }

    auto tally = [&](const std::string& name, size_t kids) {
        auto it = std::find_if(rep.done.begin(), rep.done.end(), [&](const auto& d) { return d.first == name; });
        if (it == rep.done.end()) it = rep.done.insert(rep.done.end(), {name, {0, 0}});
        ++it->second.first;
        it->second.second += kids;
    };
    for (size_t s = 0; s < sources.size(); ++s) {
        const auto& L = *sources[s].lines;
        std::map<size_t, std::vector<std::string>> tail;   // `*LOAD_SEGMENT_ID` 의 키워드 줄 → 블록 뒤에 둘 자식 줄
        for (const auto& f : scans[s].faces) {
            std::vector<int> v;
            for (const auto& c : f.nodes) v.push_back(c.value);
            const std::vector<int> listed = v;
            const bool second = v.size() > 4;   // 2차 면(6 · 8 절점) — 꼭짓점만으로 부모를 찾는다. 1차 요소의 자식에는 줄 중간절점이 없다
            if (second) v.resize(v.size() == 6 ? 3 : 4);
            const Ring r = ringOf(v);
            // 그 절점을 다 가진 부모
            const std::set<int> need(v.begin(), v.end());
            std::map<size_t, size_t> hits;
            for (int n : need) for (size_t k : users[n]) ++hits[k];
            std::vector<Kid> kids;
            bool holds = false;
            for (const auto& [k, h] : hits) {
                if (h != need.size()) continue;
                holds = true;
                if (second || r.node.size() < 2) break;
                auto got = kidsOf(r, cuts[k], mesh, nn);
                if (got.size() > kids.size()) kids = std::move(got);   // 응집 요소의 옆면이 이웃 솔리드의 면이기도 하면 다 나뉜 쪽
            }
            if (!holds) continue;   // 쪼개지 않은 요소의 면
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[f.kwLine]));
            const std::string name = f.set > 0 ? kw + " " + std::to_string(f.set) : kw;
            if (!sources[s].editable) {
                rep.left[sources[s].label].insert(f.nodes[0].line);
                continue;
            }
            std::vector<std::vector<std::string>> rows(kids.size());
            bool ok = !kids.empty();
            for (size_t k = 0; ok && k < kids.size(); ++k) ok = kidRows(L, f, r, kids[k], rows[k]);
            if (!ok) {
                if (rep.kept.insert(listed).second && rep.kept.size() == 1) {
                    rep.keptFirst = name + " 절점 ";
                    for (size_t k = 0; k < listed.size(); ++k) rep.keptFirst += (k ? "-" : "") + std::to_string(listed[k]);
                }
                continue;
            }
            for (size_t k = 0; k < f.rows.size(); ++k) out[s].replace[f.rows[k]] = rows[0][k];
            // 번호(ID)를 단 하중 — ID 줄이 면마다 다시 오는지를 매뉴얼이 적지 않아(Vol_I *LOAD_SEGMENT) 첫 자식만 그 블록에 둔다
            auto& to = kw == "*LOAD_SEGMENT_ID" ? tail[f.kwLine] : out[s].insertAfter[f.rows.back()];
            for (size_t k = 1; k < rows.size(); ++k) to.insert(to.end(), rows[k].begin(), rows[k].end());
            tally(name, kids.size());
            if (f.set > 0) rep.sets.insert(f.set);
            if (kw == "*BOUNDARY_RADIATION_SEGMENT_VF_READ") rep.byNumber.insert(kw + "(viewfl 파일이 면의 차례로 적혀 있다)");
        }
        for (const auto& [kwLine, rows] : tail) {
            size_t last = kwLine;
            for (size_t l = kwLine + 1; l < L.size() && !cardcut::isKeywordLine(L[l]); ++l)
                if (!cardcut::isCommentLine(L[l]) && !cardcut::isBlank(L[l])) last = l;
            std::string head = deckscan::keywordToken(L[kwLine]);
            head.erase(std::string("*LOAD_SEGMENT").size(), 3);   // `_ID` — 폭 접미사(`+` · `-`)는 그대로
            auto& to = out[s].insertAfter[last];
            to.push_back(head);
            to.insert(to.end(), rows.begin(), rows.end());
        }
        const std::string where = sources[s].editable ? std::string() : "「" + sources[s].label + "」 의 ";
        for (const auto& n : scans[s].unread) rep.unread.insert(where + n);
    }
    // 면 · 변을 번호로 적은 줄 — 자식마다 그 번호의 면이 생겨 안쪽 면까지 든다
    for (size_t s = 0; s < sources.size(); ++s) {
        const auto& L = *sources[s].lines;
        for (const auto& b : scans[s].byNumber) {
            bool hit = b.edge ? rep.sets.count(b.set) > 0 : solids;
            if (!b.edge && b.option.rfind("PSLDF", 0) == 0) {
                size_t k = b.line;
                while (k > 0 && !cardcut::isKeywordLine(L[k])) --k;
                const auto f = cardcut::cut(L[b.line], keywordFieldWidth(L[k], deckFw) >= 20 ? 20 : 10).f;
                hit = pids.count(deckscan::fieldInt(f, 1)) || pids.count(deckscan::fieldInt(f, 2)) || pids.count(deckscan::fieldInt(f, 3));
            }
            if (hit) rep.byNumber.insert((sources[s].editable ? std::string() : "「" + sources[s].label + "」 의 ") + b.keyword + " " + b.option);
        }
    }
    return out;
}

std::vector<std::string> Report::messages() const {
    std::vector<std::string> out;
    if (!done.empty()) {
        size_t from = 0, to = 0;
        std::string list;
        for (size_t k = 0; k < done.size(); ++k) {
            from += done[k].second.first;
            to += done[k].second.second;
            if (k < 8) list += (k ? " · " : "") + done[k].first + "(" + std::to_string(done[k].second.first) + " → " + std::to_string(done[k].second.second) + ")";
        }
        if (done.size() > 8) list += " · 외 " + std::to_string(done.size() - 8) + " 묶음";
        out.push_back("  refine: 쪼갠 요소의 면을 적은 세그먼트 " + std::to_string(from) + " 개를 자식 면 " + std::to_string(to) + " 개로 바꿨다 — " + list);
    }
    if (!left.empty()) {
        size_t n = 0, k = 0;
        std::string list;
        for (const auto& [file, lines] : left) {
            n += lines.size();
            if (k++ < 6) list += (list.empty() ? "" : " · ") + ("「" + file + "」 " + std::to_string(lines.size()) + " 줄");
        }
        if (left.size() > 6) list += " · 외 파일 " + std::to_string(left.size() - 6) + "개";
        out.push_back("  [WARN] refine: 인클루드 안의 세그먼트 " + std::to_string(n) + " 줄(" + list + ")은 쪼갠 요소의 면인데 고치지 못한다(주 덱만 고친다) — 압력 · 접촉이 "
                      "새 절점에 걸리지 않는다. `flatten_includes: true` 로 펼쳐 돌린다");
    }
    if (!kept.empty())
        out.push_back("  [WARN] refine: 쪼갠 요소의 절점으로 적은 세그먼트 " + std::to_string(kept.size()) + " 개(첫 " + keptFirst + ")는 나누지 못해 그대로 두었다 — 그 요소의 면이 "
                      "아니거나 2차 면(6 · 8 절점)이거나 딸린 값이 매개변수(&)다. 압력 · 접촉이 새 절점에 걸리지 않는다");
    auto names = [](const std::set<std::string>& s) {
        std::string t;
        for (const auto& x : s) t += (t.empty() ? "" : " · ") + x;
        return t;
    };
    if (!byNumber.empty())
        out.push_back("  [WARN] refine: 면 · 변을 번호로 적은 " + names(byNumber) + " 은 고치지 못한다 — 쪼갠 뒤에는 그 번호가 자식마다 가리켜 안쪽 면 · 변까지 든다. 면을 절점으로 "
                      "적은 *SET_SEGMENT 로 바꿔 돌린다");
    if (!unread.empty())
        out.push_back("  [WARN] refine: " + names(unread) + " 에 절점을 읽지 못한 면이 있다(& 칸 · 중간이 빈 줄) — 쪼갠 요소의 면이면 나뉘지 않은 채 남는다");
    return out;
}

}  // namespace refinesegs
}  // namespace KooRemapper
