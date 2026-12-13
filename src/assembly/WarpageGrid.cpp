#include "assembly/WarpageGrid.h"
#include "util/YamlComment.h"  // yamlSkipBOM — 격자 파일 맨 앞의 BOM
#include <filesystem>
#include <fstream>
#include <sstream>
#include <iostream>
#include <stdexcept>
#include <algorithm>
#include <cmath>
#include <queue>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

bool WarpageGrid::loadFromFile(const std::string& filepath, double maskValue, double noiseThreshold) {
    try {
        // 1. 파일 존재 확인
        std::ifstream file(filepath);
        if (!file.is_open()) {
            throw std::runtime_error("Cannot open file: " + filepath);
        }

        // 2. 파일 읽기
        parseTabDelimitedFile(filepath);

        // 3. 그리드 크기 검증
        if (nRows_ < 3 || nCols_ < 3) {
            throw std::runtime_error("Grid too small (min 3×3): " +
                                     std::to_string(nRows_) + "×" + std::to_string(nCols_));
        }
        if (nRows_ > 1000 || nCols_ > 1000) {
            throw std::runtime_error("Grid too large (max 1000×1000): " +
                                     std::to_string(nRows_) + "×" + std::to_string(nCols_));
        }

        // 4. 마스킹 비율 검사
        int maskedCount = countMaskedCells(maskValue);
        double maskedRatio = static_cast<double>(maskedCount) / (nRows_ * nCols_);
        if (maskedRatio > 0.5) {
            std::cerr << "[WARNING] Warpage: " << (maskedRatio * 100) << "% of data is masked\n";
        }

        // 5. 격리된 마스킹 영역 감지
        if (detectIsolatedMaskedRegions(maskValue)) {
            std::cerr << "[WARNING] Isolated masked regions detected - interpolation may fail\n";
        }

        // 6. 마스킹 보간
        applyMaskInterpolation(maskValue);

        // 7. 보간 후 검증
        int remainingMasked = countMaskedCells(maskValue);
        if (remainingMasked > 0) {
            throw std::runtime_error("Mask interpolation failed - isolated masked regions remain");
        }

        // 8. 노이즈 제거
        removeNoise(noiseThreshold);

        // 9. 데이터 범위 검사
        auto [minVal, maxVal] = getDataRange();
        std::cout << "[INFO] Warpage data range: [" << minVal << ", " << maxVal << "]\n";
        if (std::abs(maxVal - minVal) < 1e-12) {
            std::cerr << "[WARNING] Warpage data is nearly constant (no variation)\n";
        }

        return true;

    } catch (const std::exception& e) {
        std::cerr << "[ERROR] WarpageGrid::loadFromFile: " << e.what() << "\n";
        return false;
    }
}

void WarpageGrid::parseTabDelimitedFile(const std::string& filepath) {
    std::ifstream file(filepath);
    yamlSkipBOM(file);   // 맨 앞 BOM 은 건너뛴다 — 안 떼면 첫 줄이 숫자로 안 읽혀 격자의 첫 행이 조용히 빠졌다(실측 2026-11-21)
    std::string line;
    data_.clear();

    while (std::getline(file, line)) {
        if (line.empty()) continue;

        std::istringstream iss(line);
        std::vector<double> row;
        double val;

        while (iss >> val) {
            row.push_back(val);
        }

        if (!row.empty()) {
            data_.push_back(row);
        }
    }

    nRows_ = static_cast<int>(data_.size());
    nCols_ = nRows_ > 0 ? static_cast<int>(data_[0].size()) : 0;

    // 모든 행의 열 개수가 동일한지 검증
    for (const auto& row : data_) {
        if (static_cast<int>(row.size()) != nCols_) {
            throw std::runtime_error("Inconsistent number of columns in grid data");
        }
    }
}

int WarpageGrid::countMaskedCells(double maskValue) const {
    int count = 0;
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            if (std::abs(data_[i][j] - maskValue) < 1e-6) {
                count++;
            }
        }
    }
    return count;
}

