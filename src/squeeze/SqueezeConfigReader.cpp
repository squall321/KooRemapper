#include "squeeze/SqueezeConfigReader.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <algorithm>
#include <set>

// Knowledge graph (lat.md):
//   @lat: [[modules/squeeze]]

namespace KooRemapper {

std::string SqueezeConfigReader::trim(const std::string& str) {
    size_t start = 0;
    size_t end = str.length();
    while (start < end && std::isspace(str[start])) start++;
    while (end > start && std::isspace(str[end - 1])) end--;
    return str.substr(start, end - start);
}

SqueezeConfig SqueezeConfigReader::readFile(const std::string& filename) {
    KooRemapper::YamlIn file(filename);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!file.is_open()) {
        throw std::runtime_error(file.error().empty() ? "Cannot open squeeze config: " + filename : file.error());
    }
    std::stringstream buffer;
    buffer << file.rdbuf();
    std::string content = buffer.str();
    yamlStripBOM(content);   // 윈도우 편집기가 붙인 BOM 이 첫 키('parts')를 망가뜨렸다
    return readString(content);
}

// 읽다 멈춰도 그때까지 모은 모르는 키 경고를 남긴다(2026-12-04 · 리뷰 — assemble 과 같다) — 부르는 쪽이 lastWarnings() 를 오류보다 먼저 낸다
SqueezeConfig SqueezeConfigReader::readString(const std::string& yamlContent) {
    SqueezeConfig config;
    lastWarnings_.clear();
    try {
        readInto(yamlContent, config);
    } catch (...) {
        lastWarnings_ = config.warnings;
        throw;
    }
    lastWarnings_ = config.warnings;
    return config;
}

