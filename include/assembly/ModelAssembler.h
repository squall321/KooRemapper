#pragma once

#include "validation/ReferenceIntegrity.h"

#include "parser/DeckNewline.h"
#include "parser/IncludeClosure.h"
#include "parser/OutputGuard.h"
#include "parser/FragmentMap.h"
#include "parser/CarryoverPlan.h"
#include "assembly/CarryoverContacts.h"
#include "parser/DeckVariants.h"   // deck_variants — 변수 정의 · 고침 · 결과(2026-12-19)
#include "parser/ElementCardLayout.h"   // ElemFamily — 요소 카드 걸음 공개 창구(forEachElementCard)
#include "parser/PartCards.h"           // Uses — 파트들이 쓰는 섹션 · 재질 · 모래시계 번호
#include "parser/IdRefs.h"               // ElemFamily — strip 이 지운 요소를 족마다 모은다
#include "parser/NewNodeRefs.h"         // 새 절점의 부모 절점 규칙(K23)
#include "assembly/RefineSegments.h"   // 쪼갠 요소의 면을 적은 세그먼트를 자식 면으로(2026-12-23)
#include "assembly/AssemblyConfig.h"
#include "core/Mesh.h"
#include "core/Vector3D.h"
#include "core/ShellElement.h"
#include "analysis/ElementAnalyzer.h"
#include "analysis/StressTensor.h"
#include "analysis/MaterialModel.h"
#include <vector>
#include <set>
#include <map>
#include <array>
#include <functional>
#include <memory>
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

namespace foamref { struct Snapshot; }

class ModelAssembler {
public:
    ModelAssembler() : maxNodeId_(0), maxElementId_(0),
                       maxPartId_(0), maxSectionId_(0), maxMaterialId_(0), maxSetId_(0),
                       replacedParts_(0), squeezedParts_(0), restackedParts_(0), bentParts_(0), indentedParts_(0), formStrainParts_(0),
                       tet10ConvertedCount_(0), hex20ConvertedCount_(0),
                       quad8ConvertedCount_(0), tria6ConvertedCount_(0),
                       tet10Elform_(17),
                       warpageParts_(0),
                       dynamicRelaxation_(false), dynainEmbed_(false),
                       warnedExtrapolation_(false), deflSign_(1.0) {}

