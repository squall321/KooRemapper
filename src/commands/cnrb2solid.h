#pragma once
#include "parser/NewNodeRefs.h"
#include "cli/ConsoleOutput.h"
#include <functional>
#include <set>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/cnrb2solid]]

// Standalone: KooRemapper cnrb2solid config.yaml
int runCnrb2Solid(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);

// Core transform: operates on a raw K-file line buffer.
// maxNodeId/maxElemId/maxSecId/maxMatId/maxSetId/maxPartId are updated in place.
struct Cnrb2SolidConfig {
    std::vector<int> targetPids;   // empty = all CNRBs
    double E             = 200000.0;
    double PR            = 0.3;
    double RHO           = 7.85e-9;
    double radiusScale   = 0.999;
    int    numCircumNodes = 0;     // 0 = auto
    double innerRadiusRatio = 0.3;
    std::string axisDirection = "auto"; // auto|x|y|z
    double zTolerance    = 0.1;
    double rTolerance    = 0.5;
    // bolt head
    double headOffsetR   = 0.0;    // 0 = no head
    double headThickness = 2.0;
    std::string headPosition = "auto"; // auto|top|bottom|none
    std::string flatOf;            // 줄이 `flatten_includes` 로 펼친 덱이면 그 주 덱 경로 — 멈추는 글이 원래 파일의 줄을 말한다
};

// Returns number of CNRBs converted, or -1 on error.
// `maxContactId` — 덱(과 인클루드)의 기존 `*CONTACT_*_ID` CID 최대값. 새 tied 접촉의 CID 를 그 위로 낸다.
// `others` — 덱 밖의 줄 묶음(인클루드 · 같은 실행이 덧붙인 블록). 지울 PNODE 를 가리키는 카드를 여기서도 찾는다(12-21)
// `curPos` — 비지 않으면 줄에서 읽은 절점 자리 대신 이 자리(같은 assemble 의 앞 op 이 옮긴 자리 · δ8a M15)를 쓴다. 단독 명령은 비운다
int cnrb2solid_convert(std::vector<std::string>& lines,
                       const Cnrb2SolidConfig& cfg,
                       int& maxNodeId, int& maxElemId,
                       int& maxSecId,  int& maxMatId,
                       int& maxSetId,  int& maxPartId,
                       int& maxContactId,
                       KooRemapper::ConsoleOutput& console,
                       const std::function<bool(int, double&, double&, double&)>& curPos = {},
                       const std::vector<KooRemapper::newnoderefs::Source>& others = {});
// 마지막 -1 의 까닭(없으면 빈 글자 — 2026-12-19 · 검토 결정 Q5 의 「절점이 주 덱에 없다」)
const std::string& cnrb2solid_lastError();
// 마지막 cnrb2solid_convert 의 대상 CNRB 가 자리를 읽은 절점(절점 세트 · PNODE) — 단독 쪽이 겹친 번호(주 덱과 인클루드)를 본다(검토 결정 Q4)
const std::set<int>& cnrb2solid_lastReadNodes();
