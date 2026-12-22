// 솔버 내보내기 대상 등록 — 대상을 더할 때 고치는 자리는 여기 한 줄이다. 이름 짓기 도우미도 여기 둔다
#include "export/ExportTarget.h"

#include <cctype>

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

}  // namespace solver_export
}  // namespace KooRemapper