    // 리더가 요소를 잃은 덱(DF-14)은 거짓 · errorMessage_. ownEidCheck — 겹친 요소 번호를 부르는 쪽이 제 글로 거절한다(이월 적용의 `eid_collision`)
    //   stripFirst — 맨 앞 처리가 strip 이라 그 판정을 부르는 쪽이 strip 뒤에 한다(readerLossRefused)
    bool loadBaseModel(const std::string& filename, bool ownEidCheck = false, bool stripFirst = false);
    // 지금 메시가 리더가 잃은 요소를 안고 있나 — 참이면 errorMessage_. what 은 글머리(「입력 덱의」 · 「strip 뒤에 남은 덱의」)
    bool readerLossRefused(const std::string& what);
    // ★`flatten_includes: true`(2026-10-17 · 사용자 결정) — 두 로더가 인클루드 닫힘을 **홀로 서는 한 덱**으로 펼쳐 읽는다
    //   (`include_closure::inlined`). 고친 덱도 한 파일로 나간다. 로드 **전에** 정한다.
    void setFlattenIncludes(bool on) { flattenIncludes_ = on; }
    bool flattenIncludes() const { return flattenIncludes_; }
    // ★대상 파트의 요소가 **인클루드 안에만** 있으면 멈춘다(flatten 이 꺼졌을 때) — 고쳐 쓰는 op 은 주 덱만 고친다.
    //   예전에는 rc 0 으로 아무것도 안 바꾼 덱을 내거나(convert·refine·elform·load·boundary·rbe) 「not found」만 말했다.
    //   `pids` 가 비었거나 양수가 없으면 「모든 파트」 — 주 덱에 요소가 없으면 멈추고, 있으면 요소를 파트째 고치는 op 은 인클루드에만 있는 파트가
    //   있을 때 멈추고(includeOnlyPartsRefused · 2026-12-23) 그 밖의 op 은 그 파트를 [WARN] 으로 말한다.
    //   false 면 errorMessage_ 에 까닭과 `flatten_includes: true` 안내가 있다.
    //   먼저 partsPresent 로 없는 번호를 거른다
    bool targetsReachable(const std::vector<int>& pids, const std::string& opName);
    // ★대상 파트(비면 모든 파트)의 요소가 주 덱과 인클루드에 **나뉘어** 있으면 errorMessage_ 와 참(flatten 이 꺼졌을 때 · 2026-12-23)
    bool splitPartRefused(const std::vector<int>& pids, const std::string& opName);
    // ★요소가 인클루드에만 있는 파트가 있으면 errorMessage_ 와 참(flatten 이 꺼졌을 때) — 파트를 적지 않은 단계가 요소를 파트째 고칠 때(2026-12-23 · 사용자 결정)
    //   byPart — 파트를 적는 길도 말한다(파트를 고르면 할 일이 없는 disconnect czm · mefem 은 펼치는 길만)
    bool includeOnlyPartsRefused(const std::string& opName, bool byPart = true);
    // ★고른 파트 번호가 **이 단계 시점의 덱**에 다 있나(2026-12-22 · 사용자 결정 「없는 파트 번호 — 모두 멈춘다」) — 하나라도 없으면 errorMessage_ 에 그
    //   번호를 적고 거짓. 있다 = 남은 요소가 있다(주 덱 · 앞 단계가 더한 것 · 인클루드) 또는 *PART 카드가 있다(보 · 스프링만 있는 파트 — 이 리더가
    //   그 요소를 안 담는다). 앞 단계가 요소를 모두 지운 파트는 카드가 남아도 없는 파트다. 번호를 매개변수(`&이름`)로 적은
    //   *PART(iga 가 내는 파일 등)는 *PARAMETER 의 값으로 푼다. 예전엔 단계마다 달라 tet10 · refine · split · fillet · wrap ·
    //   load · contact … 은 없는 번호로 rc 0(아무것도 안 했거나 없는 파트를 가리키는 카드), bend · warpage · merge 는 섞인 없는 번호를 말없이 건너뛰었다
    //   refOnly — 요소를 읽지 않고 번호만 카드에 적는 op(contact)이다. 덱을 다 못 읽었으면(없는 인클루드 · _TRANSFORM · 값을 못 읽은 매개변수) 그 번호가 거기
    //   있을 수 있어 멈추지 않고 [WARN] 한 줄을 남긴다
    bool partsPresent(const std::vector<int>& pids, const std::string& opName, bool refOnly = false);
    // 같은 규칙을 단독 명령에서 — 조립기를 거치지 않는 squeeze · contact · optimize · tetremesh · ale · merge · map 이 쓴다. 없는 번호(0 이하 포함)가 있으면 멈출
    //   까닭 글, 다 있으면 빈 글. mesh 는 그 명령이 이미 읽은 메시(없으면 필요할 때만 읽는다)
    // 파트의 재질 값(E · nu · SIGY) — 같은 실행의 앞 단계가 더한 블록(added) · 주 덱 · 인클루드의 *PART 와 *MAT 에서 이 차례로 찾는다. 값은 리더가 읽는 다섯
    //   종류와, elasticCard 면 카드 1 의 E · PR 자리가 *MAT_ELASTIC 과 같은 003 · 017 까지다(E · nu 만 · SIGY 는 싣지 않는다). 못 찾은 파트는 돌려주는
    //   표에 없고 why 에 까닭이 있다(2026-12-23). uncounted 를 주면 정의는 있고 우리가 응력을 세지 않는 종류(고무 · 폼 · NULL · 접착 … · *PART_COMPOSITE)의
    //   파트는 why 대신 거기에 「MID n(키워드)」 로 담는다(2026-12-24)
    static std::map<int, MaterialData> partMaterialsIn(const std::vector<std::string>& mainLines, const include_closure::Closure& incl,
                                                       const std::vector<std::string>& added, const std::set<int>& pids, std::map<int, std::string>& why,
                                                       bool elasticCard = true, std::map<int, std::string>* uncounted = nullptr);
    // 같은 것을 덱 파일에서 — 조립기를 거치지 않는 단독 squeeze · prestress 가 쓴다. anyMat — 덱에도 인클루드에도 *MAT 가 하나라도 있나(못 읽은 인클루드가
    //   있으면 있다고 본다)
    static std::map<int, MaterialData> partMaterialsOf(const std::string& deckFile, const std::set<int>& pids, std::map<int, std::string>& why, bool& anyMat,
                                                       std::map<int, std::string>* uncounted = nullptr);
    // why(위)를 op 의 오류 글로 — 「<op>: 초기 응력을 셀 재질을 찾지 못했다 — …」. how — E · nu 를 주는 길(비면 맨 위 `material:`)
    static std::string noMaterialText(const std::string& opName, const std::map<int, std::string>& why, const std::string& how = "");
    // 준 E · nu 로 응력을 셀 수 없으면 그 까닭 글 — 둘 다 0(안 적음)이거나 쓸 수 있으면 빈 글. from — 그 값을 준 자리. 예전엔 nu 가 범위 밖이면 함께 준 E 까지
    //   말없이 버리고 덱의 재질로 셌다(2026-12-26)
    static std::string givenMaterialRefusal(const std::string& opName, double E, double nu, const std::string& from = "맨 위 `material:`");
    // 응력을 셀 수 없는 PR(-1 < nu < 0.5 밖 — `MaterialData::hooke`)의 파트를 mats 에서 빼고 why 에 까닭을 적는다 — 0.5 는 0 으로 나눠 inf 를, 그보다 크면 부호가 뒤집힌
    //   응력을 썼다(2026-12-26). squeeze · bend · indent · replace · prestress 가 같은 범위다(2026-12-26 — 예전엔 앞의 셋만 음수 PR 을 받았다)
    static void dropBadPoisson(std::map<int, MaterialData>& mats, std::map<int, std::string>& why);
    static std::string missingPartsWhy(const std::string& opName, const std::vector<int>& pids, const std::string& modelPath, const Mesh* mesh,
                                       bool refOnly = false);
    // 수로 적은 *PART 만 읽는 merge 가 그 파트의 MID 를 못 읽은 까닭이 매개변수면 그 글 — 번호 · MID 를 `&변수` 로 적었거나 그 번호를 풀지 못했다. 아니면 빈 글(2026-12-28)
    static std::string partVariableWhy(std::vector<std::string> lines, const std::vector<std::string>& params, int pid);
    // ★한 실행의 잇기(사용자 결정 F2-2 · 2026-12-05) — assemble 실행기가 처리 하나가 끝날 때마다 부른다. 그 처리가 더한 요소(솔리드 · 셸)와 차수를
    //   바꾼 주 덱 요소에 처리 이름을 단다 — 뒤 처리가 그 요소를 읽지 못하면 chainRefused 가 그 이름으로 거절한다
    //   settleNodes — 옮긴 주 덱 절점의 자리를 baseMesh_ 에도 적는다(뒤 처리가 메시로 자리를 읽어도 두 걸음과 같다 · 2026-12-23). deck_variants 는 baseMesh_
    //   를 옮기기 전 기준으로 쓰므로 끈다
    void noteOpFinished(const std::string& label, bool settleNodes = true);
    // assemble 실행기가 처리마다 앞에서 부른다 — no 는 「Operation n/N」 의 그 번호. 앞 처리들이 지운 요소에 지운 단계를 적어 둔다(아래 resultsOnRemovedElements
    //   의 글이 쓴다 · 처리가 하나면 하는 일이 없다)
    void beginStep(int no, const std::string& label);
    // ★지금 끝난 처리(opName)가 지운 요소에 앞 처리의 초기 응력이 있으면 errorMessage_ · true(rc 1 — 2026-12-23). 두 걸음이면 뒤 걸음이 그 응력 카드를
    //   보고 멈추는데 한 번에 돌리면 결과가 덱 줄이 아니라 accumulatedResults_ 에 있어 없는 요소를 가리키는 dynain 을 냈다. 응력을 자식에게 나눠 주지는 않는다.
    //   앞 처리가 이미 지운 요소에 이 처리가 응력을 낸 것(formstrain)도 같다 — 글은 지운 단계를 댄다
    //   warnOnly — 그 처리가 pid_refs: warn(restack · merge)이면 두 걸음과 같게 [WARN] 만 내고 false
    bool resultsOnRemovedElements(const std::string& opName, bool warnOnly);
    // 단독 op 이 쓰기 전에 제 이름을 단다 — 옮기는 op 관문(B3 · includeMovesRefused)이 noteOpFinished 가 이름 붙이지 않은 옮김을 이 이름으로 말한다
    void setOpLabel(const std::string& label) { opLabel_ = label; }
    // flatten_includes 키가 없는 단독 op(stackwrap) — B3 · B2 글 꼬리를 「닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)」 로(12차 RD C3)
    void setNoFlattenKey(bool v) { noFlattenKey_ = v; }
    // ★변형 요소 물려주기(2026-12-04 · 사용자 결정 「변형 요소 물려주기 규칙」) — op 마다 물려줄 뜻이 정해진 변형은 자식이 부모의 키워드 ·
    //   덧카드를 그대로(쪼갠 자식) 받거나 카드 꼴을 맞게 바꾼다(차수를 바꾸는 convert · elform). 뜻이 정해지지 않은 변형만 거절한다.
    //   InheritOp 마다 그 요소를 물려줄 수 있나 — 못 하면 까닭(빈 글자면 된다)
    enum class InheritOp { Refine, Split, Fillet, Convert, ElformUp, ElformDown };
    std::string inheritBlock(int eid, InheritOp op, const std::string& convertTo = std::string()) const;
    // 대상 파트(빈 목록이면 모든 파트)의 변형 요소 가운데 그 op 이 물려줄 수 없는 것이 있으면 errorMessage_ · true(거절 · rc 1)
    bool variantInheritRefused(const std::vector<int>& pids, const std::string& opName, InheritOp op, const std::string& convertTo = std::string());
    // 부모(eids)가 모두 같은 변형(키워드 · 칸 폭 · 덧카드)인가 — 0: 변형 없음 · 양수: 물려줄 대표 부모 EID · -1: 물려줄 수 없다(why)
    //   (restack · merge 의 「부모가 모두 같은 키워드 · 덧카드일 때만 물려준다」 · 2026-12-04)
    int uniformVariantParent(const std::vector<int>& eids, bool hexChildren, std::string& why) const;
    // 쪼갠 자식(addedElements_ · addedShellElements_ 의 EID) → 부모(변형 요소 · baseMesh_ EID) — 쓰기가 부모의 키워드 · 덧카드째 쓴다
    std::unordered_map<int, int> addedVariantFrom_;
    // 자식의 키워드가 부모와 다를 때 그 자식 → 변형 키워드 차례(Mesh::variantKeywords) — fillet 이 변환 옵션 육면체(`_H8TOH20` …)를 나눈 사면체
    //   자식은 `_TET4TOTET10`(2026-12-04 · δ6a 설계 「권고대로 모두」)
    std::unordered_map<int, int> addedVariantKw_;
    // ★맨 셸 덧카드(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _OFFSET · _DOF · 변환 옵션과 그 조합 — 맨 셸 갈래가 읽고 변형 표에 없다 · 2026-12-04 F2) —
    //   요소 EID → 덱의 그 카드(블록 키워드 · 칸 폭 · Card 1 뒤 줄들). refine 이 쪼갠 자식에 물려줄 때 쓴다(shellOptSourceOf 가 처음 부를 때 짓는다)
    struct ShellOptSrc {
        std::string keyword;          // 블록 키워드(대문자 · 접미사 뗌)
        int fw = 8;                   // 블록의 정수 칸 폭
        std::vector<size_t> rest;     // Card 1 뒤 줄(rawLines_ 자리) — 두께(Card 2 · 3) · OFFSET(Card 4) · DOF(Card 5)
        bool thick = false;           // THICKNESS · BETA · MCID — Card 2 가 두께
        bool midside = false;         // Card 1 에 N5-N8 — Card 3(THIC5-8)이 있다
        bool conversion = false;      // 변환 옵션(`_SHL4_TO_SHL8`)이 붙은 블록 — 덧카드가 없어도 담는다(2026-12-26)
        size_t line = 0;              // Card 1 줄(rawLines_ 자리)과 그 글 — 뒤 op 이 rawLines_ 에 줄을 끼우거나 지우면(PIDREF 이관 · matdb …)
        std::string card1;            //   자리가 밀린다 — 찾을 때 글이 다르면 표를 다시 짓는다(δ8a M8 · 2026-12-05)
    };
    std::unordered_map<int, ShellOptSrc> shellOptSrc_;
    bool shellOptBuilt_ = false;
    const ShellOptSrc* shellOptSourceOf(int eid);
    // refine 의 셸 자식 → (부모 EID · 자식 코너의 두께 THIC1-4 — 부모의 두께 칸을 자식 코너 자리에서 보간)
    //   noConversion — 1차 ELFORM 을 받아 변환 옵션을 뗀 것(키워드의 나머지 · 덧카드는 부모의 것 그대로)
    struct ShellOptChild { int parent = 0; std::array<double, 4> thic{}; bool noConversion = false; };
    std::unordered_map<int, ShellOptChild> addedShellOptFrom_;
    // fillet 의 야코비안 고침이 쪼개지 않고 둔 옵션 변형 요소(D17) — 비지 않으면 applyFillet 이 거절한다
    std::vector<int> jacobianVariantSkipped_;
    bool refuseJacobianVariants();
    // ★앞 op 이 더한 요소를 뒤 op 이 쪼개 바꿨다 — 그 자리(addedElements_ 차례)를 벡터에서 지우고 그 요소의 곁 표(변형 출처 · 자식 키워드 ·
    //   2차 전체 절점)도 지운다(δ8a M2 · 2026-12-05). 예전엔 removedElementIds_ 에만 넣어 더한 요소를 쓰는 자리 · 왕복 검증의 기대 셈이 앞 세대를
    //   그대로 셌다(split→split 솔리드 18 · 두 걸음 14 — rc 0). 그래서 addedElements_ 에는 늘 살아 있는 요소만 있다
    void eraseAddedElements(std::vector<int> idx);
    // ★F2-2 — 대상(pids · 비면 모든 파트)에 같은 실행의 앞 처리가 더한 요소(addedKinds 꼴)나 차수를 바꾼 요소(orderKinds 꼴)가 있으면 errorMessage_ ·
    //   true(rc 1 · 「앞 op · PID · 요소 수 — assemble 을 둘로 나눠 돌리라」). 꼬리표 없는 것(이 처리가 지금 더한 것)은 세지 않는다
    enum ChainKind : unsigned { CK_HEX = 1, CK_TET = 2, CK_PENTA = 4, CK_TSHELL = 8, CK_QUAD = 16, CK_TRI = 32,
                                CK_SOLID = 1 | 2 | 4 | 8, CK_SHELL = 16 | 32, CK_ALL = 63 };
    bool chainRefused(const std::string& opName, const std::vector<int>& pids, unsigned addedKinds, unsigned orderKinds);
    // ★바꿀 요소가 없는 파트(2026-12-22 · 사용자 결정 「경고 한 줄을 더한다」) — 고른 번호 가운데 이 단계가 바꾸는 꼴(kinds)의 요소가 하나도 없는 파트를 [WARN]
    //   한 줄로 말한다. rc 는 그대로(여러 파트에 한꺼번에 거는 설정이 막히지 않는다). 예전엔 아무것도 안 바꾼 덱이 말없이, 또는 경고 아닌 안내 줄로 나갔다.
    //   told — 바꾸지는 않지만 그 단계가 제 글로 따로 말하는 꼴(hex20 · disconnect full 의 두께 셸)
    void warnIdleTargets(const std::vector<int>& pids, const std::string& opName, unsigned kinds, unsigned told = 0) const;
    // ★disconnect 뒤에 이어 도는 처리(사용자 결정 12-22 · B1) — disconnect 는 나눈 연결을 쓰기 표(modifiedElementNodes_ · modifiedShellElementNodes_ ·
    //   modifiedSolidAllNodes_)에만 적고, 그 연결을 되읽는 처리는 split 뿐이다. 나머지가 읽는 것은 baseMesh_ 의 원 연결이라 나눈 면을 다시 붙이거나
    //   남의 절점을 옮긴 덱을 rc 0 으로 냈다. runAssemble 이 처리마다 돌리기 앞에 부른다 — 그 처리가 읽을 자리에 나눈 요소가 있으면 F2-2 와 같은
    //   글로 errorMessage_ · true(rc 1). 두 걸음과 같은 처리(split · formstrain · iga · wrap · matswap · 파트 번호만 쓰는 contact …)는 false
    bool splitChainRefused(const std::string& opName, const AssemblyOperation& op);
    std::unordered_map<int, std::string> splitBy_;          // disconnect 가 절점을 나눈 주 덱 요소 EID → 그 처리(「disconnect mefem」)
    std::unordered_map<int, std::string> addedBy_;          // 더한 요소 EID → 더한 처리(noteOpFinished)
    std::unordered_map<int, std::string> orderChangedBy_;   // 차수를 바꾼 주 덱 요소 EID → 바꾼 처리
    std::string convertOpName_ = "convert";                 // applyTet10Convert 를 부른 처리 이름(elform 의 올림이면 elform)
    bool convertKeepSection_ = false;                       // true 면 applyTet10Convert 가 섹션 ELFORM 을 정하지 않는다(elform 이 파트마다 정한다 · G1-1)
    // ★F4-1(사용자 결정 2026-12-09) — 솔리드 차수 올림(hex20 · tet10 · elform 16 · 17 · 23)이 섹션을 그 꼴의 2차 ELFORM 으로 바꿀 파트(pids)에
    //   그 꼴이 아닌 솔리드(hexTarget 이면 사면체 · 오면체, 아니면 육면체 · 오면체 — 앞 op 이 더한 것 포함 · 두께 셸 뺌)가 남으면 errorMessage_ · true
    bool mixedSolidRefused(const std::string& opName, const std::set<int>& pids, bool hexTarget);
    // ★중간절점을 고르는 op(disconnect czm · mefem · boundary · rbe2)의 관문 — 대상 파트(비면 모두)에 중간절점이 매뉴얼 차례가 아닌 10 절점 사면체가
    //   있으면 errorMessage_ · true(사용자 결정 12-22 (라) — 엉뚱한 모서리의 절점을 골라 rc 0 이었다). 좌표로 못 가리는 요소는 경고 한 줄
    bool tet10OrderRefused(const std::string& opName, const std::set<int>& pids, const Mesh* mesh = nullptr);   // mesh 를 안 주면 주 덱
    // convert tet10 · elform 16/17 — 대상 파트(비면 모두)의 이미 10 절점인 사면체 가운데 N8 ~ N10 만 어긋난 것을 매뉴얼 차례로 바로잡고 수를 말한다
    void fixTet10Order(const std::string& opName, const std::set<int>& pids);
    // ★대상 요소가 정의되지 않은 절점을 가리키면 errorMessage_ 와 참(2026-12-14 · 11차 검토 D2 — split · refine · 차수 올림) — (EID, 절점들)
    bool undefinedNodesRefused(const std::string& opName, const std::vector<std::pair<int, std::vector<int>>>& elems,
                               const char* what = "새 절점의 자리");
    // ★옮기는 op 의 대상 요소 절점(2026-12-19 · 12차 RD 검토 결정 Q1 (가)) — pids(비면 모든 파트)의 주 덱 요소 절점을 지금 자리로 못 찾으면
    //   undefinedNodesRefused 와 같은 까닭 글(「옮길 자리를 짐작하지 않는다」)로 errorMessage_ 와 참
    bool moveTargetsRefused(const std::string& opName, const std::vector<int>& pids);
    // 대상 파트(비면 · 0 이면 모든 파트) 주 덱 요소의 절점을 지금 자리로 못 찾으면 undefinedNodesRefused 글(what)로 rc 1 — moveTargetsRefused 의 본체 ·
    //   disconnect · offset · wrap 도 부른다(12차 RD C1 (가))
    bool elementNodesRefused(const std::string& opName, const std::vector<int>& pids, const char* what);
    // ★면 · 절점을 고르는 op(load · boundary · rbe — 검토 결정 Q5 (나)) — pids(비면 모든 파트)의 주 덱 요소가 주 덱에 없는 절점을 가리키면
    //   targetsReachable 꼴 글(「flatten_includes: true」)로 errorMessage_ 와 참
    // 대상 파트(비면 모든 파트) 요소의 절점 가운데 겹친 번호(주 덱과 인클루드 · 인클루드 둘)를 dupRead_ 에 적는다 — curNodePos 를 거치지 않고
    //   baseMesh_ 의 자리를 읽는 op(면 · 곡률 · 근접 · 요소 크기)이 부른다(검토 결정 Q4 (가) — 쓰기 앞 관문이 rc 1)
    void markDupReads(const std::vector<int>& pids) const;
    bool targetNodesOutsideMainRefused(const std::string& opName, const std::vector<int>& pids,
                                       const char* why = "주 덱 절점으로 면 · 절점을 고르므로");
    // ★면 · 절점을 고를 메시(load · boundary · rbe · 2026-12-23) — pids 가운데 요소가 주 덱과 인클루드에 나뉜 파트가 있으면 인클루드 쪽 요소와 그
    //   절점을 얹은 사본(own)을, 없으면 baseMesh_ 를 준다. 얹을 수 없으면(파일을 못 읽음 · 폭이 다름 · 겹친 EID · 없는 절점) errorMessage_ 와 nullptr
    const Mesh* faceMesh(const std::string& opName, const std::vector<int>& pids, Mesh& own);
    // 고른 파트의 겉면을 셀 수 있나 — 코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28)가 있으면 errorMessage_ 와 거짓(2026-12-26)
    bool facesKnown(const std::string& opName, const Mesh& mesh, const std::vector<int>& pids);
    // ★옮기는 op 관문(2026-12-19 · 사용자 결정 B3 (가) · B4 (가)) — 쓰기 직전에 옮긴 절점을 한 번에 본다. 인클루드에만 정의된 절점을 옮겼거나(주 덱만
    //   고쳐 쓰므로 옮기지 못한다) 옮긴 절점이 주 덱과 인클루드(또는 인클루드 둘)에 겹치면 errorMessage_ 와 참
    bool includeMovesRefused();
    // 파트들의 섹션 ELFORM 을 정한다(kind 0 = *SECTION_SOLID · 1 = *SECTION_SHELL · 2 = *SECTION_TSHELL) — convert 네 종류 · elform 이 같이 쓴다
    //   ★고쳐 쓸 수 없는 섹션이면 rc 1(2026-12-23) — *PART · 섹션이 인클루드에만 있거나(파일 이름 · 두 길) 옵션 섹션 · *PART_COMPOSITE 라 ELFORM 을 못
    //   바꾸면 요소만 올라간 덱이 된다. 덱 어디에도 그 카드가 없는 조각 덱은 [WARN]. said — 바꾼 섹션이 있으면 「, ELFORM -> N」(없으면 빈 글)
    bool setPartsSectionElform(const std::set<int>& pids, int kind, int elform, const std::string& opName, std::string* said = nullptr);
    std::map<int, std::string> includePartFiles() const;   // *PART 카드가 인클루드에 있는 PID → 그 파일
    // ★G2(사용자 결정 2026-12-06) — 대상 파트 가운데 대상 밖 파트와 섹션을 나눠 쓰는 것을 새 SECID(인클루드까지 본 가장 큰 번호 다음 · 원 SECID
    //   차례)로 옮긴다. copyBlock 이면 원 묶음(키워드 · 제목 · 나머지 칸 그대로 · SECID 만 새 번호)을 사본으로 짓는다(disconnect full 은 PERI 를
    //   따로 짓는다). 그 섹션을 쓰는 파트가 모두 대상이면 그대로. 사본 · 파트 카드를 못 지으면 errorMessage_ · false
    //   forceWhy 의 SECID 는 대상 밖 파트가 없어도 옮긴다(disconnect full 이 제자리에서 PERI 로 바꿀 수 없는 섹션 — 값은 글의 까닭 · N3)
    bool moveToSectionCopies(const std::set<int>& pids, const std::string& opName, bool copyBlock,
                             const std::map<int, std::string>& forceWhy = std::map<int, std::string>());
    struct SectionCopy { int secid = 0; int kind = -1; std::vector<std::string> lines; size_t card1 = 0; };
    std::vector<SectionCopy> sectionCopies_;   // 쓰기가 *END 앞에 그때의 ELFORM(종류별 표)으로 낸다
    // ★같은 실행의 앞 op 이 지은 새 파트(주 덱 *PART 에 없다 — 그 *PART · 섹션은 덧붙인 블록 addedKeywordBlocks_ 에 있다)의 SECID — 덧붙인 블록의
    //   *PART 묶음이 정한 PID → SECID(R4 · R7 · 2026-12-12). setAddedPartSection 은 그 *PART 카드의 SECID 칸을 newSec 으로 고쳐 쓴다(못 찾으면 false)
    std::map<int, int> addedPartSections() const;
    // 응력을 셀 파트마다의 재질 — 맨 위 material: 이 있으면(E > 0 · -1 < nu < 0.5) 모두 그것, 없으면 파트의 재질. 하나라도 못 찾으면 까닭 글로 false
    bool stressMaterials(const std::string& opName, const std::set<int>& pids, double E, double nu, std::map<int, MaterialData>& out);
    // 굽는 자리의 솔리드 중심이 모두 중면이면(두께 방향 한 층) 응력이 모두 0 이라고 말한다(2026-12-26 — bend · indent · 예전엔 말없이 0 을 썼다)
    void warnOneLayer(const std::string& opName, size_t bent, double farthest, double thickness, int normalAxis);
    bool setAddedPartSection(int pid, int newSec);
    // 파트 카드 · 섹션 · 재질을 고친 단계(matswap)의 끝 — 읽은 메시의 파트 표(SECID · MID · ELFORM)와 셸 두께 · 재질 표를 지금 덱으로 맞춘다
    void rereadPartTables(const std::vector<int>& pids);
    // 같은 규칙의 재질 축 — 대상 MID 가 인클루드에만 정의돼 있으면 멈춘다(matdb · matswap).
    bool materialsReachable(const std::vector<int>& mids, const std::string& opName);
    // StepForge 조각을 덱 번호 위로 옮겨 `*END` 앞에 넣는다. 성공하면 옮긴 대응표(덱 번호)를 `mergedMaps()` 에 둔다.
    bool applyCadSolidMerge(const CadSolidMergeOperation& op);
    const std::vector<fragment::Map>& mergedMaps() const { return mergedMaps_; }
    // 이 덱(인클루드 닫힘까지 센 커서)의 번호 최대값 — `id_floor` 가 StepForge 조각의 시작 번호로 낸다(요청 때 발행)
    // ★요소는 **모든 족**을 센다(2026-11-07) — 격자(솔리드 · 셸 · 티쉘)에 더해 보 · 이산 · 질량 · 안전띠 · 플롯 요소와 줄 수를
    //   모르는 변형까지(`maxAuxElementId_`) — 솔리드 · 티쉘 옵션 변형(`_ORTHO` · `_DOF` · `_H20` … · `*ELEMENT_TSHELL_BETA`)은 2026-12-04(D17)
    //   부터 리더가 담아 `maxElementId_` 가 센다. 11-07 답신이 StepForge 에 「바닥은 빔 · 이산 · 질량 요소까지 센다」고 했다 —
    //   `id_floor` · `cad_solid_merge_to_deck` · `apply_carryover_plan` 이 이 값을 본다. 다른 op 의 새 요소 번호(`maxElementId_`)는 그대로다.
    struct IdMaxima { int node = 0, elem = 0, part = 0, section = 0, material = 0, set = 0; };
    IdMaxima idMaxima() const {
        return {maxNodeId_, std::max(maxElementId_, maxAuxElementId_), maxPartId_, maxSectionId_, maxMaterialId_, maxSetId_};
    }
    // ★StepForge 이월 계획(plan.json · 변위장 · 조각 · 새 셸 섹션)을 이 덱에 적용한다(2026-11-07 · `apply_carryover_plan`).
    //   사전 검사는 **전부 아니면 전무**다 — 걸린 것을 `rep.problems` 에 모두 담고 false(편집 상태를 건드리지 않는다).
    //   통과하면 처리마다 편집 상태(옮긴 절점 · 지운 요소 · 넣을 블록 · `*PART` 고침)를 꾸민다 — 쓰기는 부르는 쪽(`writeOutput`).
    //   `loadBaseModel` 뒤에 부른다(덱 지문은 그 파일의 바이트로 잰다). 판 2 · 인클루드가 있는 덱은 닫힘 전체를 읽기만 하고
    //   주 덱만 고친다 — `outputPath` 는 그 산출이 덱과 같은 폴더인지 본다(산출의 `*INCLUDE` 이름이 같은 파일을 가리켜야 한다).
    //   `opt` — 옵트인 둘(DF-RL2 · 2026-12-19): `rebind: geometric` 은 바꿔 넣는 PID 를 가리키는 카드를 자리로 새 조각에 다시 잇고,
    //   `shared_nodes: follow` 는 transform · morph 줄의 나눠 쓴 절점을 움직이는 쪽으로 옮긴다(기본은 둘 다 11-07 그대로 거절)
    bool applyCarryoverPlan(const std::string& planPath, const std::string& outputPath, carryover::Report& rep,
                            const carryover::Options& opt = carryover::Options());
    // 쓴 덱을 다시 읽어(인클루드가 있으면 닫힘째) 기대(옮긴 자리 · 지운 번호 · 넣은 번호와 좌표 · 파트별 요소 수 · 섹션)와
    // 대조하고 품질 관문(새로 뒤집힌 솔리드 · 법선이 뒤집힌 셸)을 건다. false 면 `rep.problems` 에 까닭 — 부르는 쪽이 그 산출을 지운다.
    // `outputPath` 는 덱이 놓일 자리(준 산출 경로) — 임시 파일(`deckPath`)을 되읽을 때 `*INCLUDE` 이름을 그 폴더에서 푼다(11-08 S6)
    bool verifyCarryoverOutput(const std::string& deckPath, carryover::Report& rep, const std::string& outputPath = std::string()) const;
    // ★deck_variants(2026-12-19 · DF-RL4 + DF-RL5 · DeckVariantsApply.cpp) — 부르기가 기준 덱을 `loadBaseModel` 로 **한 번** 읽고 후보마다 이 모델의
    //   사본을 지어 고친다(번호는 그대로 — 절점을 옮기고 · 섹션 두께 · 접촉 FS · 질량 카드만). 사전 검사는 정의를 덱과 대조해 걸린 것을 전부 모은다
    //   (후보와 무관한 것 — 대상이 덱에 있나 · 기저가 이 덱의 것인가 · 꼴마다 고칠 수 있나). 적용은 편집 상태를 꾸미고 쓰기는 부르는 쪽(`writeOutput`).
    //   대조는 쓴 덱을 되읽어 번호 집합 · 연결 · 자리 · 카드 값과 품질 관문(새로 뒤집힌 솔리드 · 법선이 뒤집힌 셸)을 본다 — false 면 out.why
    bool variantPrecheck(const std::vector<variants::Variable>& vars, const std::map<std::string, const variants::Basis*>& bases,
                         variants::DeckFacts& facts, std::vector<variants::Problem>& problems) const;
    bool variantApply(const variants::Edits& e, variants::Outcome& out);
    bool variantVerify(const std::string& deckPath, variants::Outcome& out) const;
    std::string variantStateKey() const;   // 편집 상태(옮긴 절점 · 쌓인 초기응력)의 지문 — op 칸이 덱을 바꾸나 견준다
    bool variantSameShape(const std::string& deckPath, std::string& why) const;   // 같은 지문의 덱이 기준과 번호 · 연결이 같은 덱인가(existing 확인)
    bool loadRawOnly(const std::string& filename);
    bool applyReplace(const ReplaceOperation& op, double E, double nu,
                      const std::string& configDir);   // 본체는 applyReplaceImpl — 감싸서 새 형상 경고(결정 A4)
    bool applySqueeze(const SqueezeOperation& op, double E, double nu);
    bool applyRestack(const RestackOperation& op, double E, double nu);
    bool applyBend(const BendOperation& op, double E, double nu,
                   const std::string& configDir);
    bool applyIndent(const IndentOperation& op, double E, double nu);
    bool applyFormStrain(const FormStrainOperation& op);
    bool applyTet10Convert(const Tet10ConvertOperation& op);
    bool applyRefine(const RefineOperation& op);
    bool applyElform(const ElformOperation& op);
    void setReplacedLater(std::set<int> pids) { replacedLater_ = std::move(pids); }   // 뒤의 replace 가 요소를 갈아 끼울 파트 — elform 은 그 파트의 지금 꼴을 따지지 않는다
    bool applyDisconnect(const DisconnectOperation& op);
    bool applyExtractSurface(const ExtractSurfaceOperation& op);
    bool applyIGA(const IGAOperation& op, const std::string& outputPrefix);
    bool applyWarpage(const WarpageOperation& op, double E, double nu,
                      const std::string& configDir);
    bool applyOffset(const OffsetOperation& op, double E, double nu);   // 본체는 applyOffsetImpl — 감싸서 새 형상 경고(결정 A4)
    bool applyMatswap(const MatswapOperation& op, const std::string& configDir);
    bool applyMatdb(const MatdbOperation& op, const std::string& configDir);
    bool applyLoad(const LoadOperation& op);
    bool applyContact(const ContactOperation& op);
    bool applyBoundary(const BoundaryOperation& op);
    bool applyRbe(const RbeOperation& op);
    bool applyWrap(const WrapOperation& op, double E, double nu);
    bool applyGenerate(const GenerateOperation& op);
    bool applyUpdate(const UpdateOperation& op);
    // 모델 전체를 평행이동한다. 노드 줄 다시 쓰기는 `formatNodeLine` 이 그 덱의 **칸폭을 따라가므로**
    // 좌표만 바뀌고 나머지 바이트는 보존된다 — stackwrap 이 적층을 중립축으로 옮길 때 쓴다.
    bool applyTranslate(double dx, double dy, double dz);
    // 지정한 파트들의 절점에 강체변환(피벗을 지난 축 회전 + 축 방향 이동)을 찍는다.
    // 옮긴 **서로 다른 절점 수**를 movedOut 에 돌려준다 — 조용히 빠지는 절점을 세기 위해서다.
    bool applyRigidTransform(const std::set<int>& pids, const Vector3D& axis, double angleDeg,
                             const Vector3D& pivot, double slide, long long* movedOut);
    bool applyDatabase(const DatabaseOperation& op);
    bool applyControl(const ControlOperation& op);
    bool applyFillet(const FilletOperation& op);
    bool applyCnrb2Solid(const Cnrb2SolidOperation& op);
    bool applyHFDamp(const HFDampOperation& op);
    // outputPrefix — 주 덱(<prefix>.k)의 자리. battery 덱의 `*INCLUDE` 이름을 그 폴더 기준으로 적는다(2026-11-07)
    bool applyBattery(const BatteryOperation& op, const std::string& configDir, const std::string& outputPrefix);
    // battery 덱을 얹기 전 이 실행의 모델이 이미 쓰는 번호(족마다 `bat::IdFam` 차례 · 정렬된 닫힌 구간) — 주 덱 · 인클루드 · 덧붙인 덱의
    // 머리 · 덱 쓰기 때 넣을 블록 · 리더가 읽은 것 · 더한 절점 · 요소 · 로드 뒤 커서로 낸 번호 · 앞 battery 덱. 넘치게 센다(2026-11-08)
    std::vector<std::vector<std::pair<long long, long long>>> batteryTakenSpans(std::string& unknownCurve) const;   // unknownCurve — curveIds 의 unknown
    // 그 파트 번호를 이 실행의 모델이 이미 쓰는가 — `*PART` 카드(주 덱 · 인클루드 · 덧붙인 덱 · 넣을 블록) · 리더의 파트 · 요소의 PID ·
    // 앞 battery 덱. 커서 창은 넣지 않는다(쓰인 번호만 — extract_surface 의 output_pid 거절 · 2026-11-22)
    bool partIdInUse(int pid) const;
    // 줄들의 *CONSTRAINED_NODAL_RIGID_BODY(옵션 꼴까지)가 정의하는 PID — 파트 번호와 한 이름공간이다(단독 merge 도 쓴다 · 2026-12-28)
    static std::vector<int> nodalRigidPids(const std::vector<std::string>& lines);
    // 줄들의 *PART(옵션 꼴까지) 카드가 정의하는 PID — 덱 차례. 파트를 정의하지 않는 꼴(*PART_MOVE · _SENSOR …)은 뺀다(단독 hfdamp 도 쓴다 · 2026-12-22)
    static std::vector<int> partCardPids(const std::vector<std::string>& lines);
    // 고른 파트가 다 있나 — *PART 카드로 본다(주 덱 · 앞 op 이 덧붙인 블록 · 인클루드 · battery 덱). 없으면 「PID N not found in model」. mainOnly 면
    // 카드가 인클루드에만 있는 파트도 멈춘다(*PART 카드를 고치는 matdb). 거짓이면 errorMessage_ 를 채웠다(2026-12-22)
    bool selectedPartsPresent(const std::vector<int>& pids, const std::string& opName, bool mainOnly);
    // except 말고 다른 파트가 쓰는 SECID · MID · HGID — 주 덱 · 인클루드 · 이 실행의 앞 op 이 덧붙인 카드까지(part_cards::addUses · 2026-12-26)
    part_cards::Uses otherPartUses(const std::set<int>& except) const;
    // *PART 카드의 MID 칸에 적은 `&이름` 을 이 실행의 덱의 *PARAMETER 로 푸는 함수 — (줄들, 카드 줄, 칸 폭) → 번호. 변수가 아니면 0, 값을 하나로 정하지 못하면 -1
    using MidVars = std::function<int(const std::vector<std::string>&, size_t, int)>;
    MidVars midVars() const;
    std::string unsolvedMids(const MidVars& vars, const std::set<int>& only) const;     // 그렇게 풀지 못한 주 덱의 파트(only 가 비지 않으면 그 가운데) — 없으면 빈 글
    // 그 파트의 MID — 리더의 파트 · `*PART` 카드(주 덱 · 인클루드 · 넣을 블록). 못 찾으면 0
    int partMidAnywhere(int pid) const;
    std::string optionPartWhy(int pid) const { return optionPartWhy(rawLines_, pid); }   // 옵션이 붙은 *PART 라 못 고치는 까닭(아니면 빈 글)
    // 길이를 모르는 재질 묶음(꼴을 모름) 뒤쪽에 `*PART` 가 가리키는 다른 MID 가 쌓여 있으면 그 까닭(IGA 베끼기 — 빈 글이면 괜찮다)
    std::string stackedNeighborAfter(int mid) const;
    bool applySplit(const SplitOperation& op);
    bool applyMerge(const MergeOperation& op);
    bool applyStrip(const StripOperation& op);
    // Returns all distinct part IDs currently in the model (base + added elements)
    std::vector<int> getAllPartIds() const;
    // ★쓸 파일이 읽은 파일을 덮는지(2026-11-07 · `output_guard`) — `writeOutput` 이 파일을 하나라도 열기 **전에** 이번에 쓸 파일
    //   전부(덱 · dynain · IGA · `planWrite` 로 적은 곁 파일)를 읽은 파일(`loadBaseModel` 의 모델 · 인클루드 닫힘, apply* 와 부르는
    //   쪽이 `noteInput` 으로 적은 입력, 명령줄 설정)과 견주고 같으면 아무것도 쓰지 않고 false 다. 실측 — `update` 의 output 이
    //   모델의 인클루드면 rc 0 으로 그 인클루드가 주 덱으로 바뀌어 자기 자신을 끌어왔다. 덱 산출이 **주 덱 그 자체**인 것(in-place —
    //   매뉴얼 assemble 「공통 특성」 · `test_assemble_guards.py`)만은 막지 않는다 — 다 읽은 뒤 쓴다. 곁 파일은 주 덱도 막는다.
    void noteInput(const std::string& path, const std::string& role);
    void planWrite(const std::string& path);
    void setInPlaceAllowed(bool on) { inPlaceAllowed_ = on; }   // assemble 만 켠다 — 단독 op 은 output == model 을 거절한다
    // ★assemble 의 루프가 덱보다 **먼저** 쓰는 곁 파일(warpage `debug` 진단 셋 · battery 덱)을 무엇이든 쓰기 전에 이 실행의 **모든**
    //   입력과 견준다(2026-11-07). 뒤 처리의 입력(detail_flat · shell_bent · simple_bent · dat_file · dat_top · dat_bottom · bundle ·
    //   database · dynain · battery 설정)을 각 apply* 와 같은 경로 규칙으로 미리 적고, 곁 파일끼리 · 덱 산출(<prefix>.k · .dynain)과도
    //   견준다 — 진단 셋끼리는 같아도 된다(같은 접두사의 warpage 둘은 뒤가 앞을 덮을 뿐이다 · 2026-11-08). 루프 안 쓰기가 있으면
    //   덱(.k)도 이 자리에서 입력과 견준다(writeOutput 과 같은 규칙 · 2026-11-08 — 예전엔 덱 쓰기에서야 보아 battery 덱 · 진단 셋을
    //   써 둔 뒤 멈췄다). `.dynain` 은 쓸 때만 — `guardDynainBeforeMidRun`. 예전엔 쓰는 자리에서 그때까지 읽은 입력과만 견줘, 앞 처리의
    //   진단 파일이 뒤 처리의 입력을 덮을 수 있었다.
    //   loadBaseModel 뒤 · 처리 루프 앞에 부른다(단독 warpage 도 그 한 처리로 부른다 — `who` 는 말머리). false 면 errorMessage_ 에 두 경로가 있다.
    bool planRunWrites(const std::vector<AssemblyOperation>& ops, const std::string& configDir,
                       const std::string& outputPrefix, const std::string& who = "assemble");
    // ★`.dynain` 은 이 실행이 쓸 때만 견준다(2026-11-08 · 최종 검토 R2) — 루프 안 쓰기(battery 덱 · warpage 진단 셋) 직전마다 그때까지
    //   응력이 났으면(writeOutput 과 같은 판정) 그 dynain 을 읽은 파일과 견주고, 걸리면 그 곁 파일을 쓰기 전에 false(errorMessage_)
    bool guardDynainBeforeMidRun(const std::string& who);
    bool writeOutput(const std::string& outputPrefix);

