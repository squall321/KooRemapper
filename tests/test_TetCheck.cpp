// 사면체 산출이 패치를 그대로 채우는지 재는 공용 검사(remesh/TetCheck) — 겉면 건너편 가르기 · 패치마다 검증 ①②③④
#include "TestFramework.h"

#include "remesh/TetCheck.h"

#include <algorithm>
#include <map>
#include <string>
#include <vector>

using namespace KooRemapper;
using namespace KooRemapper::remesh;

namespace tetchecktest {

// 단위 정육면체의 꼭짓점(LS-DYNA 육면체 차례) — 다섯 사면체 나눔 · 단위 사면체가 쓴다
const double CUBE[8][3] = {{0, 0, 0}, {1, 0, 0}, {1, 1, 0}, {0, 1, 0}, {0, 0, 1}, {1, 0, 1}, {1, 1, 1}, {0, 1, 1}};
// 정육면체 다섯 나눔 — 모서리 넷(0 · 2 · 5 · 7 자리)과 가운데(1-3-4-6). 다섯 모두 양의 부피(모서리 1/6 · 가운데 1/3)
const int FIVE[5][4] = {{0, 1, 3, 4}, {1, 2, 3, 6}, {1, 4, 5, 6}, {3, 4, 6, 7}, {1, 3, 4, 6}};

std::vector<PatchNode> cubeNodes() {
    std::vector<PatchNode> out(8);
    for (int i = 0; i < 8; ++i) out[i].position = Vector3D(CUBE[i][0], CUBE[i][1], CUBE[i][2]);
    return out;
}

PatchTet tet(int a, int b, int c, int d) {
    PatchTet t;
    t.n[0] = a; t.n[1] = b; t.n[2] = c; t.n[3] = d;
    return t;
}

// 사면체 무리의 겉면 — 한 번만 쓰인 면을 그 사면체의 감김(바깥)으로. 추출기(PatchExtractor 5c)와 같은 규칙
std::vector<PatchTri> skinOf(const std::vector<PatchTet>& tets) {
    std::map<TriKey, int> use;
    for (const PatchTet& t : tets)
        for (int f = 0; f < 4; ++f)
            ++use[triKey(t.n[TET_LOCAL_FACE[f][0]], t.n[TET_LOCAL_FACE[f][1]], t.n[TET_LOCAL_FACE[f][2]])];
    std::vector<PatchTri> out;
    for (const PatchTet& t : tets)
        for (int f = 0; f < 4; ++f) {
            const int a = t.n[TET_LOCAL_FACE[f][0]], b = t.n[TET_LOCAL_FACE[f][1]], c = t.n[TET_LOCAL_FACE[f][2]];
            if (use[triKey(a, b, c)] != 1) continue;
            PatchTri tri;
            tri.n[0] = a; tri.n[1] = b; tri.n[2] = c;
            out.push_back(tri);
        }
    return out;
}

RemeshTask taskOf(const std::vector<PatchNode>& nodes, const std::vector<PatchTet>& tets) {
    RemeshTask t;
    t.nodes = nodes;
    t.originalTets = tets;
    t.boundaryTris = skinOf(tets);
    return t;
}

RemeshResult resultOf(const std::vector<PatchNode>& nodes, const std::vector<PatchTet>& tets) {
    RemeshResult r;
    r.nodes = nodes;
    r.tets = tets;
    r.success = true;
    return r;
}

// 다섯 나눔 가운데 모서리 넷 — 가운데 사면체 자리는 패치가 덮지 않는다(다른 파트 · 패치에 안 든 요소)
std::vector<PatchTet> fourCorners() {
    std::vector<PatchTet> out;
    for (int i = 0; i < 4; ++i) out.push_back(tet(FIVE[i][0], FIVE[i][1], FIVE[i][2], FIVE[i][3]));
    return out;
}
std::vector<PatchTet> allFive() {
    std::vector<PatchTet> out = fourCorners();
    out.push_back(tet(FIVE[4][0], FIVE[4][1], FIVE[4][2], FIVE[4][3]));
    return out;
}

}  // namespace tetchecktest

