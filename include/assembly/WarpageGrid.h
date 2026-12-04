#pragma once

#include <vector>
#include <string>
#include <unordered_map>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

class WarpageGrid {
public:
    // 파일 읽기
    bool loadFromFile(const std::string& filepath, double maskValue, double noiseThreshold);

    // 마스킹 영역 보간
    void interpolateMaskedRegions();

    // 양방향 선형 보간
    double interpolate(double u, double v) const;  // u,v ∈ [0, 1]

    // 곡률 및 기울기 계산 (유한 차분 — 안쪽은 중심, 가장자리는 2차 정확도 한쪽 차분 · 2026-12-03)
    void computeCurvatures();
    double getCurvatureXX(int i, int j) const;
    double getCurvatureYY(int i, int j) const;
    double getCurvatureXY(int i, int j) const;
    double getGradientX(int i, int j) const;   // ∂w/∂x (for finite strain)
    double getGradientY(int i, int j) const;   // ∂w/∂y (for finite strain)
    // 2차 미분을 0 으로 둔 방향의 경고 글(한 방향 점이 3 개 미만 — 3 개면 3점 식 · computeCurvatures 가 채운다). 곡률을 쓰는 쪽(prestress ·
    // 진단 셋)이 낸다 — deform 은 곡률을 쓰지 않는다
    const std::vector<std::string>& edgeWarnings() const { return edgeWarnings_; }

    // Getter
    int rows() const { return nRows_; }
    int cols() const { return nCols_; }
    double get(int i, int j) const;

    // 통계
    std::pair<double, double> getDataRange() const;
    std::pair<double, double> getCurvatureRange() const;
    double getAverageCurvature() const;

    // 디버깅 — `<prefix>_raw.dat` · `_curvature.dat` · `_warpage.vtk`. 접두사의 폴더가 없으면 만든다(2026-11-08). 폴더를 못 만들거나
    // 파일 하나라도 못 쓰면 false 와 그 파일을 적은 `err` — 「Exported」 는 셋을 다 쓴 뒤에만 찍는다
    bool exportDebugData(const std::string& prefix, std::string& err) const;

private:
    int nRows_ = 0;
    int nCols_ = 0;
    std::vector<std::vector<double>> data_;      // 원본 데이터
    std::vector<std::vector<double>> kappa_xx_;  // 곡률 XX
    std::vector<std::vector<double>> kappa_yy_;  // 곡률 YY
    std::vector<std::vector<double>> kappa_xy_;  // 곡률 XY
    std::vector<std::vector<double>> grad_x_;    // 기울기 ∂w/∂x (for finite strain)
    std::vector<std::vector<double>> grad_y_;    // 기울기 ∂w/∂y (for finite strain)
    std::vector<std::string> edgeWarnings_;      // 2차 미분을 0 으로 둔 방향(점 3 개 미만)

    // 보간 캐싱
    mutable std::unordered_map<int, double> interpCache_;

    // 내부 헬퍼
    void parseTabDelimitedFile(const std::string& filepath);
    void applyMaskInterpolation(double maskValue);
    void removeNoise(double threshold);
    int countMaskedCells(double maskValue) const;
    bool detectIsolatedMaskedRegions(double maskValue);

    // 보간 구현
    double interpolateImpl(double u, double v) const;
};

} // namespace KooRemapper
