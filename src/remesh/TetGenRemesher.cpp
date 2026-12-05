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
#include <cstring>
#include <cmath>
#include <sstream>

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
    //    failure (see tetgen.cxx). Catch and report cleanly.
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
    tetgenio out;
    try {
        tetrahedralize(&beh, &in, &out);
    } catch (int code) {
        // TetGen 1.6 throws an int exit code under TETLIBRARY (see
        // terminatetetgen() in tetgen.h). Decode common ones for clarity.
        result.success = false;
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
        m << "TetGen: tetrahedralize() failed (code=" << code << ": " << what
          << "; switches: " << switches << ")";
        result.message = m.str();
        return result;
    } catch (const std::exception& ex) {
        result.success = false;
        std::ostringstream m;
        m << "TetGen: tetrahedralize() threw std::exception: " << ex.what()
          << " (switches: " << switches << ")";
        result.message = m.str();
        return result;
    } catch (...) {
        result.success = false;
        result.message = "TetGen: tetrahedralize() threw unknown exception type";
        return result;
    }

    // -------------------------------------------------------------------
    // 5. Translate output back. With -J (no jettison) the first numberofpoints
    //    input points keep their indices; Steiner points are appended in
    //    [task.nodes.size(), out.numberofpoints).
    // -------------------------------------------------------------------
    // The index map below needs the input points first, in order (no jettison — 'J'). Fewer points than we
    // gave means TetGen renumbered them anyway; refuse the patch instead of splicing it into wrong nodes.
    if (out.numberofpoints < (int)task.nodes.size()) {
        result.success = false;
        std::ostringstream m;
        m << "TetGen: output has " << out.numberofpoints << " points for " << task.nodes.size()
          << " input points — the input indices moved, patch not used (switches: " << switches << ")";
        result.message = m.str();
        return result;
    }
    result.nodes.resize((size_t)out.numberofpoints);
    for (int i = 0; i < out.numberofpoints; ++i) {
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
        result.nodes[i].position = Vector3D(out.pointlist[3 * i + 0],
                                            out.pointlist[3 * i + 1],
                                            out.pointlist[3 * i + 2]);
    }

    // 6. New tets (TetGen output is corner-indexed by 0-based vertex IDs).
    //    Defensively check signed volume; flip a vertex pair if negative
    //    so LS-DYNA TET4 sign convention holds.
    result.tets.clear();
    result.tets.reserve((size_t)out.numberoftetrahedra);
    int corners = (out.numberofcorners > 0) ? out.numberofcorners : 4;
    for (int t = 0; t < out.numberoftetrahedra; ++t) {
        PatchTet pt;
        pt.n[0] = out.tetrahedronlist[corners * t + 0];
        pt.n[1] = out.tetrahedronlist[corners * t + 1];
        pt.n[2] = out.tetrahedronlist[corners * t + 2];
        pt.n[3] = out.tetrahedronlist[corners * t + 3];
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