void WarpageGrid::applyMaskInterpolation(double maskValue) {
    // 마스킹 위치 기록
    std::vector<std::pair<int, int>> maskedCells;
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            if (std::abs(data_[i][j] - maskValue) < 1e-6) {
                maskedCells.push_back({i, j});
            }
        }
    }

    if (maskedCells.empty()) return;

    // Iterative Laplacian smoothing (Jacobi iteration)
    const int maxIter = 1000;
    const double tol = 1e-8;

    for (int iter = 0; iter < maxIter; ++iter) {
        double maxChange = 0.0;
        auto dataCopy = data_;

        for (auto [i, j] : maskedCells) {
            // 4-이웃 평균
            double sum = 0.0;
            int count = 0;
            if (i > 0)          { sum += dataCopy[i-1][j]; count++; }
            if (i < nRows_-1)   { sum += dataCopy[i+1][j]; count++; }
            if (j > 0)          { sum += dataCopy[i][j-1]; count++; }
            if (j < nCols_-1)   { sum += dataCopy[i][j+1]; count++; }

            if (count > 0) {
                double newVal = sum / count;
                maxChange = std::max(maxChange, std::abs(newVal - data_[i][j]));
                data_[i][j] = newVal;
            }
        }

        if (maxChange < tol) break;
    }
}

void WarpageGrid::removeNoise(double threshold) {
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            if (std::abs(data_[i][j]) < threshold) {
                data_[i][j] = 0.0;
            }
        }
    }
}

bool WarpageGrid::detectIsolatedMaskedRegions(double maskValue) {
    std::vector<std::vector<bool>> visited(nRows_, std::vector<bool>(nCols_, false));
    std::vector<std::vector<bool>> isMasked(nRows_, std::vector<bool>(nCols_, false));

    // 마스킹 셀 표시
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            isMasked[i][j] = (std::abs(data_[i][j] - maskValue) < 1e-6);
        }
    }

    // 유효 데이터로부터 flood-fill
    std::queue<std::pair<int,int>> q;
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            if (!isMasked[i][j]) {
                q.push({i, j});
                visited[i][j] = true;
            }
        }
    }

    while (!q.empty()) {
        auto [i, j] = q.front(); q.pop();

        // 4-이웃 탐색
        int di[] = {-1, 1, 0, 0};
        int dj[] = {0, 0, -1, 1};
        for (int k = 0; k < 4; ++k) {
            int ni = i + di[k];
            int nj = j + dj[k];
            if (ni >= 0 && ni < nRows_ && nj >= 0 && nj < nCols_) {
                if (!visited[ni][nj]) {
                    visited[ni][nj] = true;
                    q.push({ni, nj});
                }
            }
        }
    }

    // 방문하지 못한 마스킹 셀 = 격리된 영역
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            if (isMasked[i][j] && !visited[i][j]) {
                return true;  // 격리 영역 발견
            }
        }
    }

    return false;
}