    const std::vector<ElementResult>& getAccumulatedResults() const {
        return accumulatedResults_;
    }
    const std::string& getErrorMessage() const { return errorMessage_; }
    int getReplacedPartCount() const { return replacedParts_; }
    int getSqueezedPartCount() const { return squeezedParts_; }
    int getRestackedPartCount() const { return restackedParts_; }
    int getBentPartCount() const { return bentParts_; }
    int getIndentedPartCount() const { return indentedParts_; }
    int getFormStrainPartCount() const { return formStrainParts_; }
    int getTet10ConvertedCount() const { return tet10ConvertedCount_; }
    int getHex20ConvertedCount() const { return hex20ConvertedCount_; }
    int getQuad8ConvertedCount() const { return quad8ConvertedCount_; }
    int getTria6ConvertedCount() const { return tria6ConvertedCount_; }
    int getNodeCount() const { return static_cast<int>(baseMesh_.getNodeCount()); }
    int getElementCount() const { return static_cast<int>(baseMesh_.getElementCount()); }
    int getPartCount() const { return static_cast<int>(baseMesh_.getPartCount()); }
    int getAddedNodeCount() const { return static_cast<int>(addedNodes_.size()); }
    int getAddedElementCount() const { return static_cast<int>(addedElements_.size()); }
    int getIGACount() const { return igaCount_; }
    int getWarpagePartCount() const { return warpageParts_; }
    void setDynamicRelaxation(bool enabled) { dynamicRelaxation_ = enabled; }
    void setDynainEmbed(bool enabled) { dynainEmbed_ = enabled; }
    bool isDynainEmbed() const { return dynainEmbed_; }   // 단독 명령이 이번에 쓴 파일(.dynain 이 따로 있나)을 되짚을 때