void SqueezeConfigReader::readInto(const std::string& yamlContent, SqueezeConfig& config) {

    std::istringstream stream(yamlContent);
    std::string line;

    enum class Section { NONE, PARTS, MATERIAL, RELAX };
    Section section = Section::NONE;
    bool inPartItem = false;
    // D12(2026-12-03) — 구역마다 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    YamlKeyGuard topG("squeeze", {"parts", "material", "relax", "strain_mode", "swelling_time"});
    YamlKeyGuard partG("squeeze", {"pid", "eps_x", "eps_y", "eps_z", "swelling"});
    YamlKeyGuard matG("squeeze", {"E", "nu"});
    YamlKeyGuard relaxG("squeeze", {"enabled", "level", "mode", "drterm", "endtime", "d3drlf", "nrcyck", "drtol", "drfctr",
                                    "tssfdr", "irelal", "edttl"});
    auto warnKey = [&](YamlKeyGuard& g, const std::string& k, const std::string& where) {
        if (auto m = g.check(k, where); !m.empty()) config.warnings.push_back(m);
    };

    // 예전엔 'strain_mode: true   # 주석' 의 주석·따옴표까지 값으로 읽어 조용히 false/기본값이 됐다
    auto value = [this](const std::string& raw) {
        // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 2026-12-03 전엔 바깥 따옴표만 벗겼다)
        return yamlDecodeQuotedScalar(trim(yamlStripComment(raw)));
    };

    while (std::getline(stream, line)) {
        // Handle Windows line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }

        std::string trimmed = trim(line);

        // Skip empty lines and comments
        if (trimmed.empty() || trimmed[0] == '#') continue;

        // Count leading spaces for indentation
        int indent = 0;
        while (indent < static_cast<int>(line.length()) && line[indent] == ' ') {
            indent++;
        }

        // Top-level section detection (indent 0) — 0칸 목록 항목('- pid: 1')은 parts 아래 항목이라 맨 위 키로 보지 않는다
        const bool dashItem = trimmed.size() >= 2 && trimmed[0] == '-' && trimmed[1] == ' ';
        if (indent == 0 && !dashItem) {
            // 예전엔 'parts:   # 주석' 처럼 주석이 붙은 섹션 머리를 알아보지 못했다
            std::string head = trim(yamlStripComment(trimmed));
            if (head == "parts:" || head == "parts") {
                section = Section::PARTS;
                inPartItem = false;
                continue;
            }
            if (head == "material:" || head == "material") {
                section = Section::MATERIAL;
                inPartItem = false;
                continue;
            }
            if (head == "relax:" || head == "relax") {
                section = Section::RELAX;
                inPartItem = false;
                config.relax.enabled = true;  // presence of section = enabled by default
                continue;
            }
            // Top-level scalar keys — 맨 위 키는 앞 구역을 닫는다. 예전엔 'material:' 뒤의 맨 위 'E: 1.0' 을 「모르는 키 E」 로
            // 알리고도 material 구역으로 또 읽어 E 를 1.0 으로 썼다(2026-12-04 · 리뷰 15) — 이제 알린 대로 쓰지 않는다
            size_t colonPos = trimmed.find(':');
            if (colonPos != std::string::npos) {
                std::string key = trim(trimmed.substr(0, colonPos));
                std::string val = value(trimmed.substr(colonPos + 1));
                warnKey(topG, key, "");   // D12
                if (key == "strain_mode")
                    config.strainMode = yamlBool(key, val, config.strainMode);
                else if (key == "swelling_time") {
                    config.swellingTime = yamlReal("swelling_time", val);
                    if (config.swellingTime <= 0.0) throw std::runtime_error("swelling_time 은 0 보다 커야 한다 — 온도를 0 에서 1 로 올리는 시간이다: " + val);
                }
            }
            section = Section::NONE;
            inPartItem = false;
            continue;
        }

        // Parse based on current section
        if (section == Section::PARTS) {
            // 대시 줄이 항목을 연다 — 그 줄의 키도 다른 줄과 같이 읽는다(2026-12-23 — 전엔 pid 만 읽어 「- eps_x: …」 로 시작한 항목의 그 값을 말없이 버렸다)
            if (dashItem) {
                trimmed = trim(trimmed.substr(2));
                config.parts.push_back(PartSqueezeConfig());
                inPartItem = true;
            }

            // Sub-key of current part item (e.g., "eps_x: -0.02")
            if (inPartItem && !config.parts.empty()) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    std::string val = value(trimmed.substr(colonPos + 1));

                    auto& part = config.parts.back();
                    if (indent > 0) warnKey(partG, key, "parts[] 항목");   // D12 — 0칸 줄은 맨 위 키로 이미 봤다
                    // 수 칸은 값 전체가 수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 try { std::stoi ·
                    //   std::stod } catch(...) {} 가 앞머리 수만 읽거나 못 읽은 값을 기본값으로 떨어뜨렸다 — 빈 값도 rc 1)
                    if (key == "pid") part.pid = yamlInt("pid", val);
                    else if (key == "eps_x") part.eps_x = yamlReal("eps_x", val);
                    else if (key == "eps_y") part.eps_y = yamlReal("eps_y", val);
                    else if (key == "eps_z") part.eps_z = yamlReal("eps_z", val);
                    else if (key == "swelling") part.swelling = yamlReal("swelling", val);
                }
            }
        }
        else if (section == Section::MATERIAL) {
            size_t colonPos = trimmed.find(':');
            if (colonPos != std::string::npos) {
                std::string key = trim(trimmed.substr(0, colonPos));
                std::string val = value(trimmed.substr(colonPos + 1));
                if (indent > 0) warnKey(matG, key, "material 아래");   // D12

                if (key == "E") config.E = yamlReal("E", val);
                else if (key == "nu") config.nu = yamlReal("nu", val);
            }
        }
        else if (section == Section::RELAX) {
            size_t colonPos = trimmed.find(':');
            if (colonPos != std::string::npos) {
                std::string key = trim(trimmed.substr(0, colonPos));
                std::string val = value(trimmed.substr(colonPos + 1));
                if (indent > 0) warnKey(relaxG, key, "relax 아래");   // D12
                auto& r = config.relax;
                // nrcyck 는 쓰기 전에 정수로 자르는 칸이라 정수 칸으로 읽는다(단독 relax 와 같다 — 예전엔 「250.5」 를 250 으로 잘랐다)
                if      (key == "enabled") r.enabled = yamlBool(key, val, r.enabled);
                else if (key == "level")   r.level   = yamlInt("level", val);
                else if (key == "mode")    r.mode    = val;
                else if (key == "drterm")  r.drterm  = yamlReal("drterm", val);
                else if (key == "endtime") r.endtime = yamlReal("endtime", val);
                else if (key == "d3drlf")  r.d3drlf  = yamlBool(key, val, r.d3drlf);
                else if (key == "nrcyck")  r.nrcyckOvr = yamlInt("nrcyck", val);
                else if (key == "drtol")   r.drtolOvr  = yamlReal("drtol", val);
                else if (key == "drfctr")  r.drfctrOvr = yamlReal("drfctr", val);
                else if (key == "tssfdr")  r.tssfdrOvr = yamlReal("tssfdr", val);
                else if (key == "irelal")  r.irelalOvr = yamlInt("irelal", val);
                else if (key == "edttl")   r.edttlOvr  = yamlReal("edttl", val);
            }
        }
    }

    // Validate
    if (config.parts.empty()) {
        throw std::runtime_error("No parts defined in squeeze config");
    }

    // 한 파트는 팽창(swelling)이나 누르기(eps_x · eps_y · eps_z) 하나만(2026-12-26 — 예전엔 함께 적으면 eps 를 말없이 버렸다 · rc 0). 두 항목에 나눠 적어도 한 파트다
    std::set<int> swells, presses;
    for (const auto& part : config.parts) {
        if (part.pid <= 0) {
            throw std::runtime_error("Invalid part ID in squeeze config");
        }
        if ((part.hasSwelling() && !swells.insert(part.pid).second) || (part.hasSqueeze() && !presses.insert(part.pid).second))      // 예전엔 뒤에 적은 것만 말없이 썼다
            throw std::runtime_error("PID " + std::to_string(part.pid) + " 을 parts 에 두 번 적었다 — 한 항목으로 합쳐라(출력 파일을 쓰지 않았습니다)");
        if (swells.count(part.pid) && presses.count(part.pid))
            throw std::runtime_error("PID " + std::to_string(part.pid) + " 에 swelling 과 eps_x · eps_y · eps_z 를 함께 줬다 — 하나만 적어라(출력 파일을 쓰지 않았습니다)");
    }
}

} // namespace KooRemapper
