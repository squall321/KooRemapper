#include "remesh/TetGenRemesher.h"
#include "remesh/TetCheck.h"

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

// =============================================================================
// Phase B backend body. When KOOREMAPPER_BUILD_TETGEN is defined, this file
// compiles against third_party/tetgen and translates RemeshTask <-> tetgenio.
// Otherwise it ships as a stub that reports "not built" so the orchestrator
// can fall back to LocalImproveRemesher transparently.
// =============================================================================

#ifdef KOOREMAPPER_BUILD_TETGEN

// TetGen needs TETLIBRARY defined before its header is included so it
// builds as a library (no main()).
#ifndef TETLIBRARY
#define TETLIBRARY
#endif
#include "tetgen.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <sstream>
#include <string>
#include <vector>

// ★TetGen 을 패치마다 자식 프로세스에서 돌린다(POSIX · 2026-12-05 δ8b K4) — 아래 runTetGen 머리말
#if defined(__unix__) || defined(__APPLE__)
#define KOOREMAPPER_TETGEN_CHILD 1
#include <cerrno>
#include <csignal>
#include <signal.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif
#endif

namespace KooRemapper {
namespace remesh {

namespace {

double tetSignedVol(const Vector3D& p0, const Vector3D& p1,
                    const Vector3D& p2, const Vector3D& p3) {
    Vector3D e1 = p1 - p0;
    Vector3D e2 = p2 - p0;
    Vector3D e3 = p3 - p0;
    return e1.dot(e2.cross(e3)) / 6.0;
}

double tetScaledJac(const std::vector<PatchNode>& nodes, const PatchTet& t) {
    static const double EQ_NORM = 0.11785113019775793;  // sqrt(2)/12
    double V = tetSignedVol(nodes[t.n[0]].position, nodes[t.n[1]].position,
                             nodes[t.n[2]].position, nodes[t.n[3]].position);
    double e01 = (nodes[t.n[1]].position - nodes[t.n[0]].position).magnitude();
    double e02 = (nodes[t.n[2]].position - nodes[t.n[0]].position).magnitude();
    double e03 = (nodes[t.n[3]].position - nodes[t.n[0]].position).magnitude();
    double e12 = (nodes[t.n[2]].position - nodes[t.n[1]].position).magnitude();
    double e13 = (nodes[t.n[3]].position - nodes[t.n[1]].position).magnitude();
    double e23 = (nodes[t.n[3]].position - nodes[t.n[2]].position).magnitude();
    double maxE = std::max({e01, e02, e03, e12, e13, e23});
    if (maxE < 1e-12) return 0.0;
    return (V / (maxE * maxE * maxE)) / EQ_NORM;
}

// Free TetGen-allocated arrays inside a facet.
void freeFacet(tetgenio::facet& f) {
    if (f.polygonlist) {
        for (int i = 0; i < f.numberofpolygons; ++i) {
            delete[] f.polygonlist[i].vertexlist;
        }
        delete[] f.polygonlist;
    }
    if (f.holelist) delete[] f.holelist;
}

// TetGen 이 낸 것(점 좌표 · 사면체 꼭짓점 색인) — 같은 프로세스의 tetgenio 에서든 자식이 관으로 보낸 것에서든 같은 꼴로 받는다
struct TetGenOutput {
    std::vector<double> points;   // 점마다 x y z
    std::vector<int> tets;        // 사면체마다 corners 개
    int corners = 4;
    int numberOfPoints() const { return (int)(points.size() / 3); }
    int numberOfTets() const { return corners > 0 ? (int)(tets.size() / (size_t)corners) : 0; }
};

std::string codeMessage(int code, const char* switches) {
    // TetGen 1.6 throws an int exit code under TETLIBRARY (see terminatetetgen() in tetgen.h). Decode common ones for clarity.
    const char* what = "unknown";
    switch (code) {
        case 1:   what = "out of memory"; break;
        case 2:   what = "internal error"; break;
        case 3:   what = "boundary self-intersection"; break;
        case 4:   what = "input feature size too small"; break;
        case 5:   what = "two boundary facets too close"; break;
        case 10:  what = "input error"; break;
        case 200: what = "boundary requires Steiner points (-YY)"; break;
    }
    std::ostringstream m;
    m << "TetGen: tetrahedralize() failed (code=" << code << ": " << what << "; switches: " << switches << ")";
    return m.str();
}

// tetrahedralize 를 이 프로세스에서 부른다. 실패하면 false · failure 에 글
bool runTetGenHere(tetgenbehavior& beh, tetgenio& in, const char* switches, TetGenOutput& got, std::string& failure) {
    tetgenio out;   // tetgenio's destructor frees the arrays TetGen allocated
    try {
        tetrahedralize(&beh, &in, &out);
    } catch (int code) {
        failure = codeMessage(code, switches);
        return false;
    } catch (const std::exception& ex) {
        std::ostringstream m;
        m << "TetGen: tetrahedralize() threw std::exception: " << ex.what() << " (switches: " << switches << ")";
        failure = m.str();
        return false;
    } catch (...) {
        failure = "TetGen: tetrahedralize() threw unknown exception type";
        return false;
    }
    got.corners = out.numberofcorners > 0 ? out.numberofcorners : 4;
    if (out.pointlist && out.numberofpoints > 0) got.points.assign(out.pointlist, out.pointlist + 3 * (size_t)out.numberofpoints);
    if (out.tetrahedronlist && out.numberoftetrahedra > 0)
        got.tets.assign(out.tetrahedronlist, out.tetrahedronlist + (size_t)got.corners * (size_t)out.numberoftetrahedra);
    return true;
}

#ifdef KOOREMAPPER_TETGEN_CHILD
// 자식 → 부모 관의 꼴 — 머리 「KTG1」 · ok(int32) · ok 면 점 수 · 꼭짓점 수 · 사면체 수(int32 셋)와 좌표(double) · 색인(int32), 아니면 글 길이(uint32)와
// 글 · 끝 표지 「KTGE」. 끝 표지가 없으면(자식이 쓰다 죽었다) 결과로 읽지 않는다
constexpr std::uint32_t kPipeHead = 0x3147544Bu;   // "KTG1"
constexpr std::uint32_t kPipeTail = 0x4547544Bu;   // "KTGE"

bool writeAll(int fd, const void* data, size_t n) {
    const char* p = static_cast<const char*>(data);
    while (n > 0) {
        const ssize_t w = ::write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR) continue;
            return false;
        }
        p += w;
        n -= (size_t)w;
    }
    return true;
}

template <typename T>
bool take(const std::vector<char>& buf, size_t& at, T& v) {
    if (at + sizeof(T) > buf.size()) return false;
    std::memcpy(&v, buf.data() + at, sizeof(T));
    at += sizeof(T);
    return true;
}

// 자식이 보낸 바이트를 읽는다. 꼴이 어긋나거나 끝 표지가 없으면 false
bool parseChildPayload(const std::vector<char>& buf, bool& ok, TetGenOutput& got, std::string& failure) {
    size_t at = 0;
    std::uint32_t head = 0, tail = 0;
    std::int32_t okFlag = 0;
    if (!take(buf, at, head) || head != kPipeHead || !take(buf, at, okFlag)) return false;
    ok = okFlag != 0;
    if (ok) {
        std::int32_t np = 0, corners = 0, nt = 0;
        if (!take(buf, at, np) || !take(buf, at, corners) || !take(buf, at, nt) || np < 0 || corners <= 0 || nt < 0) return false;
        const size_t nd = 3 * (size_t)np, ni = (size_t)corners * (size_t)nt;
        if (at + nd * sizeof(double) + ni * sizeof(std::int32_t) > buf.size()) return false;
        got.corners = corners;
        got.points.resize(nd);
        if (nd) std::memcpy(got.points.data(), buf.data() + at, nd * sizeof(double));
        at += nd * sizeof(double);
        got.tets.resize(ni);
        for (size_t i = 0; i < ni; ++i) {
            std::int32_t v = 0;
            std::memcpy(&v, buf.data() + at, sizeof v);
            at += sizeof v;
            got.tets[i] = v;
        }
    } else {
        std::uint32_t len = 0;
        if (!take(buf, at, len) || at + len > buf.size()) return false;
        failure.assign(buf.data() + at, len);
        at += len;
    }
    return take(buf, at, tail) && tail == kPipeTail && at == buf.size();
}
#endif

// ★tetrahedralize 를 자식 프로세스에서 부른다(POSIX · 2026-12-05 δ8b K4). TetGen 1.6.0 은 스스로 엇갈린 겉면에서 예외를 던지지 않고 잘못된
//   메모리를 읽어 프로세스째 죽었다 — `ring_mode: node` 의 강체 공 메시 덱 넷(/data tet10_elform_study)이 SIGSEGV(rc 139 · 산출 · 글 없음 —
//   버퍼에 든 화면 글도 사라졌다 · 죽는 자리 tetgen.cxx create_a_shorter_edge ← insertpoint ← recoversubfaces). 이제 패치마다 fork 한 자식이
//   부르고 결과(점 · 사면체 · 실패 글)를 관으로 돌려준다. 자식이 신호로 죽거나 끝 표지 없이 관이 닫히면 **그 패치만의 실패**다(B18 의
//   「TetGen 실패는 그 패치만의 실패다」 · fallback 이 있으면 그쪽이 받는다). fork · pipe 가 안 되면(또는 POSIX 가 아닌 빌드) 이 프로세스에서
//   부른다 — 예전과 같다. 시간 상한은 두지 않는다(멈추는 덱은 아직 못 봤다). 자식은 코어 덤프를 남기지 않고, 부모가 죽으면 같이 죽는다
//   (리눅스 PR_SET_PDEATHSIG). `third_party/tetgen/` 은 원본 그대로 둔다
bool runTetGen(tetgenbehavior& beh, tetgenio& in, const char* switches, TetGenOutput& got, std::string& failure) {
#ifdef KOOREMAPPER_TETGEN_CHILD
    int pfd[2];
    if (::pipe(pfd) != 0) return runTetGenHere(beh, in, switches, got, failure);
    // 띄운 쪽이 SIGCHLD 를 무시(SIG_IGN)한 채 넘기면 끝난 자식이 저절로 거둬져 종료 상태를 못 본다 — 이 호출 동안만 기본 처분(meshfix 와 같다)
    struct ChldDefault {
        struct sigaction old {};
        bool set = false;
        ChldDefault() {
            struct sigaction d {};
            d.sa_handler = SIG_DFL;
            sigemptyset(&d.sa_mask);
            set = ::sigaction(SIGCHLD, &d, &old) == 0;
        }
        ~ChldDefault() { if (set) ::sigaction(SIGCHLD, &old, nullptr); }
    } chldDefault;
    std::fflush(nullptr);   // 부모 버퍼에 든 화면 글을 자식이 한 번 더 내지 않게
    const pid_t parent = ::getpid();
    const pid_t pid = ::fork();
    if (pid < 0) {
        ::close(pfd[0]);
        ::close(pfd[1]);
        return runTetGenHere(beh, in, switches, got, failure);
    }
    if (pid == 0) {   // 자식 — TetGen 을 부르고 결과를 관에 쓴 뒤 _exit(정리 · atexit 없이)
        ::close(pfd[0]);
        struct rlimit noCore {0, 0};
        ::setrlimit(RLIMIT_CORE, &noCore);   // 죽어도 작업 폴더에 core 를 떨어뜨리지 않는다
#ifdef __linux__
        // core_pattern 이 프로그램으로 넘기는 꼴(apport 따위)이면 RLIMIT_CORE 0 이어도 커널이 그 프로그램을 띄운다(실측 — 죽은 패치마다
        //   apport 가 돌았다) — 덤프를 아예 만들지 않게 한다
        ::prctl(PR_SET_DUMPABLE, 0);
        ::prctl(PR_SET_PDEATHSIG, SIGKILL);
        if (::getppid() != parent) ::_exit(127);
#else
        (void)parent;
#endif
        TetGenOutput mine;
        std::string why;
        const bool ok = runTetGenHere(beh, in, switches, mine, why);
        std::fflush(nullptr);
        bool sent = writeAll(pfd[1], &kPipeHead, sizeof kPipeHead);
        const std::int32_t okFlag = ok ? 1 : 0;
        sent = sent && writeAll(pfd[1], &okFlag, sizeof okFlag);
        if (ok) {
            const std::int32_t np = mine.numberOfPoints(), corners = mine.corners, nt = mine.numberOfTets();
            sent = sent && writeAll(pfd[1], &np, sizeof np) && writeAll(pfd[1], &corners, sizeof corners) && writeAll(pfd[1], &nt, sizeof nt);
            sent = sent && writeAll(pfd[1], mine.points.data(), mine.points.size() * sizeof(double));
            std::vector<std::int32_t> idx(mine.tets.begin(), mine.tets.end());
            sent = sent && writeAll(pfd[1], idx.data(), idx.size() * sizeof(std::int32_t));
        } else {
            const std::uint32_t len = (std::uint32_t)why.size();
            sent = sent && writeAll(pfd[1], &len, sizeof len) && writeAll(pfd[1], why.data(), why.size());
        }
        sent = sent && writeAll(pfd[1], &kPipeTail, sizeof kPipeTail);
        ::close(pfd[1]);
        ::_exit(sent ? 0 : 1);
    }
    ::close(pfd[1]);
    std::vector<char> buf;
    char chunk[1 << 16];
    for (;;) {
        const ssize_t n = ::read(pfd[0], chunk, sizeof chunk);
        if (n > 0) { buf.insert(buf.end(), chunk, chunk + n); continue; }
        if (n < 0 && errno == EINTR) continue;
        break;   // 끝(0) 이거나 읽기 오류 — 받은 데까지로 가른다
    }
    ::close(pfd[0]);
    int status = 0;
    pid_t w;
    while ((w = ::waitpid(pid, &status, 0)) < 0 && errno == EINTR) {}
    bool ok = false;
    std::string why;
    if (parseChildPayload(buf, ok, got, why)) {
        if (!ok) failure = why;
        return ok;
    }
    std::ostringstream m;
    if (w == pid && WIFSIGNALED(status)) {
        const int sig = WTERMSIG(status);
        const char* name = ::strsignal(sig);
        m << "TetGen: tetrahedralize() crashed in its own process (signal " << sig << (name ? std::string(" — ") + name : std::string())
          << ") — patch not used (switches: " << switches << ")";
    } else {
        m << "TetGen: the TetGen process ended without a result (";
        if (w == pid && WIFEXITED(status)) m << "exit " << WEXITSTATUS(status);
        else m << "status unknown";
        m << ") — patch not used (switches: " << switches << ")";
    }
    failure = m.str();
    got = TetGenOutput{};
    return false;
#else
    return runTetGenHere(beh, in, switches, got, failure);
#endif
}

}  // namespace