    // Info strings for console output
    std::vector<std::string> infoMessages;

    // restack·merge 가 비운 PID·지운 EID·지운 노드를 아직 가리키고 있는 카드 한 건.
    // grade: auto(규칙표의 '자동으로 옮긴다' 대상) | manual(보고만) |
    //        unknown(화이트리스트 키워드인데 칸 자리가 확정되지 않음) | maybe(화이트리스트 밖)
    struct PidRefFinding {
        std::string axis;      // "PID" | "EID" | "NODE" | "ALL"(덱 전체에 걸린 한계)
        std::string keyword;   // 그 줄이 속한 키워드
        int line = 0;          // 원본 덱 줄 번호(1 부터)
        std::string text;      // 원문
        std::string grade;
        std::string advice;
        bool fillet = false;   // fillet 새 파트의 원 PID 를 가리키는 자리(G5 — 「더하기」 뜻 · 보고 글이 다르다)
    };
    const std::vector<PidRefFinding>& getPidRefFindings() const { return pidRefFindings_; }
    // pid_refs: strict(기본) | warn — strict 는 옮기지 못한 참조가 남으면 덱을 쓴 뒤 rc=1 로 끝낸다
    void setPidRefPolicy(const std::string& policy) { pidRefPolicy_ = policy; }
    const std::string& getPidRefPolicy() const { return pidRefPolicy_; }
    // `--strict-no-write` · YAML `strict_no_write: true`(2026-12-03 D18 — 플래그로만 켠다). pid_refs: strict 에서 못 옮긴 자리가 남으면
    // 덱 · dynain · IGA 를 하나도 쓰지 않는다(writeOutput 이 거절한다 · 끄면 오늘과 같다 — 덱은 쓰고 rc 1)
    void setStrictNoWrite(bool on) { strictNoWrite_ = on; }
    // 남지만 질량 카드만 쓰는 절점(단독 merge) — `scanDeadReferences` 가 그 질량을 못 옮긴 자리로 말한다
    void setLooseMassNodes(std::set<int> nodes) { looseMassNodes_ = std::move(nodes); }
    // 켜져 있고 strict 에서 못 옮긴 자리가 남았으면 거절 까닭 한 줄(아니면 빈 문자열). listing 에 덱 머리에 실리던
    // $ KOOREMAPPER-PIDREF 블록 줄을 담는다 — 부르는 쪽이 콘솔로 낸다(덱을 쓰지 않으니 목록이 갈 자리가 콘솔뿐이다)
    std::string strictNoWriteRefusal(std::vector<std::string>& listing) const;
    // `--strict-no-write` 로 멈출 때 — 이 실행의 처리 루프가 덱보다 먼저 쓴 곁 파일(battery 덱 · warpage 진단 셋)을 지운다(2026-12-03 ·
    // D18 사용자 결정 「이번 실행이 쓴 것은 지운다」). 실행 전에 있던 파일(쓰기 직전에 본다)은 지우지 않고 kept 에 담는다 — 덮어쓴 채다.
    // 진단 셋이 만든 폴더는 지운 뒤 비었으면 지운다(removed 에 「폴더/」 로)
    void removeMidRunWrites(std::vector<std::string>& removed, std::vector<std::string>& kept);

    // 자기 구현으로 덱을 쓰는 경로(단독 merge)도 assemble 과 똑같은 참조 처리를 쓰게 하는 진입점.
    // lines 를 그 자리에서 고치고(옮길 수 있는 참조 이관), 덱 머리에 넣을 $ 블록을 headerBlock 에,
    // 새로 만든 키워드 블록을 addedBlocks 에 담는다. 콘솔 보고는 이 안에서 한다.
    // 옮기지 못한 자리가 남고 정책이 strict 면 false — 호출자는 덱을 쓴 뒤 rc=1 로 끝낸다.
    bool processDeadReferences(std::vector<std::string>& lines,
                               const std::set<int>& deadPids,
                               const std::set<int>& deadEids,
                               const std::set<int>& deadNodes,
                               const std::vector<int>& newPids,
                               const std::string& opName,
                               const std::string& policy,
                               std::vector<std::string>& addedBlocks,
                               std::string& headerBlock,
                               std::vector<std::string>& consoleLines,
                               const std::vector<std::string>& includedParams = {});   // 인클루드의 *PARAMETER 블록(`mergemat::parameterBlocks`)

    // 파트를 통째로 다른 조각으로 갈아 끼운 자리(place_fragment · 2026-12-24)의 같은 처리 — 층이 없으니 접촉 외피를 따지지 않고 새 PID 전부로
    // 옮긴다(파트 세트 네 꼴 · 접촉의 파트 면 · 파트 초기 속도 · 파트 감쇠 · 파트 이력). 새 조각의 절점 · 요소는 옛것과 짝이 없으니 옛 절점 · 요소를
    // 가리키던 카드는 못 옮긴 자리다 — warn 이면 그 자리를 치워 없는 번호가 남지 않게 한다. 인클루드 안도 읽어 말한다(고치지는 않는다)
    struct PlacedRefs {
        std::set<int> deadPids, deadSolids, deadShells, deadTshells, deadNodes;
        std::vector<int> newPids;
        // 전에 넣은 조각을 새 판으로 갈 때 — 비운 PID → 이름이 같은 새 PID(없으면 빈 목록). 비었으면 모두 newPids 로
        std::map<int, std::vector<int>> pidMap;
        std::set<int> kept;                                    // 이름이 같은 새 파트가 번호를 물려받은 옛 PID — 그 번호를 적은 자리는 그대로 맞다
        std::map<int, std::set<int>> mates;                    // 이름이 같은 파트의 수가 달라진 옛 PID → 그 이름의 옛 PID 전부
        std::vector<int> fresh;                                // 옛 조각에 같은 이름이 없던 새 PID
        std::set<int> expansion;                               // 새 조각이 열팽창(*MAT_ADD_THERMAL_EXPANSION)을 준 새 PID
        std::set<int> erosion;                                 // 새 조각이 파손 기준(*MAT_ADD_EROSION)을 준 재질(덱의 번호)
        std::map<std::string, std::string> params;             // 값이 하나로 정해진 매개변수(이름 → 정수) — 위 두 카드의 번호를 `&이름` 으로 적은 것을 읽는다
        std::set<int> softened;                                // 번호를 물려받았지만 재질이 강체에서 변형체로 바뀐 PID — 강체에만 쓰는 카드가 뜻을 잃는다
        bool unmatched = false;                                // 갈아 끼우는데 이름이 같은 파트가 하나도 없다 — 일부만 적은 자리는 어디로 갈지 모른다
        std::vector<std::string>* notIn = nullptr;             // 옛 파트를 적었지만 fresh 는 들어가지 않은 자리를 담는다
        std::set<int> newSolids, newShells, newTshells, newNodes;   // 번호 범위 세트에 들어가는지 본다
        int setFloor = 0;                                      // 새로 짓는 파트 세트의 번호는 이 위로
        std::vector<PidRefFinding> extra;                      // 부르는 쪽이 찾은 못 옮긴 자리(이웃과 나눠 쓰는 절점)
        const include_closure::Closure* closure = nullptr;
    };
    // pids 를 파트 번호 칸에 적은 자리(접촉 · 세트 · 하중 · 구속 …) — 칸 뜻을 모르는 자리는 뺀다. skip 은 보지 않을 줄(0-기반)
    static std::vector<PidRefFinding> partCells(const std::vector<std::string>& lines, const std::set<int>& pids, const std::set<size_t>& skip = {});
    bool processPlacedReferences(std::vector<std::string>& lines, const PlacedRefs& r, const std::string& policy,
                                 std::vector<std::string>& addedBlocks, std::string& headerBlock, std::vector<std::string>& consoleLines);

    // ★섹션 · 모래시계 번호를 쌓인 묶음까지(2026-11-22 · 3차 3판 L-10) — 가장 큰 SECID(아래 `sectionIdsInUse` 와 같은 규칙) · 가장 큰
    // HGID(`*HOURGLASS` 묶음마다 · 첫 묶음만 세던 훑기가 쌓인 이웃을 놓쳐 matswap 이 그 번호를 다시 냈다), 그 번호의 섹션 · 모래시계
    // **묶음만** 지우기(블록이 비면 블록째 · 줄 수를 모르는 묶음은 두고 kept 를 올린다 — 지운 묶음 수). 단독 matswap · cclip · ale 도 쓴다
    static int sectionIdTop(const std::vector<std::string>& lines);
    static int hourglassIdTop(const std::vector<std::string>& lines);
    // 그 파일들이 쓰는 곡선 번호 — 곡선 · 표 · 함수(`*DEFINE_CURVE*` · `_TABLE*` · `_FUNCTION*`)는 번호를 나눈다(Vol_I 17-98). 매개변수(`&이름`)로
    // 적은 번호는 *PARAMETER 의 값으로 센다. 다 읽지 못했으면 unknown 에 그 자리를 적는다 — 새 번호를 내는 쪽이 curveIdDoubt 로 알린다
    static std::set<int> curveIds(const std::vector<const std::vector<std::string>*>& files, std::string& unknown);
    static std::string curveIdDoubt(const std::string& unknown, int first, int last);
    // 번호를 글자로 박은 matswap 번들의 곡선이 덱의 번호(deck)와 겹치면 그 글 — 안 겹치면 빈 글
    static std::string bundleCurveClash(const std::set<int>& deck, const std::vector<std::string>& cards);
    static int removeSectionSets(std::vector<std::string>& lines, int secid, int& kept);
    static int removeHourglassSets(std::vector<std::string>& lines, int hgid, int& kept);
    // 같은 묶음 셈으로 SECID 마다 정의한 묶음의 Card 1 줄 전부(나온 차례) — 둘 이상이면 두 번 정의됐다(StepForge 권고 D-681 · 이월 적용 ·
    // `info --strict` 의 겹침 — 3차 3판 L-09 에서 공개 자리로)
    static std::map<int, std::vector<size_t>> sectionDefinitionLines(const std::vector<std::string>& lines);

    // matswap 번들 파일의 줄 — 덱의 머리(`*KEYWORD…` · `*TITLE`)와 첫 *END 뒤는 뺀다. LONG=Y 번들이면 까닭을 던진다. afterEnd 는 *END 뒤의 키워드 수.
    //   단독(YAML · 옛 자리 인자) · assemble 이 같이 쓴다
    static std::vector<std::string> matswapBundleLines(const std::string& path, size_t& afterEnd);
    static std::string matswapAfterEndText(size_t afterEnd);
    // ★F5-1(사용자 결정 2026-12-12 · δ8a M14) — matswap 번들 섹션의 차수 검사. 단독(YAML · 옛 자리 인자) · assemble 이 같이 쓴다.
    //   번들 카드(PARAMETER · PART 뺀 줄)에서 번들 PART 의 SECID 섹션을 찾아 키워드 · ELFORM(매개변수는 resolve 로)을 낸다 — 없으면 false
    static bool matswapBundleSection(const std::vector<std::string>& cards, int bundleSecid, const std::function<int(const std::string&)>& resolve,
                                     std::string& keyword, int& elform);
    // `*PART` 변형(옵션 · 층 꼴)이 정의하는 PID → 그 키워드 — 번호 커서와 같은 훑기(단독 matswap 의 거절 글도 쓴다)
    static std::map<int, std::string> definedPartVariantIds(const std::vector<std::string>& lines);
    // 옵션이 붙은 *PART 라 못 고치는 까닭(「PID n 의 」 뒤에 잇는다 · 아니면 빈 글) — 단독 merge 도 같은 글을 쓴다
    static std::string optionPartWhy(const std::vector<std::string>& lines, int pid);
    // 섹션 키워드 · ELFORM 의 종류(0 솔리드 · 1 셸 · -1 그 밖)와 차수(2 · 1 · 모름 0 — 사용자 정의 101 ~ 105 · 셸 201 · 두께 셸 · 옵션 섹션)
    static int matswapSectionOrder(const std::string& keyword, int elform, int& kind);
    // 파트의 그 종류 요소를 꼴 이름별로(2차 · 1차) 센다 — order(eid) 가 2 · 1 이면 그 차수(같은 실행의 앞 op 이 바꾼 차수 · 0 이면 메시대로),
    //   skip(eid) 이면 세지 않는다(앞 op 이 지운 요소)
    struct OrderTally { std::map<std::string, size_t> second, first; };
    static void matswapTallyMesh(const Mesh& m, int pid, int kind, OrderTally& t,
                                 const std::function<int(int)>& order = {}, const std::function<bool(int)>& skip = {});
    // 번들 차수와 다른 파트가 있으면 rc 1 글(없으면 빈 글) — 2차 요소가 든 파트에 1차 ELFORM · 1차 요소만 든 파트에 2차 ELFORM
    static std::string matswapOrderRefusal(const std::map<int, OrderTally>& tallies, int elform, int bundleOrder);

private:
    // deck_variants 의 셸 섹션 두께(ModelAssembler.cpp — 섹션 묶음 가르기를 쓴다): Card 2 자리 · T1 ~ T4 읽기 · 쓰기
    bool shellSectionCard2(int secid, size_t& line, int& copy, int& w, std::string& why) const;
    bool readShellSectionT(int secid, std::array<double, 4>& t, std::array<bool, 4>& given, std::string& why) const;
    bool writeShellSectionT(int secid, double t, std::string& why);
    // deck_variants 의 재질 고르기(ModelAssembler.cpp — matdb 엔진): 번들 DB 이름 → 열쇠 · 대상 파트를 새 MID 의 DB 재질로
    bool matdbNameKeys(std::map<std::string, int>& out, std::string& dbPath, std::string& why) const;
    bool variantMaterial(const std::vector<int>& pids, int dbKey, std::map<int, int>& newMid, std::string& why);
    std::string variantPartWhy(int pid) const;
    std::set<int> partGroupMids(const std::vector<std::string>& L) const;
    std::string partKeywordOf(int pid) const;
    struct AddedNode { int id; double x, y, z; int tc = 0, rc = 0; };   // tc · rc — 부모가 함께 막은 자유도(applyNewNodeRefs)
    struct AddedElement {
        int id; int pid;
        std::array<int, 8> nodeIds;
        ElementType type;
        bool isTshell = false;
        int turn = 0;   // 리더처럼 표준 꼴로 돌려 담은 쐐기의 돌린 칸 수(`Mesh::wedgeTurns`) — 카드는 되돌린 차례로 쓴다
    };
    struct AddedShellElement {
        int id; int pid;
        std::array<int, 8> nodeIds;  // 8 for TSHELL, use only 4 for regular shell
        int elform = 2;  // Default QUAD4/TRIA3
    };