// 패치(모서리 넷)가 감싼 가운데 자리를 백엔드가 채웠다(TetGen 이 겉면만 받아 그랬다) — 가운데 사면체는 「건너편」 표만 받아 버린다
TEST(TetCheck_keepPatchSide_dropsTheSpaceThePatchWraps) {
    using namespace tetchecktest;
    const RemeshTask task = taskOf(cubeNodes(), fourCorners());
    ASSERT_EQ(task.boundaryTris.size(), (size_t)16);   // 정육면체 겉 12 + 가운데 자리의 면 4
    RemeshResult r = resultOf(cubeNodes(), allFive());
    const SideFilter s = keepPatchSide(task, r);
    ASSERT_TRUE(s.ok);
    ASSERT_EQ(s.regions, 5);   // 모서리 넷은 겉면으로만 맞닿는다(가운데 자리의 면) — 저마다 영역 · 가운데도 하나
    ASSERT_EQ(s.droppedTets, 1);
    ASSERT_EQ(s.droppedNodes, 0);
    ASSERT_EQ(r.tets.size(), (size_t)4);
    ASSERT_EQ(r.nodes.size(), (size_t)8);   // 입력 절점은 하나도 떼지 않는다(번호가 그대로)
    const PatchCheck c = checkPatchResult(task, r);
    ASSERT_TRUE(c.ok);
}

// 겉면 건너편에 지은 사면체가 새 절점을 썼으면 그 절점도 뗀다 — 남는 사면체의 절점 번호는 당겨 맞춘다
TEST(TetCheck_keepPatchSide_dropsNewNodeOnlyUsedAcross) {
    using namespace tetchecktest;
    std::vector<PatchNode> nodes(4);
    nodes[0].position = Vector3D(0, 0, 0);
    nodes[1].position = Vector3D(1, 0, 0);
    nodes[2].position = Vector3D(0, 1, 0);
    nodes[3].position = Vector3D(0, 0, 1);
    const RemeshTask task = taskOf(nodes, {tet(0, 1, 2, 3)});
    std::vector<PatchNode> rn = nodes;
    PatchNode apex;
    apex.position = Vector3D(1, 1, 1);   // 면 (1,2,3) 의 바깥
    rn.push_back(apex);
    PatchNode inner;
    inner.position = Vector3D(0.2, 0.2, 0.2);   // 패치 안의 새 절점 — 남는다
    rn.push_back(inner);
    // 패치 안은 새 절점 5 로 넷(겉면 넷을 그대로) · 건너편은 면 (1,2,3) 너머 사면체 하나(새 절점 4)
    std::vector<PatchTet> rt = {tet(5, 1, 2, 3), tet(0, 5, 2, 3), tet(0, 1, 5, 3), tet(0, 1, 2, 5), tet(1, 2, 3, 4)};
    RemeshResult r = resultOf(rn, rt);
    const SideFilter s = keepPatchSide(task, r);
    ASSERT_TRUE(s.ok);
    ASSERT_EQ(s.droppedTets, 1);
    ASSERT_EQ(s.droppedNodes, 1);
    ASSERT_EQ(r.nodes.size(), (size_t)5);
    ASSERT_EQ(r.tets.size(), (size_t)4);
    for (const PatchTet& t : r.tets)
        for (int i = 0; i < 4; ++i) ASSERT_TRUE(t.n[i] >= 0 && t.n[i] < 5);
    ASSERT_NEAR(r.nodes[4].position.x, 0.2, 1e-12);   // 안의 새 절점이 4 번 자리로 당겨졌다
    const PatchCheck c = checkPatchResult(task, r);
    ASSERT_TRUE(c.ok);
}

// 뒤집힌 사면체 하나뿐인 패치 — 겉면이 두른 곳(양의 부피)은 패치(음의 부피)의 건너편이다. 남는 것이 없어 가를 수 없다
TEST(TetCheck_keepPatchSide_invertedOnlyPatchFails) {
    using namespace tetchecktest;
    std::vector<PatchNode> nodes(4);
    nodes[0].position = Vector3D(0, 0, 0);
    nodes[1].position = Vector3D(1, 0, 0);
    nodes[2].position = Vector3D(0, 1, 0);
    nodes[3].position = Vector3D(0, 0, 1);
    const RemeshTask task = taskOf(nodes, {tet(0, 2, 1, 3)});   // 부호 부피 −1/6
    RemeshResult r = resultOf(nodes, {tet(0, 1, 2, 3)});           // 백엔드는 양으로 채운다
    const SideFilter s = keepPatchSide(task, r);
    ASSERT_FALSE(s.ok);
    ASSERT_TRUE(s.why.find("nothing lies on the patch side") != std::string::npos);
    ASSERT_EQ(r.tets.size(), (size_t)1);   // 가를 수 없으면 산출은 손대지 않는다
}