RemeshResult TetGenRemesher::run(const RemeshTask& task) {
    RemeshResult result;
    result.nodes = task.nodes;            // initial state in case of early-out
    result.tets  = task.originalTets;

    // Initial quality (before)
    {
        double mn = std::numeric_limits<double>::max();
        for (const auto& t : task.originalTets) {
            mn = std::min(mn, tetScaledJac(task.nodes, t));
        }
        result.minJacBefore = (mn == std::numeric_limits<double>::max()) ? 0.0 : mn;
    }

    if (task.nodes.empty() || task.boundaryTris.empty()) {
        result.success = false;
        result.message = "TetGen: empty patch (no nodes or no boundary)";
        return result;
    }

    // -------------------------------------------------------------------
    // 1. Build tetgenio input.
    // -------------------------------------------------------------------
    tetgenio in;
    in.firstnumber       = 0;
    in.mesh_dim          = 3;
    in.numberofpoints    = (int)task.nodes.size();
    in.pointlist         = new REAL[3 * in.numberofpoints];
    in.pointmarkerlist   = new int[in.numberofpoints];
    for (int i = 0; i < in.numberofpoints; ++i) {
        in.pointlist[3 * i + 0] = task.nodes[i].position.x;
        in.pointlist[3 * i + 1] = task.nodes[i].position.y;
        in.pointlist[3 * i + 2] = task.nodes[i].position.z;
        // marker convention here:
        //   1 = fixed boundary node (must NOT move; will use -Y to enforce)
        //   2 = free flat-surface boundary (movable in tangent plane; treated
        //       as fixed for now, see B+ TODO below)
        //   0 = interior (not on input boundary; TetGen may relocate freely)
        in.pointmarkerlist[i] = task.nodes[i].isFixed ? 1 : 2;
    }

    // 2. Boundary facets (each PatchTri -> 1 facet with 1 polygon of 3 verts).
    in.numberoffacets   = (int)task.boundaryTris.size();
    in.facetlist        = new tetgenio::facet[in.numberoffacets];
    in.facetmarkerlist  = new int[in.numberoffacets];
    for (int f = 0; f < in.numberoffacets; ++f) {
        tetgenio::facet& fac = in.facetlist[f];
        fac.numberofpolygons = 1;
        fac.polygonlist      = new tetgenio::polygon[1];
        fac.polygonlist[0].numberofvertices = 3;
        fac.polygonlist[0].vertexlist = new int[3];
        fac.polygonlist[0].vertexlist[0] = task.boundaryTris[f].n[0];
        fac.polygonlist[0].vertexlist[1] = task.boundaryTris[f].n[1];
        fac.polygonlist[0].vertexlist[2] = task.boundaryTris[f].n[2];
        fac.numberofholes = 0;
        fac.holelist      = nullptr;
        in.facetmarkerlist[f] = 1;
    }

    // -------------------------------------------------------------------
    // 3. Configure behavior.
    //   p     : tetrahedralize a piecewise linear complex (PSLG)
    //   q<r>/<d> : quality refinement — radius/edge ratio bound r (tetgen.quality_ratio) and minimum dihedral angle d in
    //           degrees (tetgen.min_dihedral_deg). ★2026-12-04 (δ7b · 사용자 결정 「열셋 모두 고친다」): d 를 넘긴다 — 예전엔 읽기만 하고
    //           -q<r> 만 넘겨 TetGen 이 제 기본값(3.5°)을 썼다. 0 이면 이면각 제한 없음 · 음수는 0 으로(TetGen 이 '-' 를 읽지 않는다)
    //   Y     : preserve boundary mesh (no Steiner on input facets)
    //         FREE flat-surface nodes lose tangential motion under -Y; this
    //         is acceptable for first integration. A future iteration may
    //         emit those facets without -Y per-facet (TetGen 1.6 supports
    //         per-facet markers we can use to relax this).
    //   B     : suppress boundary markers in output (keeps input ones)
    //   Q     : quiet
    //   F     : no face / edge output (we read only points + tets). ★B18 (2026-12-04): when the boundary
    //           self-intersects (or is pinched — TetGen reads a non-manifold patch boundary as intersecting),
    //           TetGen 1.6.0 writes the partial mesh out before throwing 3, and its outsubfaces(out) writes past
    //           the trifacelist it allocated (subfaces->items * 3 — ASan heap-buffer-overflow, tetgen.cxx 34458)
    //           -> SIGABRT / SIGSEGV later. The same path also wrote tetgen-tmpfile_skipped.node/.face into the
    //           working folder. 'F' skips both; the throw still comes and the patch fails cleanly.
    //   J     : keep unused / duplicated input points. ★B18 (2026-12-04): without it TetGen jettisons them
    //           and RE-INDEXES the rest, so output index i was no longer input node i — step 5 below then
    //           wrote other nodes' coordinates onto mesh nodes and wired new tets to the wrong nodes
    //           (measured: 'new nodes=-1', inverted tets around the patch, rc 0). An unused input point is an
    //           interior patch node TetGen left out (outside the tangled boundary) — it stays where it was.
    // -------------------------------------------------------------------
    tetgenbehavior beh;
    char switches[64];
    {
        std::snprintf(switches, sizeof(switches), "pq%.2f/%.2fYBQFJ",
                      task.tetgenQualityRatio > 0 ? task.tetgenQualityRatio : 1.4,
                      task.tetgenMinDihedral > 0 ? task.tetgenMinDihedral : 0.0);
    }
    if (!beh.parse_commandline(switches)) {
        result.success = false;
        result.message = std::string("TetGen: failed to parse switches: ") + switches;
        return result;
    }

    // -------------------------------------------------------------------
    // 4. Call tetrahedralize. TetGen 1.6 throws std::runtime_error on
    //    failure (see tetgen.cxx). Catch and report cleanly. ★2026-12-05 (δ8b K4): on POSIX the call runs in a forked
    //    child (runTetGen) — a TetGen crash (SIGSEGV) fails only this patch instead of killing the whole run.
    // -------------------------------------------------------------------
    // DEBUG (KOO_TETGEN_DEBUG=1): dump per-patch input size before the call
    // so we can see whether the crash happens before/after tetrahedralize.
    {
        const char* dbg = std::getenv("KOO_TETGEN_DEBUG");
        if (dbg && std::string(dbg) != "0") {
            std::fprintf(stderr,
                "[KOO_TETGEN_DEBUG] -> tetrahedralize(switches=%s, npts=%d, nfacets=%d)\n",
                switches, in.numberofpoints, in.numberoffacets);
            std::fflush(stderr);
        }
    }
    // tetgenio's destructor frees pointlist/facetlist/markerlist that we
    // allocated above (see ~tetgenio in tetgen.h). Do NOT delete them
    // manually -- that would be a double free and the process would abort.
    TetGenOutput out;
    {
        std::string failure;
        if (!runTetGen(beh, in, switches, out, failure)) {
            result.success = false;
            result.message = failure;
            return result;
        }
    }

    // -------------------------------------------------------------------
    // 5. Translate output back. With -J (no jettison) the first numberofpoints
    //    input points keep their indices; Steiner points are appended in
    //    [task.nodes.size(), out.numberOfPoints()).
    // -------------------------------------------------------------------
    // The index map below needs the input points first, in order (no jettison — 'J'). Fewer points than we
    // gave means TetGen renumbered them anyway; refuse the patch instead of splicing it into wrong nodes.
    const int outPoints = out.numberOfPoints();
    if (outPoints < (int)task.nodes.size()) {
        result.success = false;
        std::ostringstream m;
        m << "TetGen: output has " << outPoints << " points for " << task.nodes.size()
          << " input points — the input indices moved, patch not used (switches: " << switches << ")";
        result.message = m.str();
        return result;
    }
    result.nodes.resize((size_t)outPoints);
    for (int i = 0; i < outPoints; ++i) {
        if (i < (int)task.nodes.size()) {
            // preserve input record (isFixed flags etc) but update position
            // in case TetGen moved it (under -Y it shouldn't, but be safe).
            result.nodes[i] = task.nodes[i];
        } else {
            PatchNode pn;
            pn.isFixed       = false;
            pn.tangentNormal = Vector3D();
            pn.moveTolerance = 0.0;
            result.nodes[i]  = pn;
        }
        result.nodes[i].position = Vector3D(out.points[3 * (size_t)i + 0],
                                            out.points[3 * (size_t)i + 1],
                                            out.points[3 * (size_t)i + 2]);
    }

    // 6. New tets (TetGen output is corner-indexed by 0-based vertex IDs).
    //    Defensively check signed volume; flip a vertex pair if negative
    //    so LS-DYNA TET4 sign convention holds.
    result.tets.clear();
    const int outTets = out.numberOfTets();
    result.tets.reserve((size_t)outTets);
    const size_t corners = (size_t)out.corners;
    for (int t = 0; t < outTets; ++t) {
        PatchTet pt;
        pt.n[0] = out.tets[corners * t + 0];
        pt.n[1] = out.tets[corners * t + 1];
        pt.n[2] = out.tets[corners * t + 2];
        pt.n[3] = out.tets[corners * t + 3];
        // 색인이 점 범위를 벗어나면(자식이 보낸 것을 믿지 않는다) 그 패치는 쓰지 않는다
        bool inRange = true;
        for (int k = 0; k < 4; ++k) inRange = inRange && pt.n[k] >= 0 && pt.n[k] < outPoints;
        if (!inRange) {
            result.nodes = task.nodes;
            result.tets  = task.originalTets;
            result.success = false;
            std::ostringstream m;
            m << "TetGen: tet " << t << " points outside the " << outPoints << " output points — patch not used (switches: " << switches << ")";
            result.message = m.str();
            return result;
        }
        double V = tetSignedVol(result.nodes[pt.n[0]].position,
                                result.nodes[pt.n[1]].position,
                                result.nodes[pt.n[2]].position,
                                result.nodes[pt.n[3]].position);
        if (V < 0.0) std::swap(pt.n[1], pt.n[2]);
        result.tets.push_back(pt);
    }

    // 6b. ★겉면 건너편은 버린다(2026-12-05 · δ8b · 사용자 결정 「고친다」). TetGen 은 겉면 삼각형이 두른 곳을 **모두** 채운다 — 패치가
    //     덮지 않은 곳(패치가 감싼 다른 파트 · 패치에 안 든 요소 · 엉킨 패치의 겉면이 다시 두른 틈)에도 사면체를 지어 밖의 요소와 겹쳤다
    //     (실측 — 가운데 2×2×2 칸이 다른 파트인 Kuhn 6³ 에서 rc 0 · 부피 216 → 224 · 셋 넘게 쓰인 면 84, 안쪽만 흔든 Kuhn 6³ 의 face
    //     고리에서 216 → 216.704 · 15). 겉면의 원래 감김으로 패치 쪽 영역만 남긴다(remesh/TetCheck.h). 가를 수 없는 패치(겉면이 스스로
    //     엇갈린다 · 뒤집힌 사면체뿐이다)는 실패로 돌려준다 — 부른 쪽이 실패한 패치로 다룬다(fallback 이 있으면 그쪽이 받는다). 글에는
    //     TetGen 이 낸 그대로의 산출을 잰 값(부호 부피 앞 → 뒤 · 셋 넘게 쓰인 면 · 겉면 · 밖과 나눠 쓰는 새 면 — 사용자 결정 H1 (가))을 싣는다
    const SideFilter side = keepPatchSide(task, result);
    if (!side.ok) {
        const PatchCheck raw = checkPatchResult(task, result);
        result.nodes = task.nodes;
        result.tets  = task.originalTets;
        result.success = false;
        std::ostringstream m;
        m << "TetGen: " << side.why << " (" << raw.describe() << ") — patch not used (switches: " << switches << ")";
        result.message = m.str();
        return result;
    }

    // 7. Final quality.
    double mn = std::numeric_limits<double>::max();
    for (const auto& t : result.tets) mn = std::min(mn, tetScaledJac(result.nodes, t));
    result.minJacAfter = (mn == std::numeric_limits<double>::max()) ? 0.0 : mn;

    result.newNodeCount = (int)result.nodes.size() - (int)task.nodes.size();
    result.success = true;

    std::ostringstream msg;
    msg << "TetGen: tets " << task.originalTets.size()
        << " -> " << result.tets.size()
        << ", new nodes=" << result.newNodeCount
        << ", scaledJac " << result.minJacBefore
        << " -> " << result.minJacAfter;
    if (side.droppedTets > 0) msg << ", dropped " << side.droppedTets << " tets across the patch boundary";
    msg << " (switches: " << switches << ")";
    result.message = msg.str();

    // tetgenio destructors free both `in` and `out` arrays automatically.
    return result;
}

bool TetGenRemesher::available() { return true; }

}  // namespace remesh
}  // namespace KooRemapper

#else  // KOOREMAPPER_BUILD_TETGEN not defined -- stub

#include <sstream>

namespace KooRemapper {
namespace remesh {

RemeshResult TetGenRemesher::run(const RemeshTask& task) {
    (void)task;
    RemeshResult r;
    r.success = false;
    r.message = "TetGenRemesher not built. Rebuild with "
                "-DKOOREMAPPER_BUILD_TETGEN=ON (note: TetGen is AGPL v3). "
                "Falling back to LocalImproveRemesher is the orchestrator's "
                "responsibility.";
    return r;
}

bool TetGenRemesher::available() { return false; }

}  // namespace remesh
}  // namespace KooRemapper

#endif
