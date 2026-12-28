// 주 덱의 *INCLUDE 닫힘을 매뉴얼 규칙대로 읽는다 — 번호 발행과 참조 검사가 함께 쓰는 정본
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <set>
#include <unordered_map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
class Mesh;
struct IncludedLines;   // parser/CaseScope.h — 펼친 줄에서 끌어온 파일의 자리
namespace include_closure {

// 왜 이 단위가 있나 (2026-10-15).
//
//   인클루드를 따라가는 구현이 이미 **넷**이었고 서로 달랐다.
//     · `cleanup_nodes` — 재귀·순환 감지는 있으나 상대경로를 **포함하는 파일의 폴더**로 풀고
//       못 읽은 파일을 **말없이** 넘긴다
//     · `modelmeta` — **한 단계만** 따라가고, `*INCLUDE_*` 를 전부 맨 `*INCLUDE` 처럼 읽는다
//       (`*INCLUDE_PATH` 의 디렉터리를 파일로 열고, `_TRANSFORM` 파일을 **오프셋 없이** 읽는다)
//     · `cclip` — 한 단계
//     · `IncludeScan` — 세기만 하고 읽지 않는다(그것이 그 단위의 목표였다)
//   그 사이에서 두 결함이 났다 — 번호 발행자가 인클루드에 쓰인 번호를 **다시 낼 수 있고**,
//   `info --strict` 가 인클루드 조각은 막으면서 **주 덱은 「단정 불가」로 안 본다**(실사용 study
//   덱 1,683장 실측 — 막힌 142장의 92% 가 조각, 인클루드를 가진 주 덱 83장은 한 장도 안 봤다).
//
// 따르는 규칙 — 매뉴얼 그대로(R16, Vol_I).
//   · 맨 `*INCLUDE` 는 이름 카드를 **여러 장** 받고 다음 키워드가 끝낸다            179253-179254
//   · 이름은 `␣+` 로 **세 줄까지** 잇는다(최대 236자)                                179670-179674
//   · 인클루드는 중첩된다                                                           179636-179638
//   · 인클루드 파일 안의 `*END` 는 **그 파일만** 끝낸다                               179654
//   · 이름 뒤의 `+` · `-`(`*INCLUDE +` · 붙여 쓴 `*INCLUDE+`)는 끌어온 파일의 카드가 모두 LONG(20 칸) · 표준(8 칸)이라는 뜻이다   19349-19351
//     (2026-12-23 — 그 파일의 키워드 줄마다 제 접미사가 없으면 그 부호를 달아 담는다. 폭을 키워드 줄에서 읽는 소비자가 모두 맞게 읽는다.
//     예전엔 띄어 쓴 꼴은 주 덱 폭으로 읽어 쓰이는 절점을 고아로 지웠고, 붙여 쓴 꼴은 따라가지 않았다)
//   · 찾는 순서 — **로컬 디렉터리 먼저**, 못 찾고 이름에 경로가 없으면 `*INCLUDE_PATH`
//     디렉터리. `_RELATIVE` 는 입력 파일 위치 기준                                     181591-181600
//   로컬 디렉터리 = **주 덱의 폴더**로 본다(LS-DYNA 는 덱 폴더에서 돈다). 중첩 인클루드도 하위
//   파일의 폴더가 아니라 거기서 찾는다 — 더 넓게 찾으면 LS-DYNA 가 못 찾을 덱을 괜찮다고 한다.
//   인클루드 파일 맨 앞의 UTF-8 BOM 은 뗀다(`read` · `readPaths` 둘 다 — 2026-11-07).
//
// 따라가지 않는 것 — **말한다**. 맨 `*INCLUDE` 가 아닌 인클루드 카드(`_TRANSFORM` 의 ID 오프셋
// IDNOFF·IDEOFF·IDPOFF·IDMOFF·IDSOFF…, `_BINARY`·`_NASTRAN`·`_AUTO_OFFSET`·`_STAMPED_*`…)는
// `notFollowed` 에 적는다. 오프셋을 모른 채 읽으면 번호가 **그럴듯하게 틀린다** — 가장 나쁜 꼴이다.
// (실사용 88장 · 카드 408장이 전부 맨 `*INCLUDE` 였다 — 2026-10-15.)

// ★크기 관문(2026-11-22 · 미룬 결함 3차 4판 L-01) — 인클루드 파일을 **열기 전에** 크기를 본다. 줄로 담는 걸음(`read`)은 주 덱과
// 끌어온 파일의 바이트 합 × 9(줄로 가르는 리더가 쓰는 메모리 어림 — StepForge D-684 「큰 덱 크기 관문」 과 같은 값)가, 흘려 읽는
// 걸음(`readPaths`)은 그 파일 하나가 남은 메모리(`/proc/meminfo` MemAvailable)의 1/4 을 넘으면(줄바꿈이 없는 파일은 한 줄로 읽히고
// 문자열은 두 배로 자란다) 열지 않고 이것을 던진다. 예전엔 474 바이트 주
// 덱이 끌어온 34 GB 희소 파일(줄바꿈이 없어 한 줄)을 다 읽으려 했다 — 박스 메모리를 쓰고(earlyoom 이 남을 죽인다) 8 GB 주소 공간
// 상한 아래에선 4 GB 를 쓴 뒤 rc 0 으로 「참조 무결성 OK」 였다. main 이 받아 까닭을 찍고 rc 1 로 끝낸다. 남은 메모리를 못 읽으면 보지 않는다.
struct TooLarge : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// 따라가지 않은 인클루드 카드.
struct NotFollowed {
    std::string file;      // 그 카드가 있던 파일
    size_t line = 0;       // 1-기반
    std::string keyword;   // 예: *INCLUDE_TRANSFORM
    std::string name;      // 카드가 가리킨 첫 이름(있으면)
    std::string path;      // 그 이름을 맨 `*INCLUDE` 처럼 찾은 경로(못 찾으면 빈 글자) — 읽지는 않는다. 쓰는 op 이 덮지 않게 견준다
};

// 맨 `*INCLUDE` 의 이름 하나가 어떻게 됐나 — 줄을 흘려 읽는 소비자(extract-parts — 2.32GB 덱 전제)가 자기 걸음에서 그 이름 줄을 만나면
// 이것을 물어 같은 규칙(주 덱 폴더 먼저 · `*INCLUDE_PATH` · `␣+` 이음 · 깊이 · 순환)으로 따라간다(2026-11-07 재검토 N3 · D1).
struct NameRef {
    enum class What { Followed, Unresolved, Cycle, DepthCut };
    std::string file;      // 그 이름이 적힌 파일(주 덱은 `read` · `readPaths` 에 준 경로 그대로)
    size_t firstLine = 0;  // 1-기반 — `␣+` 이음이면 lastLine > firstLine
    size_t lastLine = 0;
    std::string name;
    std::string path;      // 찾은 경로(Followed · Cycle · DepthCut · 열 수 없는 Unresolved) — Cycle 은 이미 읽은 파일이다
    What what = What::Followed;
};

// 찾지 못했거나 열지 못한 이름.
struct Unresolved {
    std::string file;      // 그 이름이 적힌 파일
    size_t line = 0;       // 1-기반
    std::string name;      // 적힌 그대로
    std::string why;       // "없다" · "열 수 없다"
};

// 인클루드된 파일 하나. **주 덱은 여기 없다** — 호출자가 이미 들고 있다(큰 덱에서 메모리를
// 두 배로 쓰지 않으려고).
struct File {
    std::string path;                 // 실제로 연 경로
    std::vector<std::string> lines;   // 첫 `*END` 앞까지(그 파일만 끝난다)
    size_t depth = 1;                 // 주 덱이 0, 주 덱이 직접 끌어온 파일이 1
    std::string from;                 // 끌어온 파일
    size_t fromLine = 0;              // 그 `*INCLUDE` 카드의 줄(1-기반)
    char sign = 0;                    // 끌어온 카드의 폭 부호(`+` · `-` · 없으면 0) — 중첩은 바깥의 부호를 물려받는다. `readPaths` 는 줄을 담지 않으니
                                      // 그 파일을 흘려 읽는 쪽이 키워드 줄마다 `signedKeyword` 를 거친다
    char given = 0;                   // `readScan` 이 키워드 줄마다 달아 둔 폭 부호(달지 않았으면 0)
    size_t afterLine = 0;             // `from` 에서 이 파일 이름의 **마지막** 줄(1-기반) — 펼칠 때 그 뒤에 넣는다
};

struct Closure {
    std::vector<File> files;                // LS-DYNA 가 읽는 차례(깊이 우선)
    std::vector<Unresolved> unresolved;
    std::vector<NotFollowed> notFollowed;
    std::vector<std::string> cycles;        // 다시 들어오려 한 경로 — 한 번만 읽는다
    bool depthCut = false;                  // 깊이 상한에 걸려 더 따라가지 않았다
    size_t cards = 0;                       // 따라간 맨 `*INCLUDE` 의 이름 수(주 덱 포함 전부)
    std::vector<NameRef> refs;              // 맨 `*INCLUDE` 이름마다 — 읽은 차례
    std::vector<std::string> solved;        // 번호를 `&변수` 로 적은 카드의 값 판(`mergemat::solvedCards` · `readScan` 만 담는다) — 새 번호를 정하는 쪽이
                                            // 인클루드 파일 하나처럼 더 센다. 주 덱의 카드도 든다