// 겉면이 안팎을 가르지 못한다(감김이 어긋난 겉면 — 엉킨 패치) — 한 영역이 두 가지 표를 받으면 실패
TEST(TetCheck_keepPatchSide_mixedVotesFail) {
    using namespace tetchecktest;
    std::vector<PatchNode> nodes(4);
    nodes[0].position = Vector3D(0, 0, 0);
    nodes[1].position = Vector3D(1, 0, 0);
    nodes[2].position = Vector3D(0, 1, 0);
    nodes[3].position = Vector3D(0, 0, 1);
    RemeshTask task = taskOf(nodes, {tet(0, 1, 2, 3)});
    std::swap(task.boundaryTris[0].n[1], task.boundaryTris[0].n[2]);   // 겉면 하나의 감김을 뒤집는다
    RemeshResult r = resultOf(nodes, {tet(0, 1, 2, 3)});
    const SideFilter s = keepPatchSide(task, r);
    ASSERT_FALSE(s.ok);
    ASSERT_TRUE(s.why.find("does not separate") != std::string::npos);
}

// 산출이 패치 그대로면 네 검사 모두 0
TEST(TetCheck_checkPatchResult_sameMeshPasses) {
    using namespace tetchecktest;
    const RemeshTask task = taskOf(cubeNodes(), allFive());
    const PatchCheck c = checkPatchResult(task, resultOf(cubeNodes(), allFive()));
    ASSERT_TRUE(c.ok);
    ASSERT_NEAR(c.volBefore, 1.0, 1e-12);
    ASSERT_NEAR(c.volAfter, 1.0, 1e-12);
    ASSERT_NEAR(c.volScale, 1.0, 1e-12);
    ASSERT_EQ(c.overFaces, 0);
    ASSERT_EQ(c.skinAdded, 0);
    ASSERT_EQ(c.skinMissing, 0);
    ASSERT_EQ(c.outsideShared, 0);
}

// ① 부호 부피 — 겉면 절점 하나를 옮기면(위상 그대로) 부피만 어긋난다
TEST(TetCheck_checkPatchResult_volume) {
    using namespace tetchecktest;
    const RemeshTask task = taskOf(cubeNodes(), allFive());
    std::vector<PatchNode> moved = cubeNodes();
    moved[6].position = Vector3D(1.1, 1.1, 1.1);
    const PatchCheck c = checkPatchResult(task, resultOf(moved, allFive()));
    ASSERT_FALSE(c.ok);
    ASSERT_FALSE(c.volumeOk);
    ASSERT_EQ(c.overFaces, 0);
    ASSERT_EQ(c.skinAdded, 0);
    ASSERT_EQ(c.skinMissing, 0);
    ASSERT_EQ(c.outsideShared, 0);
    ASSERT_TRUE(c.describe().find("signed volume 1 -> ") != std::string::npos);
    // 허용은 상대 1e-7 × Σ|V| — 그 안의 흔들림은 걸리지 않는다
    std::vector<PatchNode> tiny = cubeNodes();
    tiny[6].position = Vector3D(1.0 + 1e-9, 1.0, 1.0);
    ASSERT_TRUE(checkPatchResult(task, resultOf(tiny, allFive())).ok);
}

// ② 셋 넘게 쓰인 면 — 사방이 막힌 가운데 사면체를 한 번 더 · 뒤집어 한 번 더 넣는다(부피 · 겉면은 그대로)
TEST(TetCheck_checkPatchResult_facesUsedByMoreThanTwo) {
    using namespace tetchecktest;
    const RemeshTask task = taskOf(cubeNodes(), allFive());
    std::vector<PatchTet> tets = allFive();
    tets.push_back(tet(FIVE[4][0], FIVE[4][1], FIVE[4][2], FIVE[4][3]));
    tets.push_back(tet(FIVE[4][1], FIVE[4][0], FIVE[4][2], FIVE[4][3]));
    const PatchCheck c = checkPatchResult(task, resultOf(cubeNodes(), tets));
    ASSERT_FALSE(c.ok);
    ASSERT_TRUE(c.volumeOk);
    ASSERT_EQ(c.overFaces, 4);
    ASSERT_EQ(c.skinAdded, 0);
    ASSERT_EQ(c.skinMissing, 0);
    ASSERT_EQ(c.outsideShared, 0);
}

// ③ 패치 겉면 — 모서리 가운데에 새 절점을 넣어 둘로 가르면 부피는 그대로지만 겉면 삼각형이 바뀐다(+4 · −2)
TEST(TetCheck_checkPatchResult_skin) {
    using namespace tetchecktest;
    std::vector<PatchNode> nodes(4);
    nodes[0].position = Vector3D(0, 0, 0);
    nodes[1].position = Vector3D(1, 0, 0);
    nodes[2].position = Vector3D(0, 1, 0);
    nodes[3].position = Vector3D(0, 0, 1);
    const RemeshTask task = taskOf(nodes, {tet(0, 1, 2, 3)});
    std::vector<PatchNode> rn = nodes;
    PatchNode mid;
    mid.position = Vector3D(0.5, 0, 0);   // 모서리 (0,1) 의 가운데
    rn.push_back(mid);
    const PatchCheck c = checkPatchResult(task, resultOf(rn, {tet(4, 1, 2, 3), tet(0, 4, 2, 3)}));
    ASSERT_FALSE(c.ok);
    ASSERT_TRUE(c.volumeOk);
    ASSERT_EQ(c.overFaces, 0);
    ASSERT_EQ(c.skinAdded, 4);
    ASSERT_EQ(c.skinMissing, 2);
    ASSERT_EQ(c.outsideShared, 0);
}

