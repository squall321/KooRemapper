// help 카탈로그 검색·출력 로직 — 데이터 본체는 HelpCatalogData.inc (tools/help/gen_help_cpp.py 가 생성)
#include "cli/HelpCatalog.h"

#include <algorithm>
#include <cctype>
#include <sstream>

namespace KooRemapper {
namespace help {

#include "HelpCatalogData.inc"

const std::vector<OpHelp>& catalog() {
    return kOpHelps;
}

namespace {

std::string lower(const std::string& s) {
    std::string r = s;
    std::transform(r.begin(), r.end(), r.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    return r;
}

std::vector<std::string> tokens(const std::string& s) {
    std::vector<std::string> out;
    std::istringstream is(s);
    std::string t;
    while (is >> t) out.push_back(lower(t));
    return out;
}

const char* kBar = "==============================================================================";

} // namespace

const OpHelp* find(const std::string& name) {
    std::string q = lower(name);
    for (const auto& op : kOpHelps) {
        if (q == op.name) return &op;
    }
    return nullptr;  // 별칭은 여러 op 에 걸칠 수 있어 search 로만 찾는다
}

std::vector<const OpHelp*> search(const std::string& query) {
    std::vector<std::pair<int, const OpHelp*>> scored;
    auto toks = tokens(query);
    if (toks.empty()) return {};
    for (const auto& op : kOpHelps) {
        std::string name = op.name;
        std::string alias = lower(op.aliases);
        std::string summary = lower(std::string(op.summary) + " " + op.category + " " + op.usage);
        int total = 0;
        bool all = true;
        for (const auto& t : toks) {
            int best = 0;
            if (name == t) best = 100;
            else if (name.find(t) != std::string::npos) best = 60;
            else if ((" " + alias + " ").find(" " + t + " ") != std::string::npos) best = 50;
            else if (alias.find(t) != std::string::npos) best = 40;
            else if (summary.find(t) != std::string::npos) best = 15;
            if (best == 0) { all = false; break; }
            total += best;
        }
        if (all) scored.push_back({total, &op});
    }
    std::stable_sort(scored.begin(), scored.end(),
                     [](const auto& a, const auto& b) { return a.first > b.first; });
    std::vector<const OpHelp*> out;
    for (const auto& s : scored) out.push_back(s.second);
    return out;
}

void printOverview(std::ostream& os, const std::string& version) {
    os << "KooRemapper " << version << " — LS-DYNA .k 메시·재질 변환 CLI (" << kOpHelps.size() << " op)\n\n";
    os << "사용법\n";
    os << "  KooRemapper <op> [인자]           op 대부분은 <config.yaml> 하나를 받는다\n";
    os << "  KooRemapper help <op>             상세 + 빈 폴더에서 그대로 돌아가는 사례\n";
    os << "  KooRemapper <op> --help           위와 같음\n";
    os << "  KooRemapper help <검색어...>      이름·별칭·설명 검색 (한글 가능: 초기응력, 접촉, 재질)\n";
    os << "  KooRemapper help all              전 op 상세 (LLM 이 한 번에 읽기용)\n\n";
    std::vector<std::string> cats;
    for (const auto& op : kOpHelps) {
        if (std::find(cats.begin(), cats.end(), op.category) == cats.end()) cats.push_back(op.category);
    }
    for (const auto& c : cats) {
        os << "  [" << c << "]\n";
        for (const auto& op : kOpHelps) {
            if (c != op.category) continue;
            std::string n = op.name;
            n.resize(std::max<size_t>(n.size(), 16), ' ');
            os << "    " << n << " " << op.summary << "\n";
        }
    }
    os << "\n공통 규칙\n";
    os << "  - YAML 의 model/base_model 로 입력, output 으로 출력 이름 (확장자 생략 op 는 .k 가 붙는다)\n";
    os << "  - 명령줄에 준 경로만 작업 폴더 기준. 모든 op 은 YAML 안의 상대 경로\n";
    os << "    (model/base_model/output/dat_file/dynain…)를 그 YAML 파일이 있는 폴더 기준으로 푼다 —\n";
    os << "    폴더가 붙은 상대 경로(../data/box.k)도 같고, 작업 폴더로 되돌아가지 않는다\n";
    os << "    (KooRemapper strip cfg/strip.yaml 의 output: ../data/box_stripped.k → cfg/../data/box_stripped.k)\n";
    os << "  - matdb 의 database 도 YAML 폴더 기준이다. 그 자리에 없고 폴더 없는 이름이면 번들에서 찾는다\n";
    os << "    (키를 생략하면 번들 materials/material_db.json). 폴더가 붙은 상대 경로는 번들로 넘어가지 않는다\n";
    os << "  - battery 의 dynain_file 은 경로가 아니라 *INCLUDE_DYNAIN 에 그대로 찍히는 문자열이다\n";
    os << "    (KooRemapper 는 열지 않는다 — 산출 덱 옆에서 솔버가 찾을 이름으로 적을 것)\n";
    os << "  - 남은 예외: map 의 bent/flat/output 은 아직 작업 폴더 기준이다\n";
    os << "  - 단독 op 명령은 operations 항목이 2개 이상인 YAML 을 거절하고 종료 코드 1 (assemble 로 실행할 것)\n";
    os << "  - 값 뒤 '# 주석' 은 떼어내고 값과 키를 감싼 따옴표도 벗긴다. 따옴표 안의 '#' 는 값으로 남는다\n";
    os << "    (작은따옴표 안 '' · 큰따옴표 안 \\\" 는 따옴표를 닫지 않는다 — ['it''s #1'] 의 ' #1' 도 값)\n";
    os << "  - 여러 줄로 접힌 값은 YAML 대로 이어 읽는다(2026-12-04 — PyYAML 기본 폭 80): 흐름 목록 [a,⏎ b] · 더 깊이 들여쓴 평문 이어짐 ·\n";
    os << "    끝 '\\' 로 이은 큰따옴표 · 접힌 작은따옴표. 카드 키(material_card …)가 아닌 블록 값('notes: |') 안의 줄은 키로 읽지 않는다.\n";
    os << "    이을 수 없는 꼴(닫히지 않은 따옴표 · 괄호, 이어짐 줄의 ': ', 대시 뒤 탭)은 [ERROR] 「YAML N번째 줄: …」 + 종료 코드 1\n";
    os << "  - 큰따옴표 안 역슬래시는 YAML 이스케이프(\\n \\t \\b \\uXXXX …)로 푼다 — YAML 에 없는 이스케이프(\\d · 16진이 모자란 \\U)는\n";
    os << "    그대로 둔다. 경로 · 이름 · 제목 · 키워드 값에 풀린 제어 문자(줄바꿈 · 탭 …)가 들면 종료 코드 1 — Windows 경로는 작은따옴표로\n";
    os << "  - 참 · 거짓 값은 true/false · yes/no · on/off · 1/0(대소문자 무관 — dynain_embed · flatten_includes · strict_no_write …).\n";
    os << "    그 밖의 값은 종료 코드 1(단독 op 의 dynain_embed 도 — 2026-12-04). 단독 op 의 flatten_includes 만 경고 뒤 거짓\n";
    os << "  - target_pid · target_pids: all · N · N-M · [N, …](따옴표 칸 '2' 도). 못 읽는 값 · 빈 목록 [] · 둘 함께는 종료 코드 1\n";
    os << "  - 설정 YAML 의 수 칸(assemble 과 단독 op 설정 — load · boundary · rbe · matdb · database · contact · battery · cclip …)은 값 전체가\n";
    os << "    수여야 한다 — 정수 칸은 정수 전체 · 실수 칸은 유한한 실수 전체(따옴표 · 뒤 주석은 그대로 · 목록은 칸마다).\n";
    os << "    「5,0」 · 「10abc」 · 정수 칸의 「1.5」 · 빈 값(key: · ~ · null)은 「<키> 를 수로 읽지 못했다」 + 종료 코드 1\n";
    os << "    (2026-12-12 assemble · 단독 열셋 — 2026-12-19 그 밖 리더 모두(U4) — 전엔 앞머리 수만 읽거나 기본값으로 버렸다).\n";
    os << "    cnrb2spring · applyfold 묶음 파일은 제 글 그대로 — 받는 값만 같다. surfmesh 의 pids: null 은 덱 전체(그대로)\n";
    os << "  - 수 목록 칸(load · boundary · rbe 의 direction 셋 · curve 항목 · wrap center · indent points 항목 둘)은 괄호 목록 꼴 [a, b(, c)] —\n";
    os << "    괄호가 아니거나 빈 목록 · 원소 수가 틀리면 「<키> 를 수 목록으로 읽지 못했다」 + 종료 코드 1(2026-12-13 — 전엔 말없이 버렸다).\n";
    os << "    YAML null(빈 값 key: · ~ · null)도 수 칸과 같이 종료 코드 1 — 주지 않으려면 키를 뺀다(2026-12-13)\n";
    os << "  - 홑 값의 목록 칸(strip keywords · fillet faces · contact include/exclude · pids · mids · direction · center · parts · axis · pivot …)은\n";
    os << "    한 줄 [a, b] 와 여러 줄 「- 값」(키보다 들여 써도 · 키와 같은 열에도)을 같은 뜻으로 읽는다(2026-12-23 — 전엔 칸에 따라 한 줄 꼴만\n";
    os << "    읽어 여러 줄 목록을 말없이 버렸다). 「- 값」 자리가 홑 값이 아니면(빈 항목 · 키 · 겹친 목록) 줄 번호와 칸 이름을 말하고 종료 코드 1\n";
    os << "    항목이 키 · 값 묶음인 목록(loads · boundaries · rbe · swaps · merge · layers …)도 대시를 키와 같은 열에 적어도 된다(PyYAML 의 기본\n";
    os << "    꼴 — 전의 단독 boundary · rbe 는 그 목록을 통째로 버리고 종료 코드 0 이었다)\n";
    os << "  - 모르는 키는 키마다 [WARN] 한 줄 「[op] 모르는 키 X (비슷한 키: Y)」 — 종료 코드는 그대로(2026-12-03).\n";
    os << "    설정 오류로 멈출 때도 [ERROR] 보다 먼저 낸다(2026-12-04). assemble 항목 안에 둔 맨 위 키(strict_no_write …)도 경고한다(맨 위로 옮겨라).\n";
    os << "    id_floor · rebind_entities_after_remesh · cad_solid_merge_to_deck · apply_carryover_plan 은 거절(종료 코드 1)\n";
    os << "    파트를 고르는 칸(target_pid · target_pids)을 받지 않는 자리에 적으면 종료 코드 1 이고 제 칸을 알려 준다(2026-12-23 —\n";
    os << "    target_pid(s) 로 파트를 고르는 명령에 적은 pid · pids 도 같다. 전엔 경고 한 줄 뒤 덱 전체에 걸렸다)\n";
    os << "  - YAML 들여쓰기에 탭은 못 쓴다 — [ERROR] + 종료 코드 1 (파일 전체 검사. '|' 블록 안 줄도 공백).\n";
    os << "    목록 대시 뒤에는 빈칸만(대시와 값 사이의 탭 '-<TAB>값' · '- <TAB>값' 은 종료 코드 1 — PyYAML 도 거절)\n";
    os << "    쌍점 뒤 · 값 뒤에도 빈칸만('c:<TAB>2' · '- x<TAB>' · 'c: 2<TAB># 메모' 는 종료 코드 1 — PyYAML 도 거절 · 2026-12-04)\n";
    os << "    예외: 되감을 수 없는 입력(파이프·프로세스 치환·/dev/stdin)에는 이 검사가 없다\n";
    os << "  - 파일 앞 UTF-8 BOM 은 무시한다 (윈도우 편집기가 붙여도 그대로 돈다)\n";
    os << "  - 덱을 고쳐 쓰는 op 은 주 덱만 고친다. 대상(파트·재질·CNRB·지울 카드)이 *INCLUDE 안에만 있으면 종료 코드 1 로\n";
    os << "    멈추고, `flatten_includes: true` 를 주면 닫힘을 펼쳐 *INCLUDE 없는 한 덱으로 고친다(2026-10-17 —\n";
    os << "    못 읽는 인클루드 · 순환 · 폭을 바꾸는 *INCLUDE ± 는 펼치지 않고 까닭을 말한다)\n";
    os << "  - 쓸 파일(output · report · .dynain · IGA · 대응표 같은 곁 파일)이 읽는 파일(설정 YAML · 모델 · 그 *INCLUDE 닫힘 ·\n";
    os << "    따라가지 않는 *INCLUDE_TRANSFORM 같은 변형 인클루드의 파일 · dynain/bundle/dat/entities 같은 다른 입력)과 같은 파일이면\n";
    os << "    — 철자(./ · ../ · 절대 경로) · 심볼릭 링크 · 하드 링크가\n";
    os << "    달라도 — 아무것도 쓰지 않고 [ERROR] + 종료 코드 1 (2026-11-07). in-place 는 assemble 만(output == base_model)\n";
    os << "  - 덱 · dynain · IGA 를 쓰다 실패하면(디스크 참 · 할당량 · 파일 크기 상한 · EIO) [ERROR] + 종료 코드 1 —\n";
    os << "    extract-parts · apply_carryover_plan 은 바꿔 넣지 않는다(앞 파일 그대로 — 바꿔 넣을 때 제자리로 옮겨 쓰다 멈추면 그 파일은\n";
    os << "    잘렸다고 말한다). 바로 쓰는 op 의 그 파일은 잘렸을 수 있다. op 이 [WARN] 으로 견디는 임시 쓰기(map 의 앞처리 평판)는\n";
    os << "    종료 코드를 바꾸지 않는다(2026-11-08)\n";
    os << "  - restack·merge 는 비운 PID 를 가리키던 자리를 옮기고, 못 옮기면 rc=1 (pid_refs: warn 으로 끌 수 있다)\n";
    os << "    --strict-no-write(YAML strict_no_write: true)를 주면 그때 덱 · dynain · IGA 를 하나도 쓰지 않고 목록을 콘솔로 낸다\n";
    os << "    (restack · merge · assemble · cnrb2spring · 2026-12-03 — 없으면 덱은 쓰고 rc=1). 이 넷의 모르는 플래그(오타)는\n";
    os << "    「Unknown option: X」 + 종료 코드 1(2026-12-04)\n";
    os << "    place_fragment 도 같은 규칙이되, 못 옮긴 자리가 있으면 플래그와 상관없이 아무것도 쓰지 않는다(2026-12-25)\n";
    os << "  - 실패하면 [ERROR] 줄을 찍고 종료 코드 1\n";
    os << "    pressmap · prestressgate 는 까닭을 나눈다 — 1 입력이 틀림 · 2 내부 오류 · 3 대상이 없음 · 4 거절 · 5 자체 검사에 걸림(2026-12-27)\n";
    os << "    relaxbundle · relaxjudge · statetransfer 는 까닭마다 1 ~ 5 를 가른다(각 도움말의 「끝 코드」) — 까닭은 stderr 로 내고 모르는 키는 거절한다\n";
    os << "  - SIF 안 경로: /opt/kooremapper/bin/KooRemapper, 번들 재질 DB /opt/kooremapper/materials/material_db.json\n";
}

void printHeader(std::ostream& os, const OpHelp& op) {
    os << kBar << "\n" << op.name << " — " << op.summary << "   [" << op.category << "]\n" << kBar << "\n";
    os << "검색어: " << op.aliases << "\n\n사용법\n";
    std::istringstream is(op.usage);
    std::string line;
    while (std::getline(is, line)) os << "  " << line << "\n";
}

void printExample(std::ostream& os, const OpHelp& op) {
    if (!op.cmds.empty()) {
        os << "\n사례 — 빈 폴더에서 파일을 만들고 명령을 순서대로 실행\n";
        os << "-----8<----- 여기부터 그대로 복사 -----8<-----\n";
        for (const auto& f : op.files) {
            os << "--- 파일: " << f.name << " ---\n" << f.content;
        }
        for (const auto* c : op.cmds) os << "$ " << c << "\n";
        os << "-----8<----- 여기까지 ------------------------8<-----\n";
    }
    if (!op.needs.empty()) {
        os << "필요한 입력 (KooRemapper 저장소 예제 파일 — 같은 형식의 자기 모델로 바꿔 쓸 것)\n";
        for (const auto* n : op.needs) os << "  " << n << "\n";
    }
    if (!op.notes.empty()) {
        os << "\n주의\n";
        for (const auto* n : op.notes) os << "  - " << n << "\n";
    }
}

} // namespace help
} // namespace KooRemapper
