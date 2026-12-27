// 초기응력의 이력(prestress.manifest/1) — 재료 카드 · 메시의 지문, 정식마다의 적분점 수, 실행 덱이 이력과 맞는지의 검사
#pragma once

#include "core/Mesh.h"
#include "util/StrictJson.h"

#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace prestress {

// 왜 한 곳에 두나 (2026-12-27). 쓰는 쪽(pressmap)과 막는 쪽(prestressgate)이 지문을 따로 재면 멀쩡한 덱을 낡았다고 막거나 낡은 덱을 지나 보낸다.
// 계약은 HWAXPortal docs/press-fit/contract.md §5 · §6.

using Lines = std::vector<std::string>;

// 덱 하나 — 주 덱과 인클루드의 줄(첫 *END 앞까지). name 은 보고에 적을 파일 이름
struct DeckView {
    struct File { std::string name; Lines lines; };
    std::vector<File> files;
    int fw = 8;                       // 주 덱의 정수 칸 폭 — 인클루드도 이 폭으로 읽는다
    std::vector<std::string> unread;  // 읽지 못한 인클루드
};
DeckView openDeck(const std::string& path);   // 열 수 없으면 std::runtime_error

// 재료 카드의 지문 — 키워드(대문자)와 데이터 줄에서 주석 줄 · 빈 줄 · 카드 뒤의 글(`$` · 80 칸 뒤) · 빈칸을 모두 빼고 줄바꿈으로 이은 글의 SHA-256. 카드가 없으면 빈 글
std::string materialSha(const DeckView& d, int mid);
// 카드 줄들의 지문 — 주석 줄 · 빈 줄 · 카드 뒤의 글은 빼고 칸은 그대로 둔다
std::string cardSha(const Lines& lines, int fw);

// 요소의 연결(카드 차례)과 그 절점 좌표(1e-6 mm 로 반올림)의 지문 — 요소 · 절점은 번호 차례
struct MeshPrint { std::string sha; size_t elements = 0, nodes = 0; };
MeshPrint meshPrint(const Mesh& mesh, const std::set<int>& eids);

// *CONTROL_SOLID 의 ESORT(없으면 0)
int solidSort(const DeckView& d);
// 솔리드 요소 하나의 적분점 수(Vol_I *SECTION_SOLID ELFORM · *CONTROL_SOLID ESORT · *INITIAL_STRESS_SOLID NINT). 모르면 0
int solidPoints(const Mesh& mesh, const Element& e, int esort);

struct StressCard { int eid = 0, nint = 0; std::string file; size_t line = 0; };   // line — 1 부터
// *INITIAL_STRESS_SOLID 의 요소마다 한 장. 세트로 적었거나 길이가 맞지 않는 블록은 unread 에 자리를 적는다
std::vector<StressCard> stressCards(const DeckView& d, std::vector<std::string>* unread = nullptr);
// 기준 형상 줄이 있는 절점
std::set<int> referenceNodes(const DeckView& d);

struct Finding { std::string code; size_t count = 0; std::string detail; };
struct Verdict {
    std::vector<Finding> blocks;           // 하나라도 있으면 막는다
    std::vector<std::string> warnings;
    size_t stressElements = 0, refgeomElements = 0;   // 이력의 파트에서 센 수
};
// 이력과 덱을 견준다. setinstallSha — 지금 설치 정보의 setinstall.json 지문(빈 글이면 견주지 않는다)
Verdict check(const DeckView& d, const Mesh& mesh, const json::Value& manifest, const std::string& setinstallSha);

// 설치 정보 묶음 — zip 이나 풀린 폴더
struct Bundle { std::map<std::string, std::string> files; std::string jsonSha; json::Value root; };
bool openBundle(const std::string& path, Bundle& b, std::string& why);   // schema 와 setinstall.json 만 본다

// 실수 하나를 칸 안에 가장 가깝게 — 앞에 한 칸을 비운다(왼쪽 칸과 붙지 않게)
std::string field(double v, int width);
std::string readBytes(const std::string& path);   // 못 열면 std::runtime_error

}  // namespace prestress
}  // namespace KooRemapper
