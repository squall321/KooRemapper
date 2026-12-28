// OpenRadioss 쓰는 쪽의 뼈대 — 고쳐 쓰기(OpenRadiossTarget.cpp)와 세트 · 참조 · 강체(OpenRadiossRefs.cpp)가 함께 쓰는 클래스와 작은 도우미
#pragma once

#include "commands/contact_defs.h"        // ContactDef
#include "export/ExportCards.h"          // idPerCard · cardsInSet
#include "export/ExportMaterials.h"
#include "export/ExportTarget.h"
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"        // integralField · realField — 덱 정수 · 실수 칸 한 규칙
#include "parser/ElementCardLayout.h"

#include <algorithm>
#include <cctype>
#include <cstring>
#include <limits>
#include <map>
#include <set>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace solver_export {
namespace rad {

inline bool starts(const std::string& s, const char* head) { return s.rfind(head, 0) == 0; }
inline bool endsWith(const std::string& s, const char* tail) {
    const size_t n = std::strlen(tail);
    return s.size() >= n && s.compare(s.size() - n, n, tail) == 0;
}
inline std::string bare(std::string kw) {
    for (const char* t : {"_TITLE", "_ID"}) if (endsWith(kw, t)) kw.resize(kw.size() - std::strlen(t));
    return materialName(kw);
}
inline long long intOf(const std::vector<std::string>& f, size_t i) {
    long long v = 0;
    return i < f.size() && carryover::integralField(f[i], v) ? v : 0;
}
inline int idOf(const std::vector<std::string>& f, size_t i) { return static_cast<int>(intOf(f, i)); }
inline bool unread(const std::vector<std::string>& f, size_t i) { return i < f.size() && f[i].find_first_of("&<") != std::string::npos; }      // 값을 풀지 못한 &변수 · <식>(DeckParameters)
inline bool numOf(const std::vector<std::string>& f, size_t i, double& v) { return i < f.size() && carryover::realField(deckscan::trim(f[i]), v); }
inline double realOf(const std::vector<std::string>& f, size_t i) { double v = 0; return numOf(f, i, v) ? v : 0.0; }
inline bool tieName(const std::string& kw) { return kw.rfind("*CONTACT_TIED", 0) == 0 || kw.rfind("*CONTACT_SPOTWELD", 0) == 0; }      // starter 가 묶음(/INTER/TYPE2)으로 읽는 접촉
inline std::string i10(long long v) {
    const std::string s = std::to_string(v);
    return std::string(s.size() < 10 ? 10 - s.size() : 0, ' ') + s;
}
// 쓰지 않는 새 번호 — 가장 큰 번호의 다음. 그것이 정수의 끝이면 비어 있는 가장 작은 번호(다음 번호가 음수로 넘쳐 starter 가 멈췄다 — 오류 200023)
template <class T> T fresh(std::set<T>& used) {
    T id = used.empty() ? 0 : *used.rbegin();
    if (id < std::numeric_limits<int>::max()) ++id;
    else for (id = 1; used.count(id);) ++id;
    used.insert(id);
    return id;
}
std::string rowOf(const std::vector<std::string>& f, int w);     // 칸들을 w 폭의 한 줄로 — 수는 오른쪽, 글자는 왼쪽 맞춤. 폭을 넘는 실수는 줄여 적는다

class OrWriter : public Writer {
public:
    explicit OrWriter(const Model& m) : m_(m), out_(m.deck.blocks.size()) {}
    std::string plan(Ledger& led) override;
    void emit(std::ostream& out, const std::vector<std::string>& head) override;
    std::string detailJson() const override;

private:
    struct Out {
        bool keep = false;
        bool changed = false;              // 참이면 text, 거짓이면 덱의 줄 그대로
        bool whole = false;                // 블록을 통째로 새로 적었다 — 덱의 줄 자리로 더 고치지 않는다
        std::vector<std::string> text;
        std::vector<char> cut;             // 참인 줄은 적지 않는다(비었으면 뺄 줄이 없다) — text 나 덱의 줄 차례
        std::string note;                  // 뺀 카드 자리에 남기는 주석
        size_t tail = 0;                   // 비었어도 적는 줄의 끝(블록 머리에서 센 차례) — 마지막 요소의 옵션 카드
    };
    struct Card { size_t line = 0; std::vector<size_t> all; };       // 한 벌 — 첫 자료 줄 · 딸린 줄까지(ID 줄 · 둘째 카드)
    using SetKey = std::pair<Set::Kind, int>;
    enum class Weld : uint8_t { No, Holds, Pulls, Shears };          // 점용접이 아니다 · 끊어지지 않는 점용접 · 당김(SN)으로만 끊어지는 것 · 전단(SS)으로도 끊어지는 것
    struct Body { int lead = 0, set = 0; std::vector<int> nodes; Weld weld = Weld::No; };  // 강체 — 이끄는 PID(파트 · CNRB. 점용접은 0) · 그 절점 모두의 세트(0 = 아직) · 절점(오름차순)
    const Model& m_;
    std::vector<Out> out_;
    std::vector<std::string> own_;         // 폭 · 쉼표를 고쳐 적은 덱(plainCards) — 비었으면 덱 그대로다. 줄 자리는 같다
    std::vector<std::string> added_;       // 새로 지은 카드(끝에 붙인다)
    std::vector<std::string> rewrites_;    // 보고 — 무엇을 고쳐 적었나
    std::vector<int> noMaterial_, noSection_;   // 덱에 카드가 아예 없는 파트
    std::map<int, std::string> uses_;      // 재질 → 그것을 쓰는 요소(kStops 의 글자)
    std::map<std::pair<int, int>, std::vector<int>> held_;   // 절점 카드의 (TC, RC) → 절점
    std::unordered_map<int, size_t> lastNode_;    // 두 번 넘게 적은 절점 → 마지막 줄(겹침이 없으면 비어 있다)
    std::set<long long> coords_;           // 덱의 좌표계 번호
    std::set<long long> follower_;         // *CONSTRAINED_INTERPOLATION 의 종속 절점
    std::map<SetKey, bool> sets_;          // 덱의 세트 → 낸 파일에 있는가
    std::map<int, std::vector<int>> nodeSets_;   // 절점 세트 → 푼 절점(오름차순)
    std::vector<Body> bodies_;
    std::unordered_map<int, int> bodyOf_;  // 절점 → bodies_ 의 차례
    std::map<int, int> leadOf_;            // 강체 파트 · CNRB 의 PID → bodies_ 의 차례
    std::map<int, std::vector<uint32_t>> quad_;   // 블록 → 2차 셸 · 20 절점 육면체(Model::elems 차례)
    std::unordered_map<size_t, uint32_t> tri_;    // 삼각 셸 카드의 줄 → Model::elems 차례
    std::map<size_t, uint32_t> beam_;             // 보의 Card 1 이 있는 줄 → Model::elems 차례
    MaterialPlan mat_;                     // 탄성으로 대신할 재질 · 뺄 파트(흐르는 것)
    std::set<int> flow_;                   // 흐르는 파트 — 요소가 없는 것까지
    std::map<int, std::set<int>> plies_;   // *PART_COMPOSITE 블록 → 덱의 층 재질
    std::map<int, int> plastic_;           // 탄성 재질 → 적층의 층이 쓸 탄소성 사본
    std::set<char> open_;                  // 번호를 풀지 못한 카드가 있는 갈래(rules/openradioss_refs.inc 의 글자) — 덱에 없는 번호라고 단정하지 않는다
    std::map<size_t, std::set<std::string>> undefined_;   // 정의가 어디에도 없는 변수를 써서 뺀 블록 → 그 변수들
    std::map<size_t, std::string> curveless_;             // 낸 파일에 없는 곡선을 써서 뺀 블록 → 그 까닭(정의 없는 변수 때문이면 undefined_ 에 든다)
    struct CurveAt { size_t block; bool in; std::set<std::string> names; };      // 곡선 · 표의 첫 정의 — 블록 · 낸 파일에 있는가 · 그것이 쓰는 정의 없는 변수
    std::map<int, CurveAt> curves_;
    bool curvesOpen_ = false;              // 번호를 풀지 못한 곡선이 있다 — 덱에 없는 번호라고 단정하지 않는다
    std::set<int> sph_;                    // 입자(*ELEMENT_SPH)가 쓰는 파트 가운데 섹션이 남는 *SECTION_SPH 인 것
    std::set<int> gone_;                   // 요소도 재질 · 섹션도 없어 뺀 파트
    int stop_ = -1;                        // 끝 시각을 정하는 *CONTROL_TERMINATION 블록 — 뒤의 것
    int stiff_ = 0;                        // 터무니없이 단단한 재질(stiffMaterial)
    bool modelOnly_ = false;               // 명시로 푸는 덱이 아니다 — 해석 설정과 끝 시각을 뺀다
    bool onePoint_ = false;                // 셸 초기 응력이 면 안 한 점(NPLANE 1)이다
    std::set<int> setIds_, curveIds_, matIds_, sectionIds_;      // 이미 쓰는 번호 — 새 번호는 fresh 가 준다
    int unitCurve_ = 0;
    double end_ = 0;                                   // 해석 끝 시각(*CONTROL_TERMINATION)