    // Base model
    Mesh baseMesh_;
    std::vector<std::string> rawLines_;
    std::vector<std::pair<std::string, std::string>> variableCards_;   // 값으로 적은 절점 · 요소 줄(적은 글, 덱의 글) — 쓸 때 손대지 않은 줄은 되돌린다(2026-12-28)
    std::string baseModelPath_;   // 인클루드 닫힘을 주 덱 폴더 기준으로 읽으려고(두 로더)
    // 주 덱의 인클루드 닫힘(파일마다 경로·줄, LS-DYNA 가 읽는 차례). 번호 커서가 주 덱과 **같은 스캐너**로
    // 인클루드에 이미 있는 번호까지 세려고 든다 — 쪼개지 않은 같은 덱이면 rawLines_ 에 들어 있었을 줄이다.
    include_closure::Closure incl_;
    // 이 실행이 `*INCLUDE` 로 덧붙인 덱(assemble 의 battery — 2026-11-08)의 **정의 카드 머리만** — 키워드 줄과 첫 데이터 카드 몇 장
    // (`ma_definitionHeaders`). 로드 뒤에 생겨 incl_ 에 없다 — 뒤 op 의 번호 발급(`inclMax`)이 인클루드처럼 센다(battery 의 곡선 ·
    // 접촉 · 세트 번호를 다시 내지 않게). 덱 통째(절점 · 요소 · 초기 변형률 줄)는 들고 있지 않는다(11-08 — 실행 내내 덱마다 수십 MB 를
    // 들었다). 절점 · 요소 번호는 커서(maxNodeId_ · maxElementId_)를 올려 지킨다
    std::vector<std::vector<std::string>> addedDecks_;
    std::vector<std::vector<std::pair<long long, long long>>> batteryIds_;   // 이 실행이 얹은 battery 덱의 번호(족마다 · 옮긴 뒤 · 구간) — 뒤 battery 의 겹침 판정
    IdMaxima loadMaxima_{};   // loadBaseModel 이 끝났을 때의 커서 — 그 위 ~ 지금 커서가 「이 실행이 커서로 낸 번호」다(battery 의 겹침 판정)
    std::string runOutputPrefix_;                    // planRunWrites 가 받은 덱 접두사 — 루프 안 쓰기 직전의 `.dynain` 견주기(R2)
    std::vector<std::string> midRunWritten_;         // 처리 루프가 덱보다 먼저 쓴 곁 파일(battery 덱 · 진단 셋) — 뒤에 멈추면 말에 적는다
    std::string midRunLeftover() const;              // 「앞서 쓴 곁 파일은 남았다: …」(없으면 빈 글자)
    // 곁 파일을 쓰기 **직전**에 부른다 — 이 실행에서 처음 쓰는 자리면 지금 있는지 적는다(있었으면 removeMidRunWrites 가 지우지 않는다)
    void noteMidRunTarget(const std::string& path);
    std::set<std::string> midRunNoted_;              // 있는지 이미 적은 자리
    std::set<std::string> midRunPreExisting_;        // 실행 전부터 있던 곁 파일(링크면 링크 자체 · 절대 정규화 경로)
    std::map<std::string, std::string> midRunLinkTargets_;   // 실행 전에 끊긴 링크였던 자리 → 그 링크가 가리키는(이 실행이 만들) 파일
    std::vector<std::string> midRunCreatedDirs_;     // 진단 셋이 만든 폴더(얕은 것부터)
    bool flattenIncludes_ = false;
    std::vector<output_guard::Input> guardInputs_;   // 읽은 파일(모델 · 인클루드 · 다른 입력) — writeOutput 의 쓰기 관문이 본다
    std::vector<std::string> plannedWrites_;         // 덱 말고 부르는 쪽이 이 실행에서 쓸 곁 파일(대응표 · 보고)
    bool inPlaceAllowed_ = false;                    // 덱 산출이 주 덱 그 자체여도 되나(assemble)
    void noteModelInputs(const std::string& filename, bool flattened);
    std::map<int, std::string> includeElemPidFile_;   // 인클루드 안에 요소가 있는 PID → 첫 파일(`readerMax`)
    include_closure::IncludeNodes inclNodes_;         // 펼치지 않은 인클루드의 절점 자리(`readerMax` · B1) — curNodePos 의 마지막 차례
    std::unordered_map<int, std::string> movedBy_;    // 인클루드에 정의된 절점을 옮기거나 겹친 번호를 읽은 처리(noteOpFinished · B3 · Q4 관문의 글)
    mutable std::set<int> dupRead_;                   // curNodePos 가 읽은 겹친 번호(주 덱과 인클루드 · 인클루드 둘 — 검토 결정 Q4 (가))
    std::string opLabel_;                             // 단독 op 이름(setOpLabel)
    bool noFlattenKey_ = false;                       // flatten_includes 키가 없는 op(setNoFlattenKey · C3)
    std::string inclNodeFile(int nid) const;          // 그 인클루드 절점의 파일(없으면 빈 글자)
    std::vector<fragment::Map> mergedMaps_;   // applyCadSolidMerge 가 옮긴 대응표(덱 번호) — 부르는 쪽이 파일로 쓴다
    // 입력 덱의 개행. 읽을 때 기억했다가 최종 출력에서 되붙인다 — 리더가 CR 을 떼므로
    // 이것이 없으면 CRLF 덱이 조용히 LF 로 바뀐다(구조 카운트는 전부 정상이라 안 보인다).
    DeckNewline deckNewline_ = DeckNewline::LF;
    bool deckFinalNewline_ = true;   // 원본이 개행으로 끝났나 — 쓸 때 그대로 따른다

    // Tracking changes
    std::set<int> removedNodeIds_;
    std::set<int> replacedLater_;
    std::set<int> removedElementIds_;
    std::map<idrefs::ElemFamily, std::set<int>> strippedElems_;   // strip 이 덱 줄에서 지운 요소 — 그것을 가리키는 카드가 산출에 남으면 쓸 때 말한다
    // 이 op 이 지운 요소(removedBefore 뒤에 removedElementIds_ 에 든 것)를 가리키는 카드가 있으면 errorMessage_ 를 채우고 true(2026-12-05 · K3)
    //   byDetail — replace(자식이 아니라 상세 메시가 갈음한다). 칸 뜻을 단정하지 못한 블록은 막지 않고 [WARN] 한 줄
    bool refusedRefsToRemoved(const std::set<int>& removedBefore, const std::string& opName, bool byDetail = false);
    // ★split · fillet(야코비안 고침)이 지운 부모를 가리키는 카드(사용자 결정 Q1 · 2026-12-12 — refine · meshfix · 이월 적용의 K3 와 다른 규칙) — 정본
    //   idrefs 의 목록 갈래(*SET_SOLID · *SET_SHELL · *SET_TSHELL · *SET_BEAM 의 멤버)는 부모 자리에 자식 번호들을 넣고, 요소 하나를 가리키는 칸(이력 ·
    //   죽임 · 초기 응력) · 칸 뜻을 단정하지 못한 블록 · 인클루드 안의 카드 · 자식 없이 지운 부모를 가리키는 카드가 있으면 errorMessage_ 에 목록을 채우고
    //   true(rc 1 · 아무것도 고치지 않는다). childrenOf — 지운 부모 EID → 자식 EID(지은 차례) · tshellParents — 두께 셸이던 부모(그 밖은 솔리드)
    bool remapRefsToChildren(const std::map<int, std::vector<int>>& childrenOf, const std::set<int>& tshellParents, const std::string& opName);
    std::vector<AddedNode> addedNodes_;
    std::vector<AddedElement> addedElements_;
    std::vector<AddedShellElement> addedShellElements_;
    std::map<int, Vector3D> modifiedNodePositions_;

    // restack 이 이번 실행에서 만든 층 PID — 한 assemble 안에서 restack 을 여러 번 할 때
    // 사용자가 지정한 PID 가 앞 op 의 새 층과 겹치는지 본다(baseMesh_ 에는 없는 파트다).
    std::set<int> restackCreatedPids_;

    // Keyword blocks to insert before *END (MAT, PART, SECTION cards)
    std::vector<std::string> addedKeywordBlocks_;

    // Dynain accumulation
    std::vector<ElementResult> accumulatedResults_;
    size_t greenResults_ = 0;   // 그 가운데 Green-Lagrange 변형률로 센 것(replace 의 prestress) — dynain 머리의 주석이 말한다
    std::vector<std::pair<size_t, std::string>> resultsBy_;   // (그 처리가 끝난 때의 결과 수, 처리 이름) — 결과를 낸 처리(noteOpFinished)
    std::set<int> resultsLeft_;                               // pid_refs: warn 으로 말하고 둔 결과의 지운 요소 — 뒤 처리의 이름으로 다시 말하지 않는다
    std::vector<std::string> steps_;                          // 단계의 이름(「2 단계 restack」) — 끝이 지금 단계(beginStep)
    std::unordered_map<int, size_t> removedBy_;               // 지운 요소 EID → steps_ 자리(지금 단계가 지운 것은 없다)
    size_t removedSeen_ = 0;                                  // 위를 적은 때의 removedElementIds_ 크기

    // ID management
    int maxNodeId_;
    int maxElementId_;
    int maxPartId_;
    int maxSectionId_;
    int maxMaterialId_;
    int maxSetId_;       // max *SET_* ID across all set types (SEGMENT, NODE, PART, etc.)
    // 격자 리더가 메시에 담지 않는 `*ELEMENT_*` 카드(보 · 이산 · 질량 · 안전띠 · 플롯 · 줄 수를 모르는 변형 — `gridReaderReadsKeyword` ·
    // 옵션 변형은 2026-12-04(D17) 부터 리더가 담는다)의 EID 최대값 —
    // 주 덱과 인클루드 닫힘(`nonGridElementMaxId`). `idMaxima()` 의 바닥에만 든다(새 요소 번호 커서는 `maxElementId_`).
    int maxAuxElementId_ = 0;

    // ── 이월 계획 적용(CarryoverApply.cpp) ─────────────────────────────────────
    // 그 줄들(주 덱이거나 펼친 닫힘)이 정의하는 MID · SECID(→ 그 키워드) — 번호 커서와 같은 훑기를 쓴다
    static std::set<int> definedMaterialIds(const std::vector<std::string>& lines);
    static std::map<int, std::string> definedSectionIds(const std::vector<std::string>& lines);
    // 같은 훑기로 번호마다 정의한 블록의 키워드 줄 전부(나온 차례) — 둘 이상이면 그 번호가 두 번 정의됐다(StepForge 권고 D-681)
    static std::map<int, std::vector<size_t>> materialDefinitionLines(const std::vector<std::string>& lines);
    // (sectionDefinitionLines 는 위 공개 자리)
    // 덱이 쓰는 SECID — 섹션 블록의 카드 묶음(SOLID · SHELL · TSHELL 은 쌓인 묶음까지 정확히) · 행 수를 모르는 꼴은 행마다 첫 칸 숫자 ·
    // 옛 첫 카드 셈의 합(이월 적용의 새 SECID 겹침), 그리고 그 가장 큰 값(= 번호 커서 `maxSectionId_` · `idMaxima().section` 이 보는 값 ·
    // 이월 적용의 새 SECID 차례) — StepForge 리더(591d5b5)와 같은 규칙
    static std::set<int> sectionIdsInUse(const std::vector<std::string>& lines);
    // (sectionIdTop · hourglassIdTop · removeSectionSets · removeHourglassSets 는 위 공개 자리 — 단독 op 도 같은 가르기를 쓴다)
    // applyCarryoverPlan 이 남기는 기대 — verifyCarryoverOutput 이 쓴 덱과 대조한다
    struct CarryExpect {
        // 대조의 「앞」 메시 — 인클루드가 있는 덱(판 2)은 닫힘째 읽은 메시(`closure`), 아니면 baseMesh_
        const Mesh* base = nullptr;
        std::shared_ptr<const Mesh> closure;
        bool includes = false;                                  // 산출도 닫힘째 다시 읽는다(주 덱 옆에 썼다)
        std::vector<carryover::IncludeEntry> includeList;       // 대조한 닫힘 — 산출의 닫힘도 같아야 한다
        std::map<long long, double> newShellT;                  // 모프가 넣은 새 셸 섹션 SECID → 두께(판 2)
        std::map<int, Vector3D> moved;                          // 옮긴 절점 → 새 자리
        std::map<int, long long> movedPid;                      // 옮긴 절점 → 그 PID(보고용)
        std::set<int> removedNodes, removedElems;
        std::map<long long, std::array<double, 3>> insertedNodes;   // 넣은 절점(덱 번호) → 조각 좌표
        struct Inserted { long long pid = 0; std::vector<long long> nodes; };
        std::map<long long, Inserted> insertedElems;            // 넣은 요소(덱 번호) → PID · 절점(덱 번호, 정렬)
        std::map<long long, long long> newSecid;                // 바꿔 넣은 PID → 새 SECID
        std::set<long long> deletedPids;
        struct AddedPart { long long secid = 0, mid = 0; };
        std::map<long long, AddedPart> addedParts;
        struct Gate { long long pid = 0; carryover::Action action = carryover::Action::Keep; bool added = false; size_t row = 0; };
        std::vector<Gate> gates;                                // 품질 관문을 걸 PID(계획 줄 차례)
        // follow(DF-RL2) — 움직인 줄의 PID 와 보고 `shared[]` 자리 · 그 PID 가 옮긴 나눔 절점. 되읽기가 이웃 요소(움직이지 않는 PID 의 격자 요소)의
        // 뒤집힘 · 몫을 잰다
        struct Follow { long long pid = 0; size_t entry = 0; std::set<int> nodes; };
        std::vector<Follow> follow;
        std::set<long long> movingPids;                         // transform · morph 로 옮긴 PID 전부(이웃이 아니다)
        // geometric(DF-RL2) — 다시 쓴 세트의 기대 멤버(종류 · 번호 → 번호 오름차순 · SEGMENT 는 넷씩 이은 N1 ~ N4) · 다시 이은 참조가 있었나
        std::map<std::pair<std::string, int>, std::vector<long long>> setMembers;
        bool rebound = false;
        newcontacts::Expect contacts;                           // 새 파트가 물려받은 접촉(DF-RL3 (e)) — 쓴 덱의 접촉 · 파트 세트 카드
        std::vector<newcontacts::VelocityGiven> velocity;       // 새 파트에 건 이웃의 초기 속도
    };
    CarryExpect carry_;

    // Counters
    int replacedParts_;
    int squeezedParts_;
    int restackedParts_;
    int bentParts_;
    int indentedParts_;
    int formStrainParts_;
    int tet10ConvertedCount_;
    int hex20ConvertedCount_;
    int quad8ConvertedCount_;
    int tria6ConvertedCount_;
    int warpageParts_;

    // Element stresses (for bend, indent, warpage prestress modes)
    std::map<int, StressTensor> elementStresses_;

    // Warpage state
    mutable bool warnedExtrapolation_;
    mutable double deflSign_;

    // Quadratic element conversion data
    std::map<int, std::array<int, 10>> tet10Elements_;  // elemId → 10-node connectivity
    std::map<int, std::array<int, 20>> hex20Elements_;  // elemId → 20-node connectivity
    std::map<int, std::array<int, 8>> quad8Elements_;   // elemId → 8-node connectivity
    std::map<int, std::array<int, 6>> tria6Elements_;   // elemId → 6-node connectivity
    std::map<std::pair<int,int>, int> edgeMidNodeMap_;   // sorted(nA,nB) → midNodeId (persists across calls)
    std::map<int, int> solidSectionElforms_;     // SECID → target ELFORM for *SECTION_SOLID
    std::map<int, int> shellSectionElforms_;     // SECID → target ELFORM for *SECTION_SHELL
    std::map<int, int> tshellSectionElforms_;    // SECID → target ELFORM for *SECTION_TSHELL(elform 숫자 1 · 2 · 3 · 5 · 6 · 7 — G1-2)
    int tet10Elform_;                             // legacy (unused, kept for compat)