void WarpageGrid::computeCurvatures() {
    kappa_xx_.resize(nRows_, std::vector<double>(nCols_, 0.0));
    kappa_yy_.resize(nRows_, std::vector<double>(nCols_, 0.0));
    kappa_xy_.resize(nRows_, std::vector<double>(nCols_, 0.0));
    grad_x_.resize(nRows_, std::vector<double>(nCols_, 0.0));
    grad_y_.resize(nRows_, std::vector<double>(nCols_, 0.0));

    double hx = 1.0 / (nCols_ - 1);  // 정규화 간격
    double hy = 1.0 / (nRows_ - 1);

    // 내부 노드 (중심 차분)
    for (int i = 1; i < nRows_ - 1; ++i) {
        for (int j = 1; j < nCols_ - 1; ++j) {
            // 1차 미분 (gradients) for finite strain
            grad_x_[i][j] = (data_[i][j+1] - data_[i][j-1]) / (2*hx);
            grad_y_[i][j] = (data_[i+1][j] - data_[i-1][j]) / (2*hy);

            // κ_xx = -d²w/dx²
            kappa_xx_[i][j] = -(data_[i][j-1] - 2*data_[i][j] + data_[i][j+1]) / (hx*hx);

            // κ_yy = -d²w/dy²
            kappa_yy_[i][j] = -(data_[i-1][j] - 2*data_[i][j] + data_[i+1][j]) / (hy*hy);

            // κ_xy = -d²w/dxdy
            double dw_dxdy = (data_[i+1][j+1] - data_[i+1][j-1]
                            - data_[i-1][j+1] + data_[i-1][j-1]) / (4*hx*hy);
            kappa_xy_[i][j] = -dw_dxdy;
        }
    }

    // ★가장자리 — 2차 정확도 한쪽 차분으로 채운다(2026-12-03 · 사용자 결정 「한쪽 차분으로 채운다」). 예전엔 κxx 를 가장자리 행에서,
    //   κyy 를 가장자리 열에서, κxy 를 모서리 밖 가장자리에서 채우지 않아 0 이었고(요소 중심이 그 칸을 고르면 그 방향 굽힘이 빠졌다),
    //   채운 자리도 1차 정확도였다(곡률은 3점 f0 − 2f1 + f2 — 사실상 한 칸 안쪽 값 · 기울기는 2점 (f1 − f0)/h). 안쪽 점은 그대로다.
    //   1차 미분 — 가장자리 방향이면 한쪽 3점 (−3f0 + 4f1 − f2)/(2h), 가장자리를 따라가는 방향이면 중심 차분(이차식에 정확하다).
    //   2차 미분 — 가장자리 방향이면 한쪽 4점 (2f0 − 5f1 + 4f2 − f3)/h²(삼차식에 정확하다), 따라가는 방향이면 중심 3점.
    //   κxy — ∂/∂y(∂w/∂x): 위 기울기 표(∂w/∂x)를 y 로 한 번 더 — 안쪽 행은 중심, 가장자리 행은 한쪽 3점. 안쪽 점에서 이 합성은 옛 4점 식과
    //   같은 식이다(그래서 안쪽은 손대지 않는다). 한 방향 점이 정확히 3 개면 그 방향 2차 미분은 세 자리 모두 3점 식이다(2026-12-04 —
    //   한쪽 4점을 쓸 수 없다). 2 개 이하면 0 으로 두고 경고 글을 edgeWarnings_ 에 담는다(격자는 3×3 부터 읽는다 · 곡률을 쓰는 쪽이 낸다)
    const int R = nRows_, C = nCols_;
    edgeWarnings_.clear();
    auto d1 = [](double f0, double f1, double f2, double h) { return (-3.0 * f0 + 4.0 * f1 - f2) / (2.0 * h); };   // h < 0 이면 뒤쪽
    auto d2 = [](double f0, double f1, double f2, double f3, double h) { return (2.0 * f0 - 5.0 * f1 + 4.0 * f2 - f3) / (h * h); };

    // 1차 미분 — 가장자리 행(∂w/∂x 는 따라가는 방향 · ∂w/∂y 는 한쪽)
    for (int j = 0; j < C; ++j) {
        for (int i : {0, R - 1}) {
            if (j > 0 && j < C - 1) grad_x_[i][j] = (data_[i][j+1] - data_[i][j-1]) / (2*hx);
            else if (j == 0) grad_x_[i][j] = d1(data_[i][0], data_[i][1], data_[i][2], hx);
            else grad_x_[i][j] = d1(data_[i][C-1], data_[i][C-2], data_[i][C-3], -hx);
        }
        grad_y_[0][j] = d1(data_[0][j], data_[1][j], data_[2][j], hy);
        grad_y_[R-1][j] = d1(data_[R-1][j], data_[R-2][j], data_[R-3][j], -hy);
    }
    // 1차 미분 — 가장자리 열의 안쪽 행(∂w/∂x 는 한쪽 · ∂w/∂y 는 따라가는 방향)
    for (int i = 1; i < R - 1; ++i) {
        grad_x_[i][0] = d1(data_[i][0], data_[i][1], data_[i][2], hx);
        grad_x_[i][C-1] = d1(data_[i][C-1], data_[i][C-2], data_[i][C-3], -hx);
        grad_y_[i][0] = (data_[i+1][0] - data_[i-1][0]) / (2*hy);
        grad_y_[i][C-1] = (data_[i+1][C-1] - data_[i-1][C-1]) / (2*hy);
    }

    // κxx — 가장자리 행의 안쪽 열은 중심 3점, 가장자리 열은 한쪽 4점. ★열이 정확히 3 개면 세 자리 모두 3점 식 (f0 − 2f1 + f2)/h²
    //   (2026-12-04 · 사용자 결정 「3점 식으로 채운다」 — 그 방향 점이 셋뿐이면 곡률은 한 값이다 · 예전엔 가장자리 열을 0 으로 두고 경고했다).
    //   2 개 이하면 0 + 경고(격자 읽기가 3×3 밑을 거절해 보통은 오지 않는다)
    for (int i : {0, R - 1})
        for (int j = 1; j < C - 1; ++j)
            kappa_xx_[i][j] = -(data_[i][j-1] - 2*data_[i][j] + data_[i][j+1]) / (hx*hx);
    if (C >= 4) {
        for (int i = 0; i < R; ++i) {
            kappa_xx_[i][0] = -d2(data_[i][0], data_[i][1], data_[i][2], data_[i][3], hx);
            kappa_xx_[i][C-1] = -d2(data_[i][C-1], data_[i][C-2], data_[i][C-3], data_[i][C-4], hx);
        }
    } else if (C == 3) {
        for (int i = 0; i < R; ++i)
            kappa_xx_[i][0] = kappa_xx_[i][2] = -(data_[i][0] - 2*data_[i][1] + data_[i][2]) / (hx*hx);
    } else {
        edgeWarnings_.push_back("warpage 격자 열이 " + std::to_string(C) + " 개(3 개 미만)라 κxx 를 0 으로 둔다 — 2차 미분에 점이 모자란다");
    }
    // κyy — 가장자리 열의 안쪽 행은 중심 3점, 가장자리 행은 한쪽 4점 · 행이 정확히 3 개면 세 자리 모두 3점 식(위와 같다)
    for (int j : {0, C - 1})
        for (int i = 1; i < R - 1; ++i)
            kappa_yy_[i][j] = -(data_[i-1][j] - 2*data_[i][j] + data_[i+1][j]) / (hy*hy);
    if (R >= 4) {
        for (int j = 0; j < C; ++j) {
            kappa_yy_[0][j] = -d2(data_[0][j], data_[1][j], data_[2][j], data_[3][j], hy);
            kappa_yy_[R-1][j] = -d2(data_[R-1][j], data_[R-2][j], data_[R-3][j], data_[R-4][j], hy);
        }
    } else if (R == 3) {
        for (int j = 0; j < C; ++j)
            kappa_yy_[0][j] = kappa_yy_[2][j] = -(data_[0][j] - 2*data_[1][j] + data_[2][j]) / (hy*hy);
    } else {
        edgeWarnings_.push_back("warpage 격자 행이 " + std::to_string(R) + " 개(3 개 미만)라 κyy 를 0 으로 둔다 — 2차 미분에 점이 모자란다");
    }
    // κxy = −∂/∂y(∂w/∂x) — 가장자리 행은 한쪽 3점, 가장자리 열의 안쪽 행은 중심(∂w/∂x 는 위에서 채운 한쪽 값)
    for (int j = 0; j < C; ++j) {
        kappa_xy_[0][j] = -d1(grad_x_[0][j], grad_x_[1][j], grad_x_[2][j], hy);
        kappa_xy_[R-1][j] = -d1(grad_x_[R-1][j], grad_x_[R-2][j], grad_x_[R-3][j], -hy);
    }
    for (int i = 1; i < R - 1; ++i)
        for (int j : {0, C - 1})
            kappa_xy_[i][j] = -(grad_x_[i+1][j] - grad_x_[i-1][j]) / (2*hy);
}