// ④ 패치 밖 솔리드의 면 — 2-3 뒤집기가 새로 지은 안쪽 면이 밖의 요소가 이미 쓰는 면이면 센다. 원래 있던 면(겉면 · 안쪽 면)은 세지 않는다
TEST(TetCheck_checkPatchResult_newFaceSharedWithOutside) {
    using namespace tetchecktest;
    std::vector<PatchNode> nodes(5);
    nodes[0].position = Vector3D(1, 0, 0);
    nodes[1].position = Vector3D(-0.5, 0.8660254037844386, 0);
    nodes[2].position = Vector3D(-0.5, -0.8660254037844386, 0);
    nodes[3].position = Vector3D(0, 0, 1);    // 위 꼭짓점
    nodes[4].position = Vector3D(0, 0, -1);   // 아래 꼭짓점
    // 쌍뿔 — 면 (0,1,2) 를 나눠 쓰는 둘(둘 다 양) → 2-3 뒤집기로 모서리 (3,4) 를 두른 셋
    const std::vector<PatchTet> before = {tet(0, 1, 2, 3), tet(1, 0, 2, 4)};
    const std::vector<PatchTet> after = {tet(2, 0, 4, 3), tet(0, 1, 4, 3), tet(1, 2, 4, 3)};   // 덱의 방향을 이어받은 셋(LocalImprove 의 2-3)
    RemeshTask task = taskOf(nodes, before);
    task.outsideFaces.push_back(triKey(0, 3, 4));   // 새 안쪽 면 하나를 밖의 솔리드도 쓴다(엉킨 덱)
    task.outsideFaces.push_back(triKey(0, 1, 3));   // 겉면을 밖의 요소와 나눠 쓰는 것은 늘 있는 일 — 세지 않는다
    task.outsideFaces.push_back(triKey(0, 1, 2));   // 원래 안쪽 면 — 산출에 없으니 세지 않는다
    const PatchCheck flipped = checkPatchResult(task, resultOf(nodes, after));
    ASSERT_FALSE(flipped.ok);
    ASSERT_TRUE(flipped.volumeOk);
    ASSERT_EQ(flipped.overFaces, 0);
    ASSERT_EQ(flipped.skinAdded, 0);
    ASSERT_EQ(flipped.skinMissing, 0);
    ASSERT_EQ(flipped.outsideShared, 1);
    // 뒤집지 않은 산출 — 원래 안쪽 면 (0,1,2) 를 밖의 요소와 나눠 쓰던 덱도(쐐기와 맞닿은 꼴) 그대로 둔 면으로 걸리지 않는다
    const PatchCheck same = checkPatchResult(task, resultOf(nodes, before));
    ASSERT_TRUE(same.ok);
    ASSERT_EQ(same.outsideShared, 0);
}

namespace tetchecktest {

// 정육면체 다섯 나눔을 메시로(절점 1 ~ 8 · 요소 11 ~ 15 · TET4 는 육면체 꼴 N4 = … = N8)
Mesh cubeMesh() {
    Mesh m;
    for (int i = 0; i < 8; ++i) m.addNode(i + 1, CUBE[i][0], CUBE[i][1], CUBE[i][2]);
    for (int t = 0; t < 5; ++t) {
        const int a = FIVE[t][0] + 1, b = FIVE[t][1] + 1, c = FIVE[t][2] + 1, d = FIVE[t][3] + 1;
        Element e(11 + t, 1, std::array<int, 8>{a, b, c, d, d, d, d, d});
        e.type = ElementType::TET4;
        m.addElement(e);
    }
    return m;
}

void addTet(Mesh& m, int eid, int a, int b, int c, int d) {
    Element e(eid, 1, std::array<int, 8>{a, b, c, d, d, d, d, d});
    e.type = ElementType::TET4;
    m.addElement(e);
}

}  // namespace tetchecktest