    const std::vector<std::string>& L() const { return own_.empty() ? m_.deck.lines : own_; }
    const Block& B(size_t b) const { return m_.deck.blocks[b]; }
    int fieldWidth(size_t b) const { return keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth); }      // 이 블록의 폭(8 · 10 · 20) — 덱의 폭과 이름 끝의 표지가 정한다
    int width(size_t b) const { return fieldWidth(b) >= 20 ? 20 : 10; }
    // 새로 짓거나 갈아 적는 카드의 머리는 모두 여기서 짓는다 — 자료 줄의 폭(8 · 10 · 20)이 덱의 폭과 다르면 표지를 붙인다(Vol_I 19315-19360). 빠지면 starter 가 오류 없이 다른 값으로 읽는다(재 봄)
    std::string headOf(const std::string& name, int fw) const { return name + (fw == m_.deck.fieldWidth ? "" : fw >= 20 ? " +" : fw == 10 ? " %" : " -"); }
    std::vector<ContactDef> contactOf(size_t b, bool now) const;
    std::vector<std::string> cut(size_t b, size_t line) const;   // 카드 줄을 칸으로 — 질량 · 스프링처럼 칸 폭이 고르지 않은 요소 카드까지
    std::vector<std::string> beamCard(size_t b, size_t line) const;       // 보의 Card 1 — 정수 칸 열(빈 칸이 있어도 뒤 칸이 당겨지지 않는다)
    const Material* material(int mid) const { const auto it = m_.materials.find(mid); return it == m_.materials.end() ? nullptr : &it->second; }
    bool rigidPart(const Part& p) const { const Material* k = material(p.mid); return k && k->name == "*MAT_RIGID" && !mat_.elastic.count(p.mid); }
    bool elastic(int mid) const { const Material* k = material(mid); return k && (k->name == "*MAT_ELASTIC" || mat_.elastic.count(mid)); }   // 낸 파일에서 탄성 재질인가