double WarpageGrid::getCurvatureXX(int i, int j) const {
    return kappa_xx_[i][j];
}

double WarpageGrid::getCurvatureYY(int i, int j) const {
    return kappa_yy_[i][j];
}

double WarpageGrid::getCurvatureXY(int i, int j) const {
    return kappa_xy_[i][j];
}

double WarpageGrid::getGradientX(int i, int j) const {
    return grad_x_[i][j];
}

double WarpageGrid::getGradientY(int i, int j) const {
    return grad_y_[i][j];
}

double WarpageGrid::get(int i, int j) const {
    return data_[i][j];
}

double WarpageGrid::interpolate(double u, double v) const {
    // 캐시 키 생성
    int cacheKey = static_cast<int>(u * 1000) * 100000 + static_cast<int>(v * 1000);

    if (interpCache_.count(cacheKey)) {
        return interpCache_[cacheKey];
    }

    double result = interpolateImpl(u, v);
    interpCache_[cacheKey] = result;
    return result;
}

double WarpageGrid::interpolateImpl(double u, double v) const {
    // u, v ∈ [0, 1] → grid index
    double fi = v * (nRows_ - 1);
    double fj = u * (nCols_ - 1);

    int i0 = static_cast<int>(std::floor(fi));
    int j0 = static_cast<int>(std::floor(fj));
    int i1 = std::min(i0 + 1, nRows_ - 1);
    int j1 = std::min(j0 + 1, nCols_ - 1);

    double dy = fi - i0;
    double dx = fj - j0;

    // Bilinear interpolation
    double w00 = data_[i0][j0];
    double w01 = data_[i0][j1];
    double w10 = data_[i1][j0];
    double w11 = data_[i1][j1];

    return (1-dx)*(1-dy)*w00 + dx*(1-dy)*w01 + (1-dx)*dy*w10 + dx*dy*w11;
}

std::pair<double, double> WarpageGrid::getDataRange() const {
    double minVal = 1e99;
    double maxVal = -1e99;

    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            minVal = std::min(minVal, data_[i][j]);
            maxVal = std::max(maxVal, data_[i][j]);
        }
    }

    return {minVal, maxVal};
}

