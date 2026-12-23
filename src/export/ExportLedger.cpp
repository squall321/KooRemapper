// 솔버 내보내기 대장 — 규칙 찾기(가장 긴 규칙 · 대상 먼저)와 블록마다의 판정 모으기
#include "export/ExportLedger.h"

#include "export/ExportMaterials.h"   // materialName — *MAT_024 는 이름의 규칙을 쓴다

#include <algorithm>
#include <cstring>

namespace KooRemapper {
namespace solver_export {

const char* clsName(Cls c) {
    switch (c) {
        case Cls::Ignored: return "ignored";
        case Cls::Exact:   return "exact";
        case Cls::Approx:  return "approx";
        case Cls::Dropped: return "dropped";
    }
    return "dropped";
}

namespace {

const Rule kCommon[] = {
#include "rules/common.inc"
};

// 규칙이 키워드에 맞는 길이 — 안 맞으면 0. 머리 맞춤은 '*' 을 뺀 길이, 통째 맞춤은 하나 더(같은 글의 머리 맞춤보다 이긴다)
size_t matchLen(const char* key, const std::string& kw) {
    const size_t n = std::strlen(key);
    if (n > 1 && key[n - 1] == '*') return kw.compare(0, n - 1, key, n - 1) == 0 ? n - 1 : 0;
    return kw == key ? n + 1 : 0;
}

const Rule* findRule(const RuleTable& target, const std::string& deckKeyword) {
    const std::string keyword = materialName(deckKeyword);
    // `_TITLE` 은 제목 줄 하나가 더 있을 뿐이다 — 제목을 뗀 이름의 규칙을 쓴다(제목까지 적은 규칙이 있으면 그것이 길어서 이긴다)
    std::string bare = keyword;
    if (bare.size() > 6 && bare.compare(bare.size() - 6, 6, "_TITLE") == 0) bare.resize(bare.size() - 6);
    const Rule* best = nullptr;
    size_t bestLen = 0;
    auto scan = [&](const RuleTable& t) {
        for (size_t i = 0; i < t.size; ++i) {
            const size_t len = std::max(matchLen(t.rows[i].key, keyword), matchLen(t.rows[i].key, bare));
            if (len > bestLen) { best = &t.rows[i]; bestLen = len; }
        }
    };
    scan(target);          // 같은 길이면 먼저 본 대상의 규칙이 남는다
    scan(commonRules());
    return best;
}

}  // namespace

const RuleTable& commonRules() {
    static const RuleTable t{kCommon, sizeof(kCommon) / sizeof(kCommon[0])};
    return t;
}

Ledger::Ledger(const std::vector<Block>& blocks, const RuleTable& target, const std::vector<Mark>& marks) : blocks_(blocks) {
    entries_.resize(blocks.size());
    for (size_t i = 0; i < blocks.size(); ++i) {
        Entry& e = entries_[i];
        e.items = blocks[i].items;
        e.rule = findRule(target, blocks[i].keyword);
        e.inTable = e.rule != nullptr;
        e.cls = e.rule ? e.rule->cls : Cls::Dropped;
        if (!e.rule) e.why.push_back("대장에 없는 키워드다 — 옮기지 않았다");
        else if (e.rule->why && *e.rule->why) e.why.push_back(e.rule->why);
    }
    for (const Mark& m : marks) mark(m.block, m.cls, m.why);
}

void Ledger::mark(int block, Cls cls, const std::string& why) {
    if (block < 0 || static_cast<size_t>(block) >= entries_.size()) return;
    Entry& e = entries_[static_cast<size_t>(block)];
    if (cls > e.cls) {
        if (e.cls == Cls::Ignored) e.why.clear();      // 뜻이 없다던 규칙의 까닭은 더는 맞지 않는다
        e.cls = cls;
    }
    if (!why.empty() && std::find(e.why.begin(), e.why.end(), why) == e.why.end()) e.why.push_back(why);
}

void Ledger::drop(int block, const std::string& why) {
    if (block < 0 || static_cast<size_t>(block) >= entries_.size()) return;
    entries_[static_cast<size_t>(block)].cls = Cls::Dropped;
    entries_[static_cast<size_t>(block)].why = {why};
}

void Ledger::unused(int block, const std::string& why) {
    if (block < 0 || static_cast<size_t>(block) >= entries_.size()) return;
    if (Entry& e = entries_[static_cast<size_t>(block)]; e.cls == Cls::Ignored) e.why = {why};
}

void Ledger::wrote(int block, size_t n) {
    if (block >= 0 && static_cast<size_t>(block) < entries_.size()) entries_[static_cast<size_t>(block)].wrote += n;
}

void Ledger::leave(int block, Cls cls, const std::string& why, size_t n) {
    mark(block, cls, why);
    if (block >= 0 && static_cast<size_t>(block) < entries_.size()) entries_[static_cast<size_t>(block)].left += n;
}

void Ledger::close() {
    for (size_t i = 0; i < entries_.size(); ++i) {
        Entry& e = entries_[i];
        if (e.cls != Cls::Exact && e.cls != Cls::Approx) continue;
        const size_t want = e.items ? e.items : 1;
        if (e.wrote + e.left >= want) continue;
        if (blocks_[i].empty && !e.items) {              // 약속한 키워드지만 데이터 줄이 없는 블록 — 잃은 것이 없다
            e.cls = Cls::Ignored;
            e.why = {"데이터 줄이 없는 블록이다"};
            continue;
        }
        if (e.items <= 1) mark(static_cast<int>(i), Cls::Dropped, "이 카드를 읽지 못했거나 옮기지 않았다");
        else mark(static_cast<int>(i), Cls::Dropped,
                  std::to_string(e.items) + " 가운데 " + std::to_string(e.wrote) + " 만 옮겼다");
    }
}

size_t Ledger::count(Cls c) const {
    return static_cast<size_t>(std::count_if(entries_.begin(), entries_.end(), [c](const Entry& e) { return e.cls == c; }));
}

size_t Ledger::outsideTable() const {
    return static_cast<size_t>(std::count_if(entries_.begin(), entries_.end(), [](const Entry& e) { return !e.inTable; }));
}

}  // namespace solver_export
}  // namespace KooRemapper