    // 자료 줄(주석 뺌 · 빈 줄은 카드 · 끝의 빈 줄 뺌)
    std::vector<size_t> dataOf(size_t b) const {
        std::vector<size_t> d;
        for (size_t j = B(b).begin + 1; j < B(b).end; ++j) if (!cardcut::isCommentLine(L()[j])) d.push_back(j);
        while (!d.empty() && cardcut::isBlank(L()[d.back()])) d.pop_back();
        return d;
    }
    // 제목 · ID 줄을 뺀 카드 줄(한 블록에 여럿인 *SECTION_*_TITLE · *HOURGLASS_TITLE 은 벌마다의 제목까지)
    std::vector<size_t> cardsOf(size_t b) const;
    std::vector<size_t> headsOf(size_t b, const std::vector<size_t>& rows, size_t period) const;   // 벌마다 첫 줄의 차례
    std::vector<Card> cardsWithId(size_t b) const;     // *BOUNDARY_SPC_* · *BOUNDARY_PRESCRIBED_MOTION_* · idPerCard — ID 줄이 벌마다 낄 수 있고 둘째 카드가 딸린다
    std::pair<char, std::vector<Card>> definitions(size_t b) const;      // *DEFINE_* 의 갈래(rules/openradioss_refs.inc 의 글자)와 번호마다 한 벌
    void lostCurves(Ledger& led);
    std::string noCurve(int id) const;                 // 낸 파일에 없는 곡선이면 까닭 — 있거나 없다고 단정하지 못하면 빈 글자
    std::vector<std::vector<size_t>> cardGroups(size_t b) const;         // 블록의 카드마다 그 줄들
    std::vector<Card> nodalBodies(size_t b) const;     // *CONSTRAINED_NODAL_RIGID_BODY* — 강체마다 제목 · Card 1 · 옵션 카드
    std::vector<Card> partCards(size_t b) const;       // *PART 와 옵션이 붙은 꼴 — 제목 · 번호 줄 · 옵션 카드(적층은 빈 목록)
    std::vector<Card> walls(size_t b) const;           // *RIGIDWALL_* — 벽마다 ID 줄 · Card 1 · Card 2 · 옵션 카드
    std::vector<std::string>& textOf(size_t b) {
        Out& o = out_[b];
        if (!o.changed) {
            o.changed = true;
            o.text.assign(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end));
        }
        return o.text;
    }
    void rename(size_t b, const std::string& name) { textOf(b)[0] = headOf(name, fieldWidth(b)); }      // 이름만 간다
    void rewrite(size_t b, std::vector<std::string> v) {         // 블록을 통째로 새로 적는다 — 첫 줄은 이름, 자료 줄은 블록의 폭이다
        Out& o = out_[b];
        v[0] = headOf(v[0], fieldWidth(b));
        o.changed = o.whole = true;
        o.cut.clear();
        o.text = std::move(v);
    }
    std::string nameNow(size_t b) const { return deckscan::kwBare(deckscan::keywordToken(lineNow(b, B(b).begin))); }      // 여기까지 고쳐 적은 이름(대문자 · 표지 뗌)
    std::string& dropOption(size_t b, const char* option) {      // 이름에서 옵션 하나를 뗀다 — 덱은 소문자로도 적는다
        std::string& head = textOf(b)[0];
        std::transform(head.begin(), head.end(), head.begin(), [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
        return head.erase(head.rfind(option), std::strlen(option));
    }
    const std::string& lineNow(size_t b, size_t line) const { return out_[b].changed ? out_[b].text[line - B(b).begin] : L()[line]; }
    std::string& lineOf(size_t b, size_t line) { return textOf(b)[line - B(b).begin]; }
    void setCell(size_t b, size_t line, size_t col, const std::string& v);      // 지금 줄의 칸 하나(폭은 블록의 것)
    bool isCut(size_t b, size_t line) const { const auto& c = out_[b].cut; return line - B(b).begin < c.size() && c[line - B(b).begin]; }
    void cutLines(size_t b, const std::vector<size_t>& lines) {
        std::vector<char>& c = out_[b].cut;
        if (c.empty()) c.assign(B(b).end - B(b).begin, 0);
        for (const size_t j : lines) c[j - B(b).begin] = 1;
    }
    bool allCut(size_t b) const;                       // 자료 줄이 하나도 안 남았다
    void addCards(std::vector<std::string> v) {        // 표준 폭으로 지은 카드
        if (m_.deck.fieldWidth >= 20) widenGeneratedCards(v, m_.deck.fieldWidth);
        added_.insert(added_.end(), v.begin(), v.end());
    }
    void addCopied(std::vector<std::string> v, int fw) {        // 덱의 줄에서 베낀 카드 — 자료 줄이 이미 fw 폭이다(다시 넓히면 깨진다)
        v[0] = headOf(v[0], fw);
        added_.insert(added_.end(), v.begin(), v.end());
    }

    struct Curve { double sfa = 1, sfo = 1, offa = 0, offo = 0; std::vector<std::pair<double, double>> pt; bool ok = true; };
    Curve curveOf(size_t b) const;
    int curveAt(long long id) const;
    void lostFields(size_t b, Ledger& led);
    void sectionNotes(size_t b, Ledger& led);
    void layerAngles(size_t b, Ledger& led);
    void spin(size_t b, size_t line, Ledger& led);
    void spinsTogether(Ledger& led);
    void spotWelds(Ledger& led);
    void beamSection(size_t b, size_t card1, size_t card2, Ledger& led);
    void weldSection(size_t b, size_t card1, size_t card2, Ledger& led);
    void plainBeam(size_t b, size_t card1, size_t card2, const std::vector<int>& parts, Ledger& led);
    void meshLines(size_t b, Ledger& led);
    size_t lostIn(size_t b) const { const auto n = m_.lostCards.find(static_cast<int>(b)); return n == m_.lostCards.end() ? 0 : n->second; }   // 모델에 담지 못한 요소 카드 수
    bool leaveOutLost(size_t b);
    bool tet10Order(std::vector<std::string>& tok) const;
    const Node* nodeLine(const std::string& l, int iw, std::vector<std::string>& f, bool& same) const;
    void beamNotes(size_t b, Ledger& led);
    void quadratic(size_t b, Ledger& led);
    bool stays(size_t b, const Ledger& led) const;         // 규칙이 이 카드를 파일에 남기는가
    void undefinedCards(Ledger& led);
    void parameters(Ledger& led);
    void composite(size_t b, Ledger& led);
    void partOptions(size_t b, Ledger& led);
    void prony(size_t b, Ledger& led);
    bool erosion(size_t b, Ledger& led);               // 카드를 뺐으면 거짓
    bool usedBy(int mid, const char* letters) const;
    void freeBlanks(size_t b);
    void renameContact(size_t b);
    void unbreakable(size_t b, Ledger& led);
    void leaveOut(size_t b, const std::string& note) { out_[b].keep = false; out_[b].note = "$ [export_solver] left out: " + B(b).keyword + " (" + std::to_string(B(b).line) + ") - " + note; }
    void softStiffness(size_t b, Ledger& led);
    int stiffMaterial() const;
    void timeCurves(Ledger& led);
    void tieCard(size_t b, Ledger& led);
    void otherNotes(size_t b, Ledger& led);
    int unitCurve();
    void materialNeeds(size_t b, Ledger& led);
    void materialBlanks(Ledger& led);
    void rubber(size_t b, Ledger& led);
    std::string rubberStops(size_t b) const;
    void unitSpecimen(size_t b, size_t line, Ledger& led);
    void simplifiedRubber(size_t b, Ledger& led);
    void shellPressure(Ledger& led);
    void substitute(size_t b, const Material& k, Ledger& led);
    void solidSection(size_t b, Ledger& led);
    std::string stopsAt(int mid) const;
    void weldUnits(Ledger& led);
    void laterCards(Ledger& led);
    void tables(Ledger& led);
    void plainCurves(Ledger& led);
    void leaveOutFlow(Ledger& led);
    std::string checkParts(Ledger& led);
    std::string contactCells(size_t b, size_t line) const;
    void addNodeSet(int sid, const std::string& title, const std::vector<int>& ids);

    // OpenRadiossRefs.cpp
    void plainCards(Ledger& led);
    void sets(Ledger& led);
    void refs(Ledger& led);
    void definedAxes(Ledger& led);
    void misread(Ledger& led);
    std::string transformation(size_t b, const Card& c, Ledger& led);
    void frictions(Ledger& led);
    void particles(Ledger& led);
    void histories(Ledger& led);
    void localAxes(Ledger& led);
    void inertias(Ledger& led);
    void rigidBodies();
    void rigidSets(Ledger& led);
    const Set* modelSet(Set::Kind kind, int sid) const;
    const std::vector<int>* nodesOf(int sid) const;    // 절점 세트의 절점(오름차순) — 정하지 못했으면 nullptr
    std::map<int, bool> boxes() const;
    bool resolveNodes(const std::vector<size_t>& blocks, std::vector<int>& ids, std::string& why, Ledger& led) const;
    static std::string nameOf(const Body& body);
    int wholeBody(Body& body);
    std::set<std::pair<Cls, std::string>> holdNodes(const std::vector<int>& nodes, const std::string& title, const std::vector<std::string>& cells, int fw, std::set<std::string>& done);
    void nodeSpeeds(Ledger& led);
    void initialSpeeds(Ledger& led);
    void zeroSpeeds(Ledger& led);
    void wallNodes(Ledger& led);
};

}  // namespace rad
}  // namespace solver_export
}  // namespace KooRemapper