// 관문의 덱 전체 값 — 부호 부피 · Σ|V| · 사면체 수 · 셋 넘게 쓰인 면. 절점이 겹친 「TET4」 는 사면체로 세지 않는다
TEST(TetCheck_tetMeshStats) {
    using namespace tetchecktest;
    Mesh m = cubeMesh();
    TetMeshStats st = tetMeshStats(m);
    ASSERT_EQ(st.tets, 5);
    ASSERT_NEAR(st.signedVolume, 1.0, 1e-12);
    ASSERT_NEAR(st.absVolume, 1.0, 1e-12);
    ASSERT_EQ(st.overFaces, 0);
    addTet(m, 20, 2, 4, 5, 5);   // 절점이 겹친 「TET4」 — 세지 않는다
    st = tetMeshStats(m);
    ASSERT_EQ(st.tets, 5);
    addTet(m, 21, 2, 4, 5, 7);   // 가운데 사면체(2-4-5-7)를 한 번 더 — 그 면 넷을 셋이 쓴다
    st = tetMeshStats(m);
    ASSERT_EQ(st.tets, 6);
    ASSERT_EQ(st.overFaces, 4);
}

// 관문 ③ — 패치의 지금 사면체가 한 번 쓰는 면 대 패치 겉면
TEST(TetCheck_patchSkinInMesh) {
    using namespace tetchecktest;
    Mesh m = cubeMesh();
    std::vector<TriKey> skin;   // 정육면체 겉 12 삼각형(다섯 나눔의 겉면)
    {
        std::vector<PatchTet> tets = allFive();
        for (const PatchTri& t : skinOf(tets)) skin.push_back(triKey(t.n[0] + 1, t.n[1] + 1, t.n[2] + 1));
    }
    ASSERT_EQ(skin.size(), (size_t)12);
    SkinDiff d = patchSkinInMesh(m, {11, 12, 13, 14, 15}, skin);
    ASSERT_EQ(d.added, 0);
    ASSERT_EQ(d.missing, 0);
    // 가운데 사면체가 빠진 채 끼워졌다 — 그 면 넷이 한 번 쓰인 면으로 더해진다
    d = patchSkinInMesh(m, {11, 12, 13, 14}, skin);
    ASSERT_EQ(d.added, 4);
    ASSERT_EQ(d.missing, 0);
    // 모서리 사면체 하나가 빠졌다 — 그 겉 삼각형 셋이 빠지고 가운데와 맞닿은 면 하나가 더해진다
    d = patchSkinInMesh(m, {12, 13, 14, 15}, skin);
    ASSERT_EQ(d.added, 1);
    ASSERT_EQ(d.missing, 3);
}

// 관문 판정 — 세 검사가 저마다 막는다(①만 · ②만 · ③만)
TEST(TetCheck_checkBeforeWrite) {
    using namespace tetchecktest;
    TetMeshStats before;
    before.signedVolume = 1.0;
    before.absVolume = 1.0;
    before.tets = 5;
    TetMeshStats same = before;
    WriteGate g = checkBeforeWrite(before, same, 0, 0, 0);
    ASSERT_TRUE(g.ok);
    ASSERT_TRUE(g.describe().find("허용") != std::string::npos);
    TetMeshStats vol = before;
    vol.signedVolume = 1.0 + 2e-7;   // 허용 1e-7 × Σ|V| 밖
    g = checkBeforeWrite(before, vol, 0, 0, 0);
    ASSERT_FALSE(g.ok);
    ASSERT_FALSE(g.volumeOk);
    vol.signedVolume = 1.0 + 5e-8;   // 안
    ASSERT_TRUE(checkBeforeWrite(before, vol, 0, 0, 0).ok);
    TetMeshStats over = before;
    over.overFaces = 1;
    g = checkBeforeWrite(before, over, 0, 0, 0);
    ASSERT_FALSE(g.ok);
    ASSERT_TRUE(g.volumeOk);
    ASSERT_EQ(g.overFaces, 1);
    g = checkBeforeWrite(before, same, 1, 4, 0);
    ASSERT_FALSE(g.ok);
    ASSERT_TRUE(g.volumeOk);
    ASSERT_EQ(g.skinPatches, 1);
    ASSERT_TRUE(g.describe().find("더해진 면 4") != std::string::npos);
    // 엉킨 덱 — 부호 합이 0 에 가까워도 허용은 Σ|V| 로 선다
    TetMeshStats tangled;
    tangled.signedVolume = 1e-9;
    tangled.absVolume = 10.0;
    TetMeshStats tangledAfter = tangled;
    tangledAfter.signedVolume = 1e-9 + 5e-7;
    ASSERT_TRUE(checkBeforeWrite(tangled, tangledAfter, 0, 0, 0).ok);
}