    // ★새 절점의 부모(사용자 결정 K23 · 2026-12-14) — convert 네 종류 · elform 올림 · refine · split 이 절점을 지을 때 부모(그 절점이 선 가장 작은 꼴의
    //   꼭짓점 — 모서리 두 끝 · 면 · 요소)와 지은 op 이름을 적는다. 처리가 끝날 때(noteOpFinished — 단독 op 은 writeOutput) applyNewNodeRefs 가 목록
    //   절점 세트 · *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 를 넓힌다(newnoderefs::expand — 그때 덱의 세트 · 앞 op 이 덧붙인 블록까지 · 뒤 op 이
    //   지을 세트는 보지 않는다 — 두 걸음과 같다). 예전엔 새 절점이 그 어디에도
    //   들지 않아(rc 0) 고정 면의 중간절점이 풀리고 덱에 적은 낙하 속도가 새 절점에 없었다(pyKooCAE 운영 시험 목록 K23)
    std::vector<newnoderefs::Born> born_;
    std::string bornOp_;                       // 지금 절점을 짓는 op 이름(글의 말머리)
    // weights — 부모마다 보간 가중(결정 B4 — 부모 안 보간 · parents 와 같은 차례 · 비면 고르게). 겹친 부모(퇴화 요소)는 가중을 더해 하나로
    void noteBorn(int id, std::vector<int> parents, std::vector<double> weights = {});
    // 기준 형상 카드(parser/FoamReference.h · 2026-12-25) — 줄이 있는 덩어리가 강체로 움직였으면 줄도 옮기고 새 절점은 부모로 보간한다. 이 실행이 지은
    //   절점의 부모를 쓰기까지 모아 둔다(옮긴 뒤의 부모 줄로 보간해야 차례와 상관없이 맞는다)
    std::vector<newnoderefs::Born> foamBorn_;
    bool hasFoamReference() const;             // 주 덱 · 인클루드에 그 카드가 있나
    void followFoamReference(const foamref::Snapshot& input);   // input — 고치기 전 덱(옮기기 전 자리)
    void applyNewNodeRefs();                   // noteOpFinished · writeOutput 이 부른다(넓힌 뒤 born_ 을 비운다 — 두 번 넣지 않는다)
    // ★Q1(12-20) — 새 절점마다 부모 꼴을 담는 덱 겉면(파트마다 한 번만 나온 면 · 셸은 그 요소)의 꼭짓점을 붙인다(세트 절점만으로 이룬 겉면 위인지)
    //   lumpParts 에 안쪽 꼭짓점이 있는 파트의 꼭짓점을 담는다(덩어리 세트 — 사용자 결정 G2)
    void attachParentFaces(std::vector<newnoderefs::Born>& born, std::map<int, std::vector<int>>& lumpParts) const;
    std::set<int> opaqueWarned_;               // 이 실행에서 이미 말한 매개변수(&) 세트(12-20 D3 — 실행에 한 번)
    // 절점 참조를 볼 덱 줄 묶음 — 주 덱 · 덧붙인 블록(addedStore 에 줄로 펼쳐 둔다 · 고칠 수 있다) · 펼치지 않은 인클루드(읽기만)
    std::vector<newnoderefs::Source> refSources(std::vector<std::vector<std::string>>& addedStore) const;
    // ★새 형상 op 의 경고 한 줄(사용자 결정 A4) — 원천 절점(지우기 전 · 그 op 이 바꾼 자리)이 목록 세트 · IV · SPC 줄에 있었으면 newNodes 개가 들지
    //   않았다고 말한다. before 는 op 앞에 잰 것(sourceRefs)
    void warnNewGeometry(const std::string& opName, size_t newNodes, const newnoderefs::SourceRefs& before);
    // ★고른 면(코너 넷 — 파트 pid 의 겉면)마다 그 면 모서리의 2차 중간절점(사용자 결정 D1 · 12-19) — 같은 실행의 앞 op 이 올린 요소(edgeMidNodeMap_)와
    //   덱의 2차 카드(20 절점 육면체 · 10 절점 사면체 · 8 · 6 절점 셸) 모두 — 두 걸음과 같다. 27 · 64 절점처럼 모서리 절점이 하나가 아닌 꼴은 넣지 않는다
    std::vector<std::vector<int>> faceMidNodes(const Mesh& mesh, int pid, const std::vector<std::array<int, 4>>& faces) const;

    // Refine dedup maps
    std::map<std::tuple<int,int,int,int>, int> faceCenterNodeMap_;  // sorted 4-tuple → nodeId
    std::map<std::pair<std::pair<int,int>, int>, int> edgeThirdNodeMap_;  // (sorted(nA,nB), idx) → nodeId
    // 1:3 면 안 절점(2026-12-22) — 사각 면의 넷 · 삼각 면의 무게중심. 멤버라야 `target_pids` 가 PID 마다 부르는 사이에도 두 파트가 나눠 쓰던 면의
    //   절점이 하나다(전엔 사각 면 표가 applyRefine 지역 변수라 그 면에 겹친 절점 넷 — 두 파트가 그 자리에서 떨어졌다)
    std::map<std::pair<std::tuple<int,int,int,int>, int>, int> faceInteriorNodeMap_;  // (sorted 4-tuple, 정본 차례의 자리) → nodeId
    std::map<std::array<int,3>, int> triCenterNodeMap_;  // sorted 3 → nodeId
    // refine 이 끝난 덱에서 할 말(2026-12-23) — PID · op 마다 나눠 부르므로 쓰기 앞에 한 번(warnRefineResult). 쪼갠 부모 → ratio ·
    //   사면체 자식이 생긴 PID(재질축 — `_ORTHO` 요소는 뺀다)
    std::unordered_map<int, int> refinedParents_;
    std::set<int> refinedTetPids_;
    // ★응집 솔리드(*SECTION_SOLID ELFORM ±19 ~ ±22)를 면 방향으로만 쪼갠 부모(2026-12-23 · 사용자 결정 「면 방향으로만 나눈다」)
    std::set<int> refinedLayers_;
    // 파트 → 섹션의 ELFORM(shell 이면 *SECTION_SHELL · 아니면 *SECTION_SOLID — 같은 실행의 elform · 덧붙인 블록 · 인클루드까지). 섹션을 못 읽었는데
    //   (없음 · 매개변수) 재질이 *MAT_COHESIVE_* 인 파트는 cohesiveMat 에
    std::map<int, int> partElforms(const std::set<int>& pids, bool shell, std::vector<int>& cohesiveMat) const;
    int partElformNow(int pid, bool shell) const;   // 한 파트의 것(모르면 0)
    // pids 가운데 응집 솔리드 파트 — 섹션을 못 읽으면(없음 · 매개변수) *MAT_COHESIVE_* 재질로 알고 그 PID 를 byMaterial 에 담는다
    std::set<int> cohesiveParts(const std::set<int>& pids, std::vector<int>& byMaterial) const;
    // ★2차 꼴이 없는 요소식의 파트(응집 · ALE · 음향 · 2차원 셸 · 사용자 정의 · 2026-12-23) — 짚어 적었으면(named) errorMessage_ · true, 모든 파트면 그 파트와
    //   까닭을 keep 에 담는다(그대로 둔다). target 은 줄 ELFORM(2차원 8 절점 55 는 2차원 파트에 준다). convert · elform 이 같이 쓴다
    bool firstOrderOnlyRefused(const std::string& who, const std::set<int>& pids, bool named, bool shell, int target, std::map<int, std::string>& keep);
    // 섹션이 2차 ELFORM 이 아닌데 뒤 절점(N5 ~ N8)이 모서리 가운데에 있지 않은 셸을 든 파트 → 까닭(2026-12-26) — 두께 셸을 8 절점 셸로 적은 덱의 윗면 코너다.
    //   2차 ELFORM 을 주면 그 절점이 중간절점으로 읽힌다. 짚어 적은 파트면 errorMessage_ · true, 아니면 keep 에 담는다(위와 같다)
    bool shellMidsOffRefused(const std::string& who, const std::set<int>& pids, bool named, std::map<int, std::string>& keep);
    // ★차수 올림이 다시 쓸 이웃의 중간절점(2026-12-24 · 사용자 결정) — 대상 요소(EID, 코너)의 모서리를 이미 2차인 이웃(주 덱 · 인클루드)이
    //   쓰고 있으면 그 중간절점. 모서리는 절점 번호로만 맞춘다. 이웃끼리 다르면 작은 번호를 쓰고 둘째를 other 에 담는다
    struct NeighborMids {
        struct Mid { int mid = 0, other = 0; };
        std::map<std::pair<int, int>, Mid> at;   // 정렬한 코너 쌍 → 이웃의 중간절점
        std::map<std::pair<int, int>, int> off;  // 정렬한 코너 쌍 → 이웃이 중간절점 칸에 적었지만 그 모서리의 것이 아닌 절점(1/4 ~ 3/4 밖)
        size_t unknown = 0;                      // 중간절점의 차례를 모르는 이웃(27 · 64 절점 …)의 수
        int firstUnknown = 0;
    };
    NeighborMids neighborMids(const std::vector<std::pair<int, std::vector<int>>>& targets);
    // 새 중간절점을 짓기 전에 있는 것을 찾는다 — 차수 올림(convert · elform)과 1:2 refine 이 같이 쓴다(2026-12-26)
    struct MidReuse {
        NeighborMids nbr;
        size_t reused = 0, twins = 0, stray = 0;
        std::string firstTwin, firstStray;
    };
    int reuseMidNode(MidReuse& r, int nA, int nB);                 // 그 모서리의 중간절점 — 이 실행이 지은 것이나 이웃의 것(없으면 0)
    void sayMidReuse(const std::string& who, const MidReuse& r);   // 다시 쓴 수 · 이웃끼리 서로 다른 모서리
    const std::vector<Mesh>& includeMeshes();             // 요소가 든 인클루드의 메시(절점 자리는 비운다 — inclNodes_ 에 있다) · 처음 부를 때 한 번 읽는다
    std::shared_ptr<std::vector<Mesh>> includeMeshes_;
    void warnLooseMidNodes(const std::string& who, const std::map<int, std::string>& keep);   // 그대로 둔 파트와 맞닿은 면의 새 중간절점 수
    // ★쪼갠 요소의 면을 절점으로 적은 세그먼트(*SET_SEGMENT · *LOAD_SEGMENT …)를 자식 면으로(2026-12-23 · 사용자 결정 「면도 같이 나눈다」 · 규칙은
    //   refinesegs::split) — applyNewNodeRefs 처럼 처리가 끝날 때(단독 op 은 쓰기 앞) 부른다. 주 덱 · 덧붙인 블록만 고치고 말은 warnRefineResult 가 낸다
    void applyRefineSegments();
    std::vector<refinesegs::Cut> segmentCuts_;   // 아직 세그먼트를 보지 않은 부모
    refinesegs::Report segmentReport_;
    // 쪼개지 않은 요소(다른 ratio 로 쪼갠 이웃까지)가 쪼갠 모서리를 나눠 쓰면 — 매달린 절점 — [WARN] 한 줄 · AOPT 0 인 이방성 재질의 사면체 자식이면 한 줄
    void warnRefineResult();

    // Elform downgrade tracking
    std::set<int> downgradeElementIds_;  // Element IDs that need downgrade (quadratic→linear)

    // Disconnect: element connectivity rewrite (CZM/MEFEM modes)
    std::map<int, std::array<int,8>> modifiedElementNodes_;  // solid elemId → new nodeIds
    // 2차 솔리드(20 절점 육면체 · 10 절점 사면체)의 새 **전체 절점**(덱 차례 — 코너 + 중간절점) — disconnect 가 붙은 면의 중간절점까지
    // 나눌 때(2026-12-04 · 「2차 · 두께 셸 기존 결함」), convert tet10 이 옛 차례를 바로잡을 때(2026-12-22). 쓰기는 Card 1 을 두고 절점 줄만
    // 이것으로 바꾼다(맨 카드 · `_H20` 변형 모두)
    std::map<int, std::vector<int>> modifiedSolidAllNodes_;
    // ★`_ORTHO` 의 A · D 의 지금 값(2026-12-04 · 「형상과 함께 돌린다」) — 옮기는 op 이 요소의 국소 회전으로 돌린 두 줄. 주 덱 요소와 앞 op 이 더한
    //   변형 자식 모두(EID → A 줄 · D 줄)이고, 여기 없으면 덧카드 원문 그대로다. 읽을 때는 variantExtra, 새 요소에 물려줄 때는 inheritVariant 를
    //   지난다(2026-12-23 — 예전엔 baseMesh_ 의 덧카드에 적어 strip 이 메시를 다시 읽으면 잃었다)
    std::unordered_map<int, std::array<std::string, 2>> orthoNow_;
    std::vector<std::string> variantExtra(int eid) const;
    void inheritVariant(int child, int from);
    int variantRoot(int eid) const;
    std::set<int> bareAgain_;   // 옵션 카드였다가 앞 단계가 옵션을 뗀 것 — disconnect full(같은 번호의 맨 요소로 다시 넣는다) · elform 내림(변환 · 절점 수 옵션)
    void forEachOrtho(const std::function<void(int, const std::array<int, 8>&, const Mesh::ElementVariant&)>& f) const;   // 살아 있는 `_ORTHO` 솔리드
    // op 이 절점을 옮기기 전 `_ORTHO` 요소 코너의 지금 좌표(찍기)와, 옮긴 뒤 그 찍기로 돌리기 — bend · warpage 가 쓴다
    std::unordered_map<int, Vector3D> orthoSnapshot() const;
    // squeeze · indent 본체 — 감싸는 applySqueeze · applyIndent 가 `_ORTHO` A · D 를 돌린다(2026-12-04 · δ6a 설계 「권고대로 모두」)
    bool applySqueezeImpl(const SqueezeOperation& op, double E, double nu);
    bool applyOffsetImpl(const OffsetOperation& op, double E, double nu);
    bool applyReplaceImpl(const ReplaceOperation& op, double E, double nu, const std::string& configDir);
    bool applyIndentImpl(const IndentOperation& op, double E, double nu);
    void rotateOrthoSince(const std::unordered_map<int, Vector3D>& before, const char* opName);
    bool applyBendImpl(const BendOperation& op, double E, double nu, const std::string& configDir);
    bool applyWarpageImpl(const WarpageOperation& op, double E, double nu, const std::string& configDir);
    std::map<int, std::array<int,4>> modifiedShellElementNodes_;  // shell elemId → new nodeIds
    std::set<int> periSectionIds_;  // Section IDs to convert to *SECTION_SOLID_PERI

    // IGA include files
    struct IGAFile { std::string fullpath; std::string basename; std::string content; bool inDeck = true; };   // inDeck 이 거짓이면 산출 덱이 끌어오지 않는다(격자 후보)
    std::vector<IGAFile> igaFiles_;
    int igaCount_ = 0;
    struct IGABox { int pid; Vector3D lo, hi; };
    std::vector<IGABox> igaBoxes_;   // 감쌀 때의 자리 — 쓰기 전에 그대로인지 본다
    bool igaScan_ = false;   // 격자 후보를 이미 냈다

    std::string errorMessage_;

    // Dynamic relaxation
    bool dynamicRelaxation_;
    bool dynainEmbed_;

