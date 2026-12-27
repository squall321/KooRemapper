// 누른 뒤 이완하는 세 명령(relaxbundle · relaxjudge · statetransfer)이 함께 쓰는 설정 읽기 · JSON 쓰기 · 이력(prestress.manifest/1) · 초기응력 카드 걸음
#pragma once

#include "util/StagedWrite.h"
#include "util/StrictJson.h"

#include <array>
#include <cstddef>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
class ConsoleOutput;
class Mesh;
namespace relaxkit {

// 끝 코드 — 누름 · 이완 기능(pressmap · prestressgate · 이 셋)만 쓴다. 다른 명령은 0 · 1 그대로다
enum Exit { kOk = 0, kBadInput = 1, kInternal = 2, kMissing = 3, kRefused = 4, kSelfCheck = 5 };

// 멈출 까닭과 끝 코드 — 명령의 몸이 던지고 `run` 이 [ERROR] 줄과 코드로 바꾼다
struct Stop {
    int code;
    std::vector<std::string> why;
    Stop(int c, std::string w) : code(c), why{std::move(w)} {}
    Stop(int c, std::vector<std::string> w) : code(c), why(std::move(w)) {}
};

using Json = json::Value;
Json jNull();
Json jBool(bool b);
Json jInt(long long i);
Json jReal(double d);                 // 수가 아니면 null
Json jText(const std::string& s);
Json jList(const std::vector<int>& v);
Json jArray();
Json jObject();
void put(Json& obj, const std::string& key, Json v);          // 있으면 바꾸고 없으면 끝에 더한다
std::string dump(const Json& v);                              // 두 칸 들여쓰기 · 끝 줄바꿈. 같은 값이면 같은 바이트다
double number(const Json* v, double none);                    // Int · Real 이면 그 값, 아니면 none
const Json* first(const Json* obj, std::initializer_list<const char*> keys);   // 그 이름들 가운데 있는 첫 칸(null 은 없는 것으로)

// 설정 파일 — 이름 · 목록 · 겹친 표만 있는 YAML(플랫폼이 내는 꼴과 손으로 쓴 `{a: 1}` · `[1, 2]`). 잎은 글자(String)다
struct Conf {
    std::string path;
    Json root;
    void load(const std::string& tag, const std::string& file);                     // 못 읽으면 Stop(1)
    void only(const std::string& where, std::initializer_list<const char*> keys) const;   // where("" = 맨 위)의 모르는 키는 Stop(1) — 비슷한 키를 댄다
    const Json* at(const std::string& dotted) const;                                // "neighbors.rings"
    std::string text(const std::string& dotted, const std::string& none = "") const;
    std::string file(const std::string& dotted) const;                              // 설정 파일의 폴더에서 푼 경로(없으면 빈 글자)
    double real(const std::string& dotted, double none) const;
    int integer(const std::string& dotted, int none) const;
    bool flag(const std::string& dotted, bool none) const;
    std::vector<double> reals(const std::string& dotted) const;                      // 겹친 목록은 편다
    std::set<int> ids(const std::string& dotted) const;                              // N · N-M · [N, …]
    std::string tag;
};

// 이력(prestress.manifest/1 — docs 의 계약 §5). 칸 이름은 계약을 따르고, 모르는 칸은 그대로 지킨다
struct Manifest {
    std::string path;
    Json root;
    bool given = false;
    void load(const std::string& tag, const std::string& file);                      // 빈 경로면 아무것도 하지 않는다. 다른 꼴이면 Stop(1)
    const Json* part(int pid) const;
    std::string state() const;
    // 이 명령이 한 일을 적는다 — made_by · 읽은 파일{구실, 경로} · 상태(빈 글자면 그대로). 앞 단계의 inputs 는 지우지 않는다 — 관문이 설치 정보의 지문을 거기서 찾는다
    void stamp(const std::string& op, const std::string& newState, const std::vector<std::pair<std::string, std::string>>& inputs);
};
// 이력의 새 이름 — `x.prestress.json` 을 `<out 의 줄기>.prestress.json` 으로
std::string manifestName(const std::string& outPath);

Json fileMark(const std::string& path);                                              // {name, sha256}
Json roleMark(const std::string& role, const std::string& path);                     // {role, name, sha256}
std::string shaOfFile(const std::string& path);
std::string versionText();                                                           // "KooRemapper x.y.z"

// 메시 지문 — 요소 번호 차례의 「E eid n1 … n8」(카드의 절점 차례)과 절점 번호 차례의 「N nid x y z」(1e-6 단위로 반올림한 정수)의 SHA-256.
// ★pressmap · prestressgate 가 재는 셈(parser/Prestress.h 의 meshPrint)과 같은 글이어야 한다 — 다르면 관문이 멀쩡한 덱을 막는다
Json meshPrint(const Mesh& mesh, const std::set<int>& eids);

// 솔리드 초기응력 카드 한 벌(*INITIAL_STRESS_SOLID) — data 는 Card 1 뒤의 줄. 줄 수는 Card 1 이 정한다(Vol_I 28-104)
struct StressCard {
    int eid = 0, nint = 0, nhisv = 0, large = 0, iveflg = 0, nthint = 0, nthhsv = 0, width = 10;
    size_t card = 0;
    std::vector<size_t> data;
    int history() const { return nhisv - (iveflg == 1 ? 1 : iveflg == 2 ? 2 : 0); }   // 끝의 부피 · 에너지를 뺀 이력 변수의 수
};
struct StressBlock { size_t kw = 0, end = 0; std::vector<StressCard> cards; };         // end — 다음 키워드 줄
// 못 읽는 블록이 있으면 Stop(refuse) — 어느 줄인지 댄다. `_SET` 꼴은 sets 에 줄 번호만 담는다
std::vector<StressBlock> stressBlocks(const std::vector<std::string>& lines, int deckFw, const std::string& what, std::vector<size_t>* sets = nullptr);
// 적분점마다의 값 여섯(σxx σyy σzz σxy σyz σzx). 못 읽는 칸이 있으면 false
bool stressOf(const std::vector<std::string>& lines, const StressCard& c, std::vector<std::array<double, 6>>& out);
// 응력 여섯 칸을 새 값으로 바꾼 줄(주석 없이 Card 1 부터). 나머지 칸의 글자는 그대로다
std::vector<std::string> withStress(const std::vector<std::string>& lines, const StressCard& c, const std::vector<std::array<double, 6>>& s);

// 부피 요소의 부피 — 카드의 절점 차례 그대로(겹쳐 쓴 쐐기 · 사면체도). 절점이 넷 · 열이면 사면체로 본다
double cellVolume(const std::vector<std::array<double, 3>>& corners);

std::set<int> rigidMids(const std::vector<std::string>& lines);                        // *MAT_RIGID(020 · _TITLE …)의 재질 번호
std::vector<std::string> readLines(const std::string& path);                          // CR · BOM 을 뗀다
std::string e16(double v);                                                            // %16.9E

// 명령 하나를 돌린다 — Stop 을 [ERROR] 줄과 끝 코드로 바꾸고, 그 밖의 예외는 2 다
int run(const std::string& tag, ConsoleOutput& console, int (*body)(const std::string&, ConsoleOutput&), const std::string& yaml);
void say(ConsoleOutput& console, const std::vector<staged_write::Note>& notes, const std::string& tag);

}  // namespace relaxkit
}  // namespace KooRemapper