std::pair<double, double> WarpageGrid::getCurvatureRange() const {
    double minK = 1e99;
    double maxK = -1e99;

    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            double k = std::sqrt(kappa_xx_[i][j]*kappa_xx_[i][j] +
                               kappa_yy_[i][j]*kappa_yy_[i][j]);
            minK = std::min(minK, k);
            maxK = std::max(maxK, k);
        }
    }

    return {minK, maxK};
}

double WarpageGrid::getAverageCurvature() const {
    double sum = 0.0;
    int count = 0;

    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            sum += std::sqrt(kappa_xx_[i][j]*kappa_xx_[i][j] +
                           kappa_yy_[i][j]*kappa_yy_[i][j]);
            count++;
        }
    }

    return count > 0 ? sum / count : 0.0;
}

bool WarpageGrid::exportDebugData(const std::string& prefix, std::string& err) const {
    // ★없는 폴더를 만든다(2026-11-08) — 기본 접두사 debug/warp 의 debug/ 는 프로그램이 정한 자리다. 예전엔 없는 폴더에 쓰지 못하고도
    //   스트림 실패를 보지 않아 rc 0 에 「Exported」 를 찍었다
    {
        const std::filesystem::path dir = std::filesystem::path(prefix).parent_path();
        std::error_code ec;
        if (!dir.empty() && !std::filesystem::is_directory(dir, ec)) {
            std::filesystem::create_directories(dir, ec);
            if (ec || !std::filesystem::is_directory(dir)) {
                err = "진단 폴더 「" + dir.string() + "」 을 만들지 못했다" + (ec ? " (" + ec.message() + ")" : std::string());
                return false;
            }
        }
    }
    // 파일 하나를 다 썼는지 — 열지 못했거나 쓰다 실패했으면 그 파일을 적는다
    auto closed = [&](auto& f, const std::string& path) {   // f — 아래 진단 스트림 셋(덱 아님)
        f.close();
        if (f.fail()) {
            err = "진단 파일 「" + path + "」 을 쓰지 못했다";
            return false;
        }
        return true;
    };

    // 1. 원본 데이터
    std::ofstream rawFile(prefix + "_raw.dat");
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            rawFile << data_[i][j];
            if (j < nCols_ - 1) rawFile << "\t";
        }
        rawFile << "\n";
    }
    if (!closed(rawFile, prefix + "_raw.dat")) return false;

    // 2. 곡률
    std::ofstream kappaFile(prefix + "_curvature.dat");
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            double kappa = std::sqrt(kappa_xx_[i][j]*kappa_xx_[i][j] +
                                   kappa_yy_[i][j]*kappa_yy_[i][j]);
            kappaFile << kappa;
            if (j < nCols_ - 1) kappaFile << "\t";
        }
        kappaFile << "\n";
    }
    if (!closed(kappaFile, prefix + "_curvature.dat")) return false;

    // 3. VTK
    std::ofstream vtkFile(prefix + "_warpage.vtk");
    vtkFile << "# vtk DataFile Version 3.0\n";
    vtkFile << "Warpage Grid\n";
    vtkFile << "ASCII\n";
    vtkFile << "DATASET STRUCTURED_GRID\n";
    vtkFile << "DIMENSIONS " << nCols_ << " " << nRows_ << " 1\n";
    vtkFile << "POINTS " << (nRows_ * nCols_) << " float\n";

    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            double x = static_cast<double>(j) / (nCols_ - 1);
            double y = static_cast<double>(i) / (nRows_ - 1);
            double z = data_[i][j];
            vtkFile << x << " " << y << " " << z << "\n";
        }
    }

    vtkFile << "POINT_DATA " << (nRows_ * nCols_) << "\n";
    vtkFile << "SCALARS curvature float 1\n";
    vtkFile << "LOOKUP_TABLE default\n";
    for (int i = 0; i < nRows_; ++i) {
        for (int j = 0; j < nCols_; ++j) {
            double kappa = std::sqrt(kappa_xx_[i][j]*kappa_xx_[i][j] +
                                   kappa_yy_[i][j]*kappa_yy_[i][j]);
            vtkFile << kappa << "\n";
        }
    }
    if (!closed(vtkFile, prefix + "_warpage.vtk")) return false;

    std::cout << "[DEBUG] Exported: " << prefix << "_{raw,curvature,warpage.vtk}\n";
    return true;
}

} // namespace KooRemapper