    // 옮길 수 있는 죽은 PID 참조를 실제로 옮길 때 쓰는 값들
    struct PidRefMigrateCtx {
        bool isMerge = false;                     // merge 는 새 PID 가 하나뿐이라 층 선택이 없다
        std::vector<int> newPids;                 // restack: 층 PID(적층 축 최소측부터), merge: 새 PID 하나
        std::vector<std::string> layerEtypes;     // 층별 solid|tshell|shell
        std::vector<double> layerLo, layerHi;     // 층별 적층 축 범위
        int axis = -1;                            // 0=X 1=Y 2=Z
        double tol = 0.0;                         // 적층 축 비교 허용 오차
    };
    // 옮길 수 있는 참조를 실제로 옮긴다(세트 전 층 확장·tied 층 선택·세트 복제).
    // rawLines_ 를 그 자리에서 고치고, 옮긴 줄 번호를 handled 에, 보고할 내용을 moved 에 담는다.
    void migrateDeadReferences(const std::set<int>& deadPids,
                               const PidRefMigrateCtx& ctx,
                               std::set<size_t>& handled,
                               std::vector<PidRefFinding>& moved);
    // 절점 칸에 실수 꼴로 적은 지운 번호(`17.0`)를 그 정수로 고쳐 적는다 — 아래 걸음들이 정수로 적은 카드와 똑같이 옮기고 말한다
    void plainDeadNodeIds(const std::set<int>& deadNodes);
    // restack 이 지운 중간면 노드를 좌표가 똑같은 새 층 노드로 바꾼다(*SET_NODE_LIST 만).
    // subst 는 '좌표가 tol 안에서 딱 하나 일치' 로 확정한 것만 담는다 — 애매하면 옮기지 않는다.
    void migrateDeadNodeSets(const std::map<int, int>& subst,
                             std::set<size_t>& handled,
                             std::vector<PidRefFinding>& moved);
    // 이관하지 못하고 남은 '지운 노드를 가리키는 자리' 를 실제로 정리한다.
    // LS-DYNA 는 세트에 정의되지 않은 노드가 있으면 하드 에러로 멈춘다(현장 실측 Error 10233 —
    // 이 문구는 R16 매뉴얼 세 권 어디에도 없어 매뉴얼 근거로는 쓸 수 없다). 남겨 두면 안 된다.
    // subst 에 있는 노드는 지우지 않고 그 자리에서 새 층 노드로 바꾼다 — 옮길 수 있는데도
    // 줄을 지우면 하중·초기속도가 조용히 사라진다(모델이 달라진다).
    // ★보간 구속(ITYP 1)의 독립 절점 세트에서 빠질 절점(같은 자리의 새 절점으로 옮기지 못하는 것)이 있으면 errorMessage_ 에 카드 · 세트 · 절점 목록을 적고
    //   거짓을 준다 — 「세트로 적은 경우도 절점을 빼지 않고 파일을 쓰지 않는다」(사용자 결정 12-22 · 예전엔 세트에서 말없이 빼고 rc 0)
    bool interpolationSetsKept(const std::string& opName, const std::set<int>& deadNodes, const std::map<int, int>& subst);
    void cleanupDeadNodeRefs(const std::set<int>& deadNodes,
                             const std::map<int, int>& subst,
                             std::set<size_t>& handled,
                             std::vector<PidRefFinding>& moved);
    // 죽은 PID/EID/노드를 가리키는 카드를 3축으로 훑어 pidRefFindings_ 에 모으고 콘솔에 요약한다.
    // skip 에 든 줄은 이미 옮긴 자리라 다시 보고하지 않고, moved 는 같은 보고에 섞어 준다.
    void scanDeadReferences(const std::string& opName,
                            const std::set<int>& deadPids,
                            const std::set<int>& deadEids,
                            const std::set<int>& deadNodes,
                            const std::vector<int>& newPids,
                            const std::set<size_t>& skip,
                            std::vector<PidRefFinding> moved);
    // 덱과 인클루드의 *PARAMETER 블록 — `&변수` 로 적은 번호 칸의 값을 얻을 때
    std::vector<std::string> parameterLines() const;
    std::vector<std::string> includedParams_;   // 자기 구현으로 덱을 쓰는 경로가 넘긴 인클루드의 것
    std::set<int> looseMassNodes_;              // 자기 구현으로 덱을 쓰는 경로가 넘긴 것(`setLooseMassNodes`)
    // 찾은 것을 pidRefFindings_ 에 담고 콘솔에 요약한다(스캔이 없을 때도 쓴다)
    void reportPidRefFindings(const std::string& opName,
                              std::vector<PidRefFinding>& found,
                              const std::set<int>& deadPids,
                              const std::vector<int>& newPids);
    // 접촉 상대측(STYP,ID)의 노드를 모아 적층 축 최소·최대를 돌려준다. 못 읽으면 false + 이유
    bool pidRefSideAxisRange(int styp, int id, int axis,
                             double& lo, double& hi, std::string& why) const;
    // 상대측 범위 [lo,hi] 가 층 하나로만 정해지면 그 층 번호, 아니면 -1 + 이유
    int pidRefPickLayer(const PidRefMigrateCtx& ctx, double lo, double hi, std::string& why) const;
    // 이관이 고친 줄(줄 인덱스 → 대체 줄들, 빈 벡터는 삭제). 스캔이 끝난 뒤에 rawLines_ 에 반영한다 —
    // 스캔과 보고가 쓰는 줄 번호는 이관 전 덱 기준이어야 하기 때문이다.
    std::map<size_t, std::vector<std::string>> pidRefRewrites_;
    void applyPidRefRewrites();
    // rawLines_ 에서 *SET_* SID 를 훑어 maxSetId_ 를 채운다(loadBaseModel 과 단독 경로 공용)
    void initMaxSetIdFromRawLines();
    // 주 덱의 인클루드 닫힘을 읽어 incl_ 에 들고, 못 본 자리를 **한 번** 말한다(두 로더 공용).
    void readIncludeClosure();
    // 멤버 커서(NODE·ELEM·PART·SECTION·MAT·SET)를 인클루드 파일마다 주 덱과 같은 규칙으로 센 값 위로 올린다.
    void raiseMaxIdsOverIncludes();
    void raiseMaxIdsBy(const std::vector<std::string>& lines);   // 줄 묶음 하나(인클루드 파일 · 매개변수로 적은 카드의 값 판)만큼
    // 같은 스캐너를 인클루드 파일마다 돌린 최대값(인클루드가 없으면 0) — op 안에서 따로 세는 지역 커서용.
    // 이 실행이 덧붙인 덱(`addedDecks_`)도 센다(2026-11-08).
    int inclMax(const std::function<int(const std::vector<std::string>&)>& scan, bool solved = true) const;
    // 같은 스캐너를 같은 실행의 앞 op 이 덧붙인 카드(addedKeywordBlocks_ — offset 의 tied 세트 · 접촉, restack 의 세트 …)에 돌린 최대값(없으면 0 ·
    //   δ8a M16) — load · contact · boundary · rbe · cnrb2solid · matswap 의 지역 번호 커서가 그 카드의 번호를 다시 내지 않게
    int addedMax(const std::function<int(const std::vector<std::string>&)>& scan) const;
    std::vector<std::string> addedLines() const;                 // 그 카드를 줄로
    std::set<int> curveIdsInUse(std::string& unknown) const;     // 이 실행의 덱이 쓰는 곡선 번호 — 주 덱 · 인클루드 · 앞 op 이 더한 카드(curveIds)
    // 덱 머리에 넣을 $ KOOREMAPPER-PIDREF 블록(발견이 없으면 빈 문자열)
    std::string buildPidRefHeaderBlock() const;
    std::vector<PidRefFinding> pidRefFindings_;
    std::string pidRefPolicy_ = "strict";
    bool strictNoWrite_ = false;   // `--strict-no-write` — strictNoWriteRefusal
    bool placed_ = false;          // processPlacedReferences 안 — 보고 글이 층이 아니라 새 조각을 말한다
    // offset 다층(material_cards)의 둘째 층부터 — 첫 층이 정한 방향을 물려받는다(원천이 앞 층의 닫힌 솔리드라 ±normal 의 평균이
    //   정해지지 않는다 · 2026-12-03). lastOffsetDir_ 은 applyOffset 이 마지막으로 쓴 방향
    bool inheritOffsetDir_ = false;
    Vector3D lastOffsetDir_;
    // offset 이 마지막으로 돌출한 층의 윗면(원천 면 차례 · 감김 그대로 — 2026-12-04 · 리뷰 9). 다층(material_cards)의 둘째 층부터는
    //   앞 층 솔리드의 바깥면을 다시 45° 로 거르지 않고 이 면에서 돌출한다(num_layers 와 같은 뜻 · 설명서 §22)
    std::vector<ShellElement> offsetTopSurface_;
    // ★2차 offset(2026-12-04 · 사용자 결정 「중간절점까지 잇는다」) — 원천이 20 절점 육면체(`_H20` · ELFORM 23 …)면 돋는 층도 20 절점으로
    //   짓고 붙는 면의 중간절점을 나눠 쓴다. 모서리(코너 번호 짝) → 중간절점: 원천 2차 솔리드의 모서리와 지은 층의 모서리(다층의 다음 층이
    //   아랫면 중간절점을 여기서 찾는다). offsetSecondOrder_ 는 앞 층이 2차로 지어졌나(다층 material_cards)
    std::map<std::pair<int, int>, int> offsetEdgeMid_;
    bool offsetSecondOrder_ = false;
    // 지은 2차 솔리드 — addedElements_ 의 EID → 덱 차례 전체 절점(20). 쓰기가 두 줄 꼴(EID PID / N1-N10 / N11-N20)로 쓴다
    std::map<int, std::vector<int>> addedSolidAllNodes_;
    std::map<int, Vector3D> offsetTopNormals_;    // 그 윗면 절점이 물려받을 국소 법선(앞 층이 국소 법선으로 돌출했을 때)
    std::map<int, Vector3D> lastSourceNormals_;   // 이번 국소 법선 돌출이 원천 절점에 쓴 법선(면 감김 쪽)

    // Restack helpers
    int detectExtrusionAxis(const std::vector<const Element*>& elems) const;
    double getAxisCoord(const Vector3D& v, int axis) const;
    void setAxisCoord(double& x, double& y, double& z, int axis, double val) const;

    // IGA helpers
    int findPartMid(int pid) const;
    std::string extractMaterialBlock(int origMid, int newMid, int fileFw) const;
    std::string generateIGAContent(int newId, int newSec, int newMid, int fepid,
        double xmin, double xmax, double ymin, double ymax, double zmin, double zmax,
        double rr, double rs, double rt,
        double offR, double offS, double offT,
        int ir, int styp, double tollg,
        int pr, int ps, int pt,
        int nisr, int niss, int nist,
        const std::string& matBlock, const std::string& eosid, const std::string& tmid, int fw) const;
    struct IGASource { std::string eosid, tmid; std::vector<std::string> addOns; };   // 원 파트의 재질 말고 딸린 것
    IGASource igaSource(int pid, int mid) const;
    std::vector<std::string> igaPartRefs(int pid) const;
    std::set<int> igaElements(int pid, std::vector<Element>& solids, size_t& others) const;
    void igaBox(const std::set<int>& nodeIds, Vector3D& lo, Vector3D& hi) const;
    bool igaBoxesRefused();
    void igaShapeNotes(int pid, const std::vector<Element>& solids, size_t others);   // 형상 점검과 부피를 말한다

    // Warpage helpers
    bool validateWarpageOperation(const WarpageOperation& op, const std::string& configDir);
    // 초기 응력(prestress 모드) — 이 처리의 요소 결과를 results 에 담는다(솔리드는 중면에서 잰 z · 셸은 T = ±1 · B17).
    //   셸 두께를 *SECTION_SHELL 에서 못 찾으면 false + errorMessage_
    bool calculateWarpagePrestress(const WarpageOperation& op,
                                   const class WarpageGrid& grid,
                                   double dataBboxXmin, double dataBboxXmax,
                                   double dataBboxYmin, double dataBboxYmax,
                                   double unitScale,
                                   int axis1, int axis2, int deflAxis,
                                   double E, double nu,
                                   std::vector<ElementResult>& results);
    double getUnitScale(const std::string& unit) const;
    void parseAxes(const std::string& plane,
                  const std::string& deflAxis,
                  int& axis1, int& axis2, int& deflection) const;
    void validateWarpageResults(const WarpageOperation& op, const class WarpageGrid& grid) const;
    void exportStressDistribution(const std::string& filename) const;
    Vector3D getNodePosition(int nid) const;
    // ★지금 자리(δ8a M7 · 2026-12-05) — 더한 절점은 addedNodes_(앞 op 의 옮김은 제자리에 적는다 · 쓰기도 그것을 쓴다), 주 덱 절점은
    //   modifiedNodePositions_(앞 op 이 옮겼으면) → 원 자리. 자리를 읽는 op 은 모두 이것으로 읽는다 — 예전엔 여러 op 이 주 덱 원 자리만 읽어
    //   앞 op 의 옮김이 사라지거나(squeeze→squeeze · rc 0) 새 절점이 옛 자리에 지어졌다(fillet → split · refine · convert · disconnect).
    //   없는 번호면 false
    bool curNodePos(int nid, Vector3D& p) const;
    bool deckNodePos(int nid, Vector3D& p, bool* original = nullptr) const;   // 인클루드를 빼고 — 겹친 번호도 적지 않는다(찍기 · original — 옮기지 않은 덱 자리)
    mutable std::unordered_map<int, size_t> addedNodeIdx_;   // curNodePos 의 더한 절점 자리 — addedNodes_ 는 늘기만 한다(쓰기가 지운 절점을 뺄 때 이 표도 비운다)
    mutable size_t addedNodeIdxSeen_ = 0;

    /** 만든 HEX8 이 뒤집혔으면 **상·하 절점을 맞바꿔** 바로 세운다.
     *
     * 왜 재서 고치나 (실측 2026-10-05). 압출 코드가 "감김을 뒤집을까" 를 `direction` 의
     * **우세 성분 부호**로 짐작했다 — 면 감김을 보지 않으므로 입력 감김이 바뀌면 조용히
     * 뒤집힌다. 공용 면 테이블의 감김을 바깥으로 일관시키자 `offset` 이 **음의 야코비안
     * 100개**를 냈다. 짐작을 없애고 `Validator` 와 **같은 잣대**로 재서 고치면 입력 감김이
     * 무엇이든 결과가 바로 선다. 0-3 과 4-7 을 맞바꾸면 기하는 그대로이고 부호만 뒤집힌다
     * (TRIA3 축퇴 패턴 `n3==n2, n7==n6` 도 보존된다). */
    void uprightHex(AddedElement& elem);

    // Post-fillet Laplacian smoothing: relax interior nodes
    void laplacianSmoothInterior(const std::vector<int>& pids, int iterations);

    // Post-fillet Jacobian fix: split negative-J HEX8 → TET4 or remove
    // 거절(강체 · *PART_INERTIA 파트의 새 파트 · 원 *PART 를 못 찾음)이면 errorMessage_ · false
    bool fixNegativeJacobianElements(const std::vector<int>& pids);
    // ★fillet 이 변환 옵션 육면체(`_H8TOH20` · `_H8TOH27` · `_H8TOH64`)를 나눈 사면체 자식(`_TET4TOTET10`)을 새 파트 · 섹션으로 옮긴다
    //   (2026-12-05 · 사용자 결정 「새 파트 · 섹션으로 옮긴다」 · 번호 「가장 큰 번호 다음 · <원 제목>_TET10」) — 원 PID 마다 새 PID · SECID(덱에서
    //   가장 큰 번호 다음) · ELFORM 17 섹션(원 섹션 Card 1 사본) · *PART 는 원 블록 사본(제목 뒤 _TET10 · PID · SECID 만 새 번호). 원 파트가
    //   강체 · *PART_INERTIA 면 rc 1(사용자 결정 F2-1). tetIds — 이번 고침이 지은 사면체 EID
    bool moveFilletTetsToNewParts(const std::vector<int>& tetIds);
    std::map<int, std::pair<int, int>> filletTet10Part_;
    // ★G5(2026-12-05 · 사용자 결정 (라)) — 사면체 자식을 옮긴 원 PID 를 가리키는 카드에 새 PID 를 「더한다」: 파트 세트(LIST · COLUMN)에 더하고, 접촉
    //   Card 1 의 파트 직접 지정(STYP 3)은 {원 PID, 새 PID} 의 새 파트 세트로(STYP 2), 그 밖의 직접 참조 · *INCLUDE 는 $ KOOREMAPPER-PIDREF 에
    //   적어 pid_refs(strict 기본)면 덱을 쓴 뒤 rc 1. restack · merge 의 규칙(migrateDeadReferences · scanDeadReferences)과 글 · 동작은 따로다
    void filletPidRefs(const std::map<int, int>& origToNew);   // 원 PID → (새 PID · 새 SECID) — 한 실행의 fillet 여럿이 같은 새 파트를 다시 쓴다