    // 닫힘을 **다** 읽었나. 하나라도 못 봤으면 소비자는 「단정 불가」로 다뤄야 한다.
    bool complete() const { return unresolved.empty() && notFollowed.empty() && !depthCut; }
};

// 맨 `*INCLUDE` 키워드인가 — 폭 부호를 붙여 쓴 `*INCLUDE+` · `*INCLUDE-` 도(`keywordToken` 의 결과를 준다)
bool isPlainInclude(const std::string& token);
// 맨 `*INCLUDE` 줄의 폭 부호 — `+`(LONG) · `-`(표준), 없으면 0. 띄어 쓴 꼴과 붙여 쓴 꼴이 같다
char includeSign(const std::string& line);
// 부호를 받은 파일의 키워드 줄 — 제 폭 접미사(`+` · `-` · `%`)가 없으면 이름 뒤에 부호를 단다(`*KEYWORD` 는 그대로)
std::string signedKeyword(const std::string& line, char sign);

// 이름 카드를 모은다 — `lines[i]` 부터 다음 키워드 앞까지. `␣+` 이음은 한 이름으로 붙인다.
// `$` 주석과 빈 줄은 건너뛴다. 각 이름과 그 첫 줄(0-기반)을 돌려준다.
struct NameAt { std::string name; size_t line = 0; size_t last = 0; };   // line·last 는 0-기반(`␣+` 이음이면 last > line)
std::vector<NameAt> namesFrom(const std::vector<std::string>& lines, size_t i);

// 이름 하나를 찾는다 — 로컬 디렉터리(= `mainDir`) 먼저, 못 찾고 이름에 경로가 없을 때만 `searchDirs`
// (`*INCLUDE_PATH` 디렉터리, 적힌 차례)(Vol_I 181591). 못 찾으면 빈 문자열. 파일을 **담지 않는** 흘려
// 읽는 리더(`cleanup_nodes` — 2.32GB 덱 전제)도 이 규칙만은 같이 쓴다 — 규칙이 둘이면 갈린다.
std::string resolvePath(const std::string& name, const std::string& mainDir,
                        const std::vector<std::string>& searchDirs);

// 주 덱(`mainPath` 에서 읽은 `mainLines`)의 인클루드 닫힘을 읽는다.
Closure read(const std::string& mainPath, const std::vector<std::string>& mainLines,
             size_t maxDepth = 16);
// `read` 와 같되, 폭이 주 덱과 갈려 보이는 파일은 키워드 줄마다 그 파일의 폭 부호(LONG `+` · I10 `%` · 표준 `-`)를 달아 담는다 — 파일마다 줄을 훑는 쪽이 폭을 그 파일의
//   `*KEYWORD` 에서 읽든 주 덱의 폭으로 읽든 같게 보도록. 폭의 규칙은 `fileMesh` 와 하나다(제 `*KEYWORD` 가 없으면 주 덱의 폭 · 있으면 제 폭). 줄 수는 그대로이고, 부호를 단
//   줄의 꼬리글은 떨어진다. ★훑기만 할 닫힘에 쓴다 — 펼쳐 쓸 줄은 `read` 로 담는다(부호가 산출에 실린다).
//   2026-12-26 — 예전엔 제 `*KEYWORD` 가 없는 인클루드를 표준 폭으로 훑는 자리가 op 마다 있어, LONG 주 덱의 인클루드에 든 재질 · 섹션 번호를 못 보고 새 카드에 다시 냈다(rc 0)
Closure readScan(const std::string& mainPath, const std::vector<std::string>& mainLines);
// `readScan` 이 줄 하나를 담는 꼴 — given 은 `File::given`. `*INCLUDE…` 줄에는 달지 않는다(그 부호는 끌어올 파일의 폭이다)
std::string scanLine(const std::string& line, char given);

// 같은 규칙으로 닫힘의 **차례와 경로만** 읽는다 — 주 덱과 인클루드 파일을 흘려 읽고 줄은 담지 않는다(`files[].lines` 는
// 비어 있다 — `flatten`·`readerMax` 에 넘기지 말라). 덱을 담지 않는 흘려 읽기 소비자(`cleanup_nodes` — 2.32GB 덱 전제)가
// 쓴다. 예전에는 그 소비자가 자기 재귀(8단)를 돌아 `␣+` 이음 이름을 못 읽고, **9단째 인클루드를 「읽었다」고 세면서 훑지
// 않아** 거기 요소가 쓰는 절점을 고아로 지웠다(2026-10-17 실측 — rc 0).
Closure readPaths(const std::string& mainPath, size_t maxDepth = 16);

// 닫힘을 **LS-DYNA 가 읽는 차례대로** 한 줄 벡터로 펼친다 — 각 인클루드 파일의 줄을 그 이름 줄 **바로
// 뒤에** 넣는다(중첩도 같은 규칙으로). 키워드를 훑는 소비자가 인클루드 안의 카드도 보게 하려는 것이다.
// `*INCLUDE` 카드와 이름 줄은 그대로 남긴다(줄을 지우면 소비자가 「이 덱에 인클루드가 있다」를 잃는다).
// 주 덱 줄은 전부, 인클루드 파일 줄은 그 파일의 첫 `*END` 앞까지(`read` 가 이미 그렇게 담았다).
// `included` 를 주면 끌어온 파일마다 펼친 줄의 자리와 그 `*INCLUDE` 카드를 담는다(케이스 판정 — CaseScope).
std::vector<std::string> flatten(const std::vector<std::string>& mainLines, const std::string& mainPath,
                                 const Closure& c, std::vector<IncludedLines>* included = nullptr);

// ★닫힘을 **홀로 서는 한 덱**으로 펼친다(2026-10-17 · 고쳐 쓰는 op 의 `flatten_includes: true`). `flatten` 과 달리
// 맨 `*INCLUDE` 카드(키워드 줄 + 이름 줄 · 그 사이 주석)를 **지우고** 그 자리에 끌어온 파일의 본문을 LS-DYNA 가 읽는
// 차례로 넣는다(중첩도 같다). 마지막 이름 **뒤의** 주석 줄은 다음 블록의 것이라 본문 뒤에 남긴다(2026-12-26). 인클루드 파일의 `*KEYWORD` 줄은 뺀다(폭은 주 덱이 정한다 — `readFileWithIncludes` 와 같은
// 규칙). 인클루드 파일 안의 `*END` 뒤는 이미 닫힘이 담지 않았다. 주 덱의 `*INCLUDE_PATH` 는 남긴다(가리킬 파일이 없어 무해).
// 케이스 덱(`*CASE`)의 카드에 단 `CID = n` 은 그 파일을 부분 케이스 n 에서만 읽게 한다 — 본문을 `*CASE_BEGIN_n` · `*CASE_END_n` 으로 감싼다(2026-12-26).
// 펼칠 수 없으면 false 와 까닭 — 닫힘이 불완전하다(없는 파일 · `_TRANSFORM` 등 · 깊이) · 순환이 있다 · `*INCLUDE +`·`-`
// (그 파일의 폭을 바꾼다) · 인클루드 파일 `*KEYWORD` 의 폭이 주 덱과 다르다 · `CID = n` 으로 끌어온 파일 안에 다른 `CID = m` 이 있다. 짐작해 펼치지 않는다.
// `origin` 을 주면 펼친 줄마다 어디서 왔나(파일 · 그 파일의 줄)를 같은 차례로 담는다 — 펼친 덱을 훑는 읽기 전용 검사가
// 「인클루드 파일 몇째 줄」을 말하려고 쓴다(2026-11-07 · `apply_carryover_plan` 판 2).
struct LineOrigin {
    static constexpr size_t kMain = static_cast<size_t>(-1);
    size_t file = kMain;    // `Closure::files` 의 색인 — 주 덱이면 kMain
    size_t line = 0;        // 그 파일의 줄(0-기반)
};
bool inlined(const std::vector<std::string>& mainLines, const std::string& mainPath, const Closure& c,
             std::vector<std::string>& out, std::string& why, std::vector<LineOrigin>* origin = nullptr);
// 펼친 덱(`FlatDeck`)의 줄 `at`(0-기반)이 원래 어느 파일(이름 — 주 덱이면 빈 글자) 몇째 줄(1-기반)이었나 — 거절 글이 사람이 여는 파일의
// 줄을 말하려고 쓴다(거절할 때만 부른다 — 원본을 다시 읽는다). `flat` 이 지금 펼친 줄과 다르면(앞 op 이 고쳤다) 빈 목록. 「$」 뿐인 줄은 견주지 않는다
// (부르는 쪽이 가린 줄)
std::vector<std::pair<std::string, size_t>> flatPlaces(const std::string& mainPath, const std::vector<std::string>& flat, const std::vector<size_t>& at);

// ★닫힘을 **한 폭**으로 읽을 수 있나 — `inlined` 의 폭 규칙을 덱을 담지 않는 소비자(extract-parts)도 같이 쓴다(2026-11-21).
// 예전엔 extract-parts 가 이 규칙을 거치지 않아, long 주 덱 아래 표준 폭 인클루드의 10칸 카드를 `*KEYWORD LONG=Y` 한 줄 아래에
// 그대로 실었다(rc 0 — LS-DYNA 는 그 카드를 20칸으로 읽는다).
// 파일 하나의 폭 표지 — 그 파일의 줄을 차례로 먹인다.
struct WidthMarks {
    char includeSign = 0;      // 첫 `*INCLUDE +` · `*INCLUDE -` 의 부호(없으면 0) — 끌어올 파일의 폭을 바꾼다(Vol_I 19349)
    bool hasKeyword = false;   // 제 `*KEYWORD` 카드가 있다
    int width = 8;             // 첫 `*KEYWORD` 가 정한 폭(`deckFieldWidth` 와 같은 규칙)
    void feed(const std::string& line);
private:
    bool widthSet_ = false;
};
// 한 폭으로 읽을 수 없으면 까닭(빈 글자 = 읽을 수 있다) — 어느 파일에든 `*INCLUDE +` · `-` 가 있거나, 인클루드 파일이 제 `*KEYWORD` 를
// 갖고 그 폭이 주 덱과 다르다. `files` 는 (경로, 표지)를 닫힘의 차례로.
std::string widthMixWhy(const WidthMarks& main, const std::vector<std::pair<std::string, WidthMarks>>& files);
// 같은 판정을 파일을 흘려 읽어 한다(`readPaths` 의 닫힘 — 줄을 담지 않는다). 어느 파일이든 첫 `*END` 앞까지 본다(닫힘이 걷는 줄 —
// `inlined` 는 담아 온 주 덱 줄을 끝까지 본다). 인클루드가 없으면 읽지 않는다.
std::string widthMixWhy(const std::string& mainPath, const Closure& c);

// 같은 파일인가 — 정규 경로(`weakly_canonical` — `./a.k` · 절대 경로 · 심볼릭 링크)가 같거나, 둘 다 있으면 같은 파일(하드 링크 —
// `equivalent`)이다. 빈 경로는 아무것과도 같지 않다.
bool sameFile(const std::string& a, const std::string& b);

// ★쓸 파일(`writes` — 산출 · 보고 · 번호 지도 …)이 읽는 파일(`reads` — 주 덱 · 인클루드)이나 다른 쓸 파일과 같은 첫 짝을 찾는다
// (빈 경로는 건너뛴다). 있으면 true 와 그 둘 — `read` 가 쓸 파일이면 쓸 파일끼리 겹친 것이다. 흘려 읽는 op 은 산출을 열면(잘라
// 비우면) 아직 읽지 않은 입력이 0 바이트가 되고, 다 읽은 뒤 쓰는 보고도 입력을 덮는다(2026-11-07 검토 #6 — extract-parts 의
// `output == model` 이 입력을 비우고 rc 1). 부르는 쪽은 산출을 열기 **전에** 묻고 거절한다.
bool clobberPair(const std::vector<std::string>& writes, const std::vector<std::string>& reads,
                 std::string& write, std::string& read);

// 닫힘의 인클루드 파일 가운데 그 PID 의 `*PART` 카드를 가진 첫 파일(없으면 빈 문자열) — 줄을 읽는 op 이 「대상이 인클루드
// 안에 있다 — `flatten_includes: true`」를 말하려고 쓴다(2026-10-17). `*PART` 계열 블록에서 PID·SECID 가 둘 다 양수인 줄을
// 카드 2 로 본다(리더의 `prescanPartSections` 와 같은 규칙). `read` 가 담은 줄을 본다(`readPaths` 판은 줄이 없다).
std::string partFile(const Closure& c, int pid);

// 덱 줄(mainPath — 주 덱의 자리)에서 *NODE · *ELEMENT 블록의 `&변수` · `<식>` 을 *PARAMETER 의 값(그 줄들과 인클루드)으로 제자리에 적는다. 그런 줄이 있었으면 true.
// 값을 하나로 정할 수 없는 줄은 그대로 두고 첫 줄의 까닭을 why 에 적는다(없으면 빈 글). mainPath 가 비면 인클루드를 보지 않는다. was — 바꾼 줄마다 (바꾼 글, 원래 글)
bool solveMeshCards(std::vector<std::string>& lines, const std::string& mainPath, std::string& why,
                    std::vector<std::pair<std::string, std::string>>* was = nullptr);
// solveMeshCards 가 바꾼 줄 가운데 body(쓸 덱 전문)에 그대로 남은 것을 원래 글(`&변수`)로 되돌린다. 되돌린 덱을 다시 풀어 같은 값이 나올 때만 한다(정의가 빠졌으면 값 그대로)
void restoreMeshCards(std::string& body, const std::string& mainPath, const std::vector<std::pair<std::string, std::string>>& was);

// 펼친 덱을 **주 덱 옆** 임시 파일로 쓴다 — 줄을 읽는 op 이 그 경로를 그대로 읽게 하려는 것이다(상대 경로 기준인 폴더가 같다).
// 이름은 `.<줄기>.kr_tmp_flat_<시각>_<주소>.k`(`.kr_tmp_` 표지 — 플랫폼이 산출로 올리지 않는다 · 2026-11-08) · 개행은 주 덱을 따른다. 소멸자가 지운다. 인클루드가 없으면 `active()` 가 거짓이고
// `path()` 는 주 덱 그대로다(파일을 쓰지 않는다). ⚠ `make` 를 부르기 전의 `path()` 는 비어 있다 — 부르는 쪽은
// `active()` 일 때만 경로를 바꿔 쓴다(2026-10-17 — 엔진 로더가 그 빈 경로를 열어 모든 op 이 멈춘 적이 있다).
class FlatDeck {
public:
    FlatDeck() = default;
    FlatDeck(const FlatDeck&) = delete;
    FlatDeck& operator=(const FlatDeck&) = delete;
    ~FlatDeck();
    // 주 덱을 읽어 닫힘을 펼친다. 펼칠 것이 없으면 true(활성 아님). 펼칠 수 없으면 false 와 까닭.
    bool make(const std::string& mainPath, std::string& why);
    // 펼치는 대신 *NODE · *ELEMENT 블록의 `&변수` · `<식>` 을 값으로 적은 사본을 쓴다 — 메시를 다시 쓰는 op 의 리더(tetremesh · meshfix)는 수만 읽어 그 절점 · 요소를
    // 잃었다(2026-12-28). 그런 줄이 없으면 true(활성 아님 — 흘려 읽기만 한다). 값을 정할 수 없는 칸이 있으면 false 와 까닭.
    bool makeSolvedMesh(const std::string& mainPath, std::string& why);
    void restoreInto(const std::string& outPath) const;   // 쓴 덱에 그대로 남은 줄을 원래 글로 되돌린다(`restoreMeshCards`) — 줄을 고쳐 쓰는 단독 op 이 산출을 닫은 뒤 부른다
    bool active() const { return !tmp_.empty(); }
    const std::string& path() const { return active() ? tmp_ : main_; }
    size_t files() const { return files_; }     // 펼쳐 넣은 인클루드 파일 수
private:
    bool write(const std::vector<std::string>& lines, const std::string& what, std::string& why);   // 임시 덱 — what 은 까닭의 글에 쓴다
    std::string main_, tmp_;
    size_t files_ = 0;
    std::vector<std::pair<std::string, std::string>> was_;
};

// 닫힘의 인클루드 파일마다 주 덱과 **같은 리더**(`KFileReader`)로 센 최대값 — 노드·요소·파트(·파트의 SECID)·재질.
// 번호 발행자가 「쪼갠 덱 = 쪼개지 않은 덱」이 되게 쓴다(주 덱은 부르는 쪽이 이미 같은 리더로 셌다).
// 노드·요소 번호를 단정할 수 없는 파일은 `unsure` 에 사람이 읽을 문장으로 적는다 —
//   · 그 파일 `*KEYWORD` 의 폭이 주 덱과 다르다(리더는 파일마다 자기 `*KEYWORD` 를 본다. LS-DYNA 는 폭을 실행줄·
//     주 덱 `*KEYWORD` 로 전체에 정하고 `*INCLUDE ±`·키워드 접미사로만 바꾼다 — Vol_I 19343-19353. 인클루드 자신의
//     `*KEYWORD` 옵션이 먹는지는 매뉴얼에 없다. 실사용 88장에서 갈린 덱 0)
//     — `*INCLUDE ±` 로 끌어온 파일은 부호가 폭을 정하므로 단정한다(2026-12-23)
//   · 리더가 그 파일을 읽지 못했다
struct ReaderMax {
    int node = 0, elem = 0, part = 0, partSection = 0, material = 0;
    std::vector<std::string> unsure;
    // 인클루드 파일 안에 요소가 있는 PID → 그 첫 파일(2026-10-17) — 고쳐 쓰는 op 이 「대상이 인클루드 안에만 있다」를 알아보게
    std::map<int, std::string> elemPidFile;
};

// ★펼치지 않은 인클루드의 절점 자리(2026-12-19 · 12차 RD · 사용자 결정 B1 (가)) — readerMax 가 파일마다 같은 리더로 읽은 메시에서 `*NODE` 를
//   모은다. 주 덱 요소의 절점이 인클루드에만 있을 때 새 절점 op(split · refine · 차수 올림)이 그 자리로 셈하게 한다 — 쓰기는 주 덱 그대로다.
//   폭이 주 덱과 다른 파일(`*INCLUDE ±` 는 부호가 폭을 정하므로 읽는다) · 메시로 못 읽은 파일의 절점은 믿지 않는다(skipped — 번호 커서의 「단정 못 함」 과 같은
//   까닭 · 결정 B2 (가) 「폭이 주 덱과 달라 읽지 않는다」). 같은 번호가 인클루드 둘에 있으면 첫 정의를 두고 겹침에 적는다(결정 B4 (가))
struct IncludeNodes {
    struct P { double x = 0, y = 0, z = 0; uint32_t file = 0; int8_t tc = 0, rc = 0; };   // file — Closure::files 색인 · tc · rc — *NODE 의 구속 코드(0-7)
    std::unordered_map<int, P> pos;
    std::unordered_map<int, uint32_t> dupFile;                  // 인클루드 둘에 겹친 번호 → 둘째 파일 색인(첫째는 pos 의 file)
    std::vector<std::pair<std::string, std::string>> skipped;   // 절점을 쓰지 않은 파일과 까닭
};
// 인클루드 파일 하나를 주 덱과 같은 리더로 읽은 메시(readerMax 가 파일마다 읽는 그 길 — 못 읽으면 던진다). width 를 주면 읽은 칸 폭을 담는다
Mesh fileMesh(const std::vector<std::string>& mainLines, const File& f, int* width = nullptr);
// nodes 를 주면 같은 걸음에서 절점 자리도 모은다(ModelAssembler — 펼치지 않은 닫힘일 때만)
ReaderMax readerMax(const std::vector<std::string>& mainLines, const Closure& c, IncludeNodes* nodes = nullptr);

// 주 덱(mainPath)만 읽는 op(단독 squeeze · shellmap · cclip · cnrb2solid · contact)이 절점 ids 가운데 닫힘의 인클루드에 정의된 것을 센다 — 수 · 첫 번호 ·
//   그 파일(B3 · 검토 결정 Q3 · Q4 — 「옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다」 · 「절점 N 이 주 덱과 인클루드 「f」 에 둘 다 정의돼 있다」 글에
//   쓴다). ids 가 비거나 인클루드가 없으면 n 0
//   gaps — 닫힘에서 못 읽은 자리의 까닭 글(unreadText — 못 찾은 이름 · 따라가지 않은 변형 · 폭이 다른 파일 · 깊이 상한). 없으면 빈 글
//   hits · hitFiles — ids 가운데 인클루드에 정의된 번호(ids 차례)와 그 파일 · 부르는 쪽이 주 덱에도 있는 번호(겹침)와 인클루드에만 있는 번호를 가른다
struct IncludeHit { size_t n = 0; int first = 0; std::string file; std::string gaps; std::vector<int> hits; std::vector<std::string> hitFiles; };
IncludeHit nodesInIncludes(const std::string& mainPath, const std::vector<int>& ids);
// 닫힘에서 못 읽은 자리(B2) — 「인클루드 「x」 를 찾지 못했다 · `*INCLUDE_TRANSFORM` 「y」 는 따라가지 않는다 · 「z」 는 <까닭> · 인클루드 깊이 상한에
//   걸려 더 따라가지 않았다」 를 넷까지 「 · 」 로 잇고 넘치면 「외 N 곳」(ModelAssembler 의 「정의되지 않은 절점」 글 · 단독 squeeze 가 같이 쓴다). 없으면 빈 글
std::string unreadText(const Closure& c, const IncludeNodes* nodes);
// ★주 덱만 읽는 op 이 지나친 인클루드를 말하는 글(2026-12-26 · 미룬 결함 [85]) — 「<덱>」 — <까닭들>. <tail>. 없으면 빈 글. 못 찾은 이름 · 따라가지 않는
//   변형(`*INCLUDE_TRANSFORM` …) · 깊이 상한은 늘 말하고, `cards` 를 주면 찾은 맨 `*INCLUDE` 파일도 그 카드(같거나 `_` 로 이은 키워드)가 있을 때 말한다.
//   예전엔 메시를 읽는 op · 제어 카드를 고치는 op 이 그 인클루드를 말없이 지나쳤다(rc 0). 흘려 읽는다
std::string unreadWarning(const std::string& mainPath, const std::string& tail, const std::vector<std::string>& cards = {});
// 메시를 주 덱에서만 읽는 op(map · shellmap · unfold · strain · prestress · linkage-fit · extract-surface · squeeze · neutralaxis · replace 의 상세 메시 …)
std::string unreadMeshWarning(const std::string& mainPath);
// 주 덱의 카드만 보고 넣거나 고치는 op(database · stabilize · optimize · implicit · modal · relax) — cards 는 그 op 이 보는 카드
std::string unreadCardWarning(const std::string& mainPath, const std::vector<std::string>& cards);
// 주 덱만 읽고 쓰는 단독 op(squeeze · shellmap · cclip · tetremesh)의 인클루드 절점 관문 — 대상 요소의 절점 가운데 주 덱에 있는 것(present)과
//   없는 것(missing)을 닫힘에 묻는다. 주 덱과 인클루드에 겹치면 B4 글(검토 결정 Q4), 인클루드에만 있으면 B3 글 「<op>: 옮길 절점 N 개가 인클루드
//   「f」 안에 정의돼 있다(첫째 절점 n) — 주 덱만 고쳐 쓰므로 옮기지 못한다 · <tail> — 출력 파일을 쓰지 않았습니다」(Q3 · C2)를 돌려준다. 걸리지
//   않으면 빈 글. rest 를 주면 닫힘의 까닭 글(gaps)을 담는다 — 인클루드에도 없는 missing 은 부르는 쪽이 B2 글로 다룬다(단독 squeeze)
//   why 를 주면 인클루드에만 있는 절점의 글이 「<op>: 절점 N 개가 인클루드 「f」 안에 정의돼 있다(첫째 절점 n) — <why> · <tail> …」 이 된다 — 절점을
//   옮기지 않는 op(tetremesh — 「… 그 절점을 싣지 못한다」 · 12-20 사용자 결정 RD 물음)
std::string mainOnlyNodesRefusal(const std::string& op, const std::string& mainPath, const std::set<int>& present,
                                 const std::set<int>& missing, const std::string& tail, IncludeHit* rest = nullptr,
                                 const std::string& why = std::string());

}  // namespace include_closure
}  // namespace KooRemapper