    // Offset operation helpers
    void extractSourceSurface(int sourcePid, std::vector<ShellElement>& surfaceShells);
    // 솔리드(부피 요소) 원천의 바깥면 가운데 바깥 법선이 dir 과 같은 쪽(45° 안)인 면만 남긴다(D13). 셸 · 표면 원천 면은 그대로 둔다.
    // 솔리드 면이 있는데 하나도 안 골라지면 false + errorMessage_. fromAverageNormal — dir 이 ±normal 의 평균 법선이면 솔리드 바깥면이
    // 닫혀 그 평균이 정해지지 않을 때(면적 가중 바깥 법선 합 / 면적 합 < 1e-3) false + errorMessage_(2026-12-03 · D13 사용자 결정)
    // 이번 offset 돌출의 윗면을 offsetTopSurface_ 에(다층의 다음 층 원천 · 2026-12-04)
    void rememberOffsetTop(const std::vector<ShellElement>& source, const std::vector<AddedElement>& made);
    // 2차 offset — 원천 파트가 2차 솔리드면 그 모서리 중간절점을 offsetEdgeMid_ 에 담고 true(20 절점 육면체가 아니거나 1차와 섞였으면
    // errorMessage_ 와 함께 false · 2차가 아니면 secondOrder = false) · 지은 HEX8 을 20 절점으로(addedSolidAllNodes_)
    bool offsetSecondOrderSource(int sourcePid, bool& secondOrder);
    void offsetMakeSecondOrder(const std::vector<AddedElement>& made, const std::vector<ShellElement>& source);
    std::map<int, Vector3D> offsetNodeNormals(const std::vector<ShellElement>& surface, bool fromLayerTop);
    bool selectSolidFacesAlong(int sourcePid, std::vector<ShellElement>& surface, const Vector3D& dir, bool fromAverageNormal);
    Vector3D parseOffsetDirection(const std::string& direction,
                                  const std::vector<ShellElement>& surface);
    void extrudeToSolid(const std::vector<ShellElement>& surface,
                       const Vector3D& direction,
                       double thickness, int numLayers,
                       int newPid, int newSecid);
    // Overload for dual offset prestress (returns elements)
    void extrudeToSolid(const std::vector<ShellElement>& surface,
                       const Vector3D& direction,
                       double thickness, int numLayers,
                       int newPid, int newSecid,
                       std::vector<AddedElement>& outElements);
    // Overload for local normals (per-node directions)
    void extrudeToSolid(const std::vector<ShellElement>& surface,
                       const std::map<int, Vector3D>& perNodeDirections,
                       double thickness, int numLayers,
                       int newPid, int newSecid);
    // Overload for variable thickness (per-node thickness + optional directions)
    void extrudeToSolid(const std::vector<ShellElement>& surface,
                       const Vector3D& direction,
                       const std::map<int, double>& perNodeThickness,
                       int numLayers,
                       int newPid, int newSecid);
    // Overload for BOTH local normals AND variable thickness
    void extrudeToSolid(const std::vector<ShellElement>& surface,
                       const std::map<int, Vector3D>& perNodeDirections,
                       const std::map<int, double>& perNodeThickness,
                       int numLayers,
                       int newPid, int newSecid);
    void extrudeToTShell(const std::vector<ShellElement>& surface,
                        const Vector3D& direction,
                        double thickness, int numLayers,
                        int newPid, int newSecid);
    void createOffsetShell(const std::vector<ShellElement>& surface,
                          const Vector3D& direction,
                          double offset,
                          int newPid, int newSecid,
                          double shellThickness);
    Vector3D computeElementNormal(const ShellElement& shell);
    Vector3D computeShellNormal(const ShellElement& shell);
    Vector3D computeAverageNormal(const std::vector<ShellElement>& shells);
    std::map<int, Vector3D> computePerNodeNormals(const std::vector<ShellElement>& shells);
    std::map<int, double> computePerNodeThickness(const std::vector<ShellElement>& surface,
                                                   const std::string& formula, double baseThickness);
    void filterSurfaceByRegion(std::vector<ShellElement>& surface, const RegionSelection& region);
    Vector3D computeFaceCentroid(const Element& elem, int faceIndex);
    Vector3D computeElementCenter(const Element& elem) const;
    Vector3D computeOutwardNormal(const Element& elem, int faceIndex);
    bool isTria3(const ShellElement& shell);
    bool isElementInverted(const Element& elem);
    double computeJacobian(const Element& elem, double r, double s, double t);
    int getNextPartId();
    int getNextSectionId();
    int getNextMaterialId();
    void insertMaterialCard(const std::string& materialCard, int actualMid);
    void createPartKeyword(int pid, int secid, int mid, const std::string& title);
    void createSectionSolid(int secid, int elform = 1);
    void createSectionTShell(int secid, int elform);
    void createSectionShell(int secid, double thickness);
    std::string formatPartBlock(int pid, int secid, int mid, const std::string& title);
    std::string formatCzmSectionBlock(int secid);
    std::string formatSectionBlock(int secid);
    std::string formatTshellSectionBlock(int secid, double thickness);
    std::string formatShellSectionBlock(int secid, double thickness);
    void applyConnectionTied(const std::vector<ShellElement>& sourceSurface,
                            const std::vector<AddedElement>& offsetElements);
    void applyConnectionCZM(const std::vector<ShellElement>& sourceSurface,
                           std::vector<AddedElement>& offsetElements,
                           const OffsetOperation& op, int layerSecid);
    bool sectionIdTaken(int secid, bool guess) const;
    int materialIdUse(int mid) const;                                                     // 2 쓰는 번호 · 1 그런지 모른다 · 0 없다
    bool offsetNumbersRefused(const OffsetOperation& op);                                 // 적어 준 번호 · 응집 재질 — 층을 짓기 전에
    int addCzmPart(const OffsetOperation& op, int layerSecid, const std::string& title);   // 응집 파트의 *PART · 섹션 · 재질 — PID 를 돌려준다
    void applyConnectionContact(const std::vector<ShellElement>& sourceSurface,
                               std::vector<AddedElement>& offsetElements,
                               int sourcePid, int newPid);
    bool applyMultiMaterialOffset(const OffsetOperation& op, double E, double nu);
    bool applyDualOffsetPrestress(const OffsetOperation& op, double E, double nu);
    void calculateDualOffsetPrestress(const std::vector<AddedElement>& refElements,
                                     const std::map<int, Vector3D>& deformedPositions,
                                     const MaterialModel& mat);
    void createCzmElementsForDualOffset(const std::vector<ShellElement>& sourceSurface,
                                       const std::map<int, int>& origToBottomNode,
                                       const OffsetOperation& op, int layerSecid);
    void addContactHint(int sourcePid, int offsetPid);

    // Utility
    std::set<int> getPartElementIds(int pid) const;
    std::set<int> getPartNodeIds(int pid) const;
    std::set<int> getPartExclusiveNodeIds(int pid) const;
    int parseNodeIdFromLine(const std::string& line) const;
    int parseElementIdFromLine(const std::string& line) const;
    // fw = 그 줄이 들어갈 섹션의 정수 칸 폭(8 / 10 / 20). 덱이 i10 인데 8 칸으로 쓰면
    // LS-DYNA 가 새 노드·새 요소를 통째로 다르게 읽는다(Vol_I 19342-19360).
    std::string formatNodeLine(int id, double x, double y, double z, int fw) const;
    // 옮긴 절점을 다시 쓸 때 붙일 TC · RC 칸 — 리더가 그 줄에서 읽어 둔 값을 섹션 칸 폭으로(둘 다 0 이면 빈 문자열, 11-07).
    std::string nodeConstraintTail(int nodeId, int fw) const;
    // 더한 절점의 *NODE 줄 — TC · RC 가 있으면 뒤 두 칸까지
    std::string formatAddedNode(const AddedNode& an, int fw) const;
    std::string formatElementLine(const AddedElement& elem, int fw) const;
    std::string formatShellElementLine(const AddedShellElement& elem, int fw) const;
    bool isCommentLine(const std::string& line) const;
    std::string formatTet10ElementLine(int eid, int pid, const std::array<int, 10>& nodes, int fw) const;
    std::string formatHex20ElementLine(int eid, int pid, const std::array<int, 20>& nodes, int fw) const;
    std::string formatQuad8ElementLine(int eid, int pid, const std::array<int, 8>& nodes, int fw) const;
    std::string formatTria6ElementLine(int eid, int pid, const std::array<int, 6>& nodes, int fw) const;
    // 요소 카드의 PID 칸(폭 fw · 쉼표 줄은 둘째 값). 못 읽으면 메시가 아는 PID 로 되돌린다 — 예전에는 -1 이 그대로 덱에 찍혔다.
    int partIdForCard(const std::string& line, int fw, int elemId) const;

    // 고정폭 칸에 안 들어가는 ID 를 만났나. `std::setw` 은 **자르지 않고 칸을 늘리므로**,
    // 그대로 두면 다음 칸을 침범한 덱이 rc=0 으로 나간다(실측: 8칸 덱에서 노드 16줄이
    // 엄격 재독 시 고유 9개로 뭉쳤다). 여기 기록해 두고 writeOutput 이 rc≠0 으로 받는다.
    mutable std::string widthOverflow_;
    void noteWidth(int v, int fw, const char* what) const;
    // 새 번호 커서 — `++커서` 대신 이것으로 낸다. 정수 상한이면 올리지 않고 `idOverflow_` 에 적는다(writeOutput 이 거절 · 2026-11-22)
    std::string idOverflow_;
    int bumpId(int& cursor, const char* what);
    int nextPartId();   // 새 파트 번호 — 이미 쓰는 번호(partIdInUse)를 건너뛴다
};

// 요소·파트의 **절대 참조**를 본다 — 요소가 없는 파트를, 파트가 없는 섹션·재질을 가리키나.
//
// ⚠ 왜 `ReferenceIntegrity.cpp` 가 아니라 여기인가 — 요소 카드의 **경계와 PID 칸**을 정하는
// 판정(`ecBuildIndex`)이 이 번역 단위에 있다. 그것을 베껴 가면 같은 판정이 둘이 되고, 둘이
// 갈리면 한쪽은 틀린 채로 초록이 된다(이 리포는 `*INCLUDE` 판정이 셋으로 갈려 이미 당했다).
// 베끼지 않으려고 검사를 판정 곁에 둔다.
//
// 강건성 원칙은 `validation/ReferenceIntegrity.h` 의 것과 같다 — 칸 뜻이 확실한 카드만 보고,
// 애매하면 `notChecked` 로 세고, ID 0 은 dangling 이 아니며, `*INCLUDE` 가 있으면 단정하지 않는다.
// solved — 번호를 `&변수` · `<식>` 으로 적은 카드의 값 판(`Closure::solved`). 그 섹션 · 재질도 정의로 센다
ReferenceReport checkElementPartReferences(const std::vector<std::string>& lines, const std::vector<std::string>& solved = {});

// ★격자 요소 카드(솔리드 · 셸 · 두께 셸 — 옵션 변형 · 2차 · COMPOSITE 까지)를 카드마다 한 번 — 정본 걸음(`ecBuildIndex` 와 같은 걸음)의
//   공개 창구(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」). 카드 경계는 `elementCardSpan`(2차 절점 수는 그 줄의 *PART ·
//   *SECTION_SOLID)과 COMPOSITE 층 카드(`compositePlyLine`)가 정한다 — 부르는 쪽이 토큰 · 줄을 직접 세지 않는다(예전엔 cnrb2spring ·
//   단독 merge · hfdamp · cclip 이 저마다 세어 COMPOSITE 를 거절하거나 층 줄 · ORTHO 방향 줄 · 2차 절점 줄을 요소로 읽었다).
//   줄 수를 확정할 수 없는 블록(모르는 옵션 · COMPOSITE 를 쌓은 꼴)은 데이터 줄마다 `onOpaque(줄, 키워드)`
struct ElementCardView {
    size_t line = 0;                              // Card 1 의 줄(lines 안 0-기반)
    const std::vector<size_t>* own = nullptr;     // 카드가 가진 데이터 줄 — Card 1 · 절점 줄 · 덧카드(COMPOSITE 는 층 줄)
    int eid = 0, pid = 0;
    ElemFamily family = ElemFamily::NONE;
    const std::string* keyword = nullptr;         // 블록 키워드(대문자 · 접미사 뗌)
    bool composite = false;                       // COMPOSITE 계열 — own 의 둘째 줄부터가 층 카드
    bool compositeLong = false;                   // `_COMPOSITE_LONG` — 층 카드 하나에 층 하나(`compositePlies`)
    int fw = 8;                                   // 그 블록의 정수 칸 폭
    std::vector<int> nodes;                       // 절점 칸의 0 이 아닌 번호(덱 차례 — 2차 솔리드는 중간절점까지 · 셸은 N5-N8 까지)
};
void forEachElementCard(const std::vector<std::string>& lines, const std::function<void(const ElementCardView&)>& onCard,
                        const std::function<void(size_t, const std::string&)>& onOpaque = {});

// PID → 그 파트 솔리드의 절점 수(섹션 ELFORM 이 20 · 27 … 절점일 때만) — 옵션 없는 `*ELEMENT_SOLID` 의 2차 카드가 몇 줄인지는 이것이 정한다(위 걸음과
// 같은 표 · 스스로 카드를 가르는 단독 merge 가 `elementCardSpan` 에 준다). 섹션이 그 줄들에 없으면 카드 꼴이 정한다(`SolidCardNodeCounter`)
std::map<int, int> partSolidNodeCounts(const std::vector<std::string>& lines);

// SECID → *SECTION_SOLID 의 ELFORM(빈 칸 · 음수는 0) — 한 키워드 아래 쌓인 묶음 · `_TITLE` 의 제목 줄 · 블록의 칸 폭까지. 덱을 흘려 읽는 쪽(cleanup-nodes ·
// extract-parts)은 섹션 블록만 모아 부른다
std::map<int, int> solidSectionElforms(const std::vector<std::string>& lines);

// ★절점 · 요소 번호를 두 번 정의했나(2026-11-08 · 사용자 결정) — 부르는 쪽이 합친 줄(주 덱 + 인클루드 닫힘)을 **같은 종류끼리** 본다.
//   리더(`KFileReader` → `Mesh::addNode` · `addElement` 의 `map[id] =`)는 같은 번호를 뒤 정의로 덮어 앞 정의를 **말없이** 잃는다 —
//   실측: 상자(절점 1~198 · 솔리드 1~100) 위에 battery 덱(절점 1~ · 셸 1~)을 끌어온 덱을 `info` 가 「Nodes 27558」로 세고 SECID · MID
//   겹침만 짚었다. 같은 종류의 번호가 둘이면 LS-DYNA 는 키워드 단계에서 멈춘다.
//   종류 — 절점(`*NODE` · 스칼라 절점 — Vol_I 214757 「unique relative to other nodes」) · 솔리드 · 셸 · 티쉘(카드 경계는 `ecBuildIndex`) ·
//   보 족(`*ELEMENT_BEAM` · `_DISCRETE` · `_SEATBELT` · `_PLOTEL` — null beam 때문에 서로 달라야 한다 · Vol_I 155977 · 157732 · 160300).
//   질량 · 관성처럼 「권장」인 족과 줄 수를 모르는 카드는 보지 않는다(오탐을 내지 않는다).
//   `damaged` — 같은 종류 안의 겹침. 겹친 블록과 처음 정의한 블록의 짝마다 한 건(개수 · 첫 번호 · 번호 범위) — 절점 수만큼 건수가 불지
//   않게. `crossFamily` — 족을 건너 같은 요소 번호(셸 1 · 솔리드 1): LS-DYNA 는 족마다 번호를 따로 두어 받지만 이 도구의 리더는 한 표로
//   합쳐 뒤 정의만 남긴다(단정하지 않는 알림 — rc · `--strict` 와 무관). 줄은 `lines` 안의 1-기반 번호다.
struct IdDuplicateReport {
    std::vector<DamagedCard> damaged;
    std::vector<DamagedCard> crossFamily;
    // 리더가 덮어 잃는 정의 수 — 절점(정의 수 − 서로 다른 번호 수) · 격자 요소(솔리드 · 셸 · 티쉘을 한 표로 — 리더가 그렇게 담는다)
    size_t nodeMerged = 0, elemMerged = 0;
    // 칸이 어긋나 두 읽기(고정폭 · 토큰)가 다른 번호를 낸 절점 줄 — 겹침을 단정하지 않고 센다
    int notChecked = 0;
};
// scope — 케이스(*CASE)마다 읽히는 카드. 서로 다른 케이스에서만 읽히는 두 정의는 `damaged` 에 들지 않는다. 주지 않으면 lines 에서 만든다
IdDuplicateReport checkNodeElementDuplicates(const std::vector<std::string>& lines, const CaseScope* scope = nullptr);

} // namespace KooRemapper
