#include "generator/YamlConfigReader.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "util/YamlComment.h"
#include <fstream>
#include <sstream>
#include <algorithm>
#include <stdexcept>
#include <stack>

// Knowledge graph (lat.md):
//   @lat: [[modules/generator]]

namespace KooRemapper {

// 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 · generate-var 는 「Failed to read config」 와 rc 1).
//   예전엔 std::stod · std::stoi 가 앞머리 수만 읽고(「1,5」 → 1) 못 읽거나 빈 값이면 기본값으로 떨어졌다(rc 0)
double YamlConfigReader::YamlNode::asDouble() const {
    return yamlReal(name, value);
}

int YamlConfigReader::YamlNode::asInt() const {
    return yamlInt(name, value);
}

std::string YamlConfigReader::YamlNode::asString(const std::string& defaultVal) const {
    return value.empty() ? defaultVal : value;
}

VariableDensityConfig YamlConfigReader::readFile(const std::string& filename) {
    KooRemapper::YamlIn file(filename);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!file.is_open()) {
        throw std::runtime_error(file.error().empty() ? "Cannot open file: " + filename : file.error());
    }
    
    std::stringstream buffer;
    buffer << file.rdbuf();
    return readString(buffer.str());
}

VariableDensityConfig YamlConfigReader::readString(const std::string& yamlContent) {
    YamlNode root = parseYaml(yamlContent);
    return nodeToConfig(root);
}

std::string YamlConfigReader::trim(const std::string& str) {
    size_t start = 0;
    size_t end = str.length();
    
    while (start < end && std::isspace(str[start])) start++;
    while (end > start && std::isspace(str[end - 1])) end--;
    
    return str.substr(start, end - start);
}

YamlConfigReader::ParsedLine YamlConfigReader::parseLine(const std::string& line) {
    ParsedLine result;
    result.indent = 0;
    result.isComment = false;
    result.isEmpty = true;
    result.isListItem = false;
    result.listIndex = -1;
    
    if (line.empty()) return result;
    
    // Count leading spaces
    while (result.indent < static_cast<int>(line.length()) && line[result.indent] == ' ') {
        result.indent++;
    }
    
    // Check if empty or comment
    std::string content = trim(line);
    if (content.empty()) return result;
    if (content[0] == '#') {
        result.isComment = true;
        return result;
    }
    
    result.isEmpty = false;
    
    // Check for list item (starts with "- ")
    // 예전엔 값 뒤 '   # 주석' 을 떼지 않아 'variable_density:   # 주석' 이 하위 블록을 못 열고 값·목록 항목이 깨졌다
    if (content.size() >= 2 && content[0] == '-' && (content[1] == ' ' || content[1] == '[')) {
        result.isListItem = true;
        // The value is everything after "- "
        if (content[1] == ' ') {
            result.value = trim(yamlStripComment(content.substr(2)));
        } else {
            result.value = trim(yamlStripComment(content.substr(1)));  // "- [x,y]" -> "[x,y]"
        }
        return result;
    }
    
    // Find colon separator
    size_t colonPos = content.find(':');
    if (colonPos == std::string::npos) {
        result.key = content;
        return result;
    }
    
    result.key = trim(content.substr(0, colonPos));
    if (colonPos + 1 < content.length()) {
        result.value = trim(yamlStripComment(content.substr(colonPos + 1)));
        // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 2026-12-03 전엔 바깥 따옴표만 벗겼다)
        result.value = yamlDecodeQuotedScalar(result.value);
    }
    
    return result;
}

YamlConfigReader::YamlNode YamlConfigReader::parseYaml(const std::string& content) {
    YamlNode root;
    
    std::istringstream stream(content);
    std::string line;
    
    // Stack of (indent level, parent node pointer, list counter)
    struct StackEntry {
        int indent;
        YamlNode* node;
        int listCounter;
    };
    std::vector<StackEntry> nodeStack;
    nodeStack.push_back({-1, &root, 0});
    
    while (std::getline(stream, line)) {
        // Handle Windows line endings
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        
        ParsedLine parsed = parseLine(line);
        
        if (parsed.isEmpty || parsed.isComment) continue;
        
        // Find parent based on indentation
        while (nodeStack.size() > 1 && nodeStack.back().indent >= parsed.indent) {
            nodeStack.pop_back();
        }
        
        YamlNode* parent = nodeStack.back().node;
        
        if (parsed.isListItem) {
            // List item - use numeric key based on counter
            int& listCounter = nodeStack.back().listCounter;
            std::string key = std::to_string(listCounter++);
            
            YamlNode& newNode = parent->children[key];
            newNode.value = parsed.value;
            newNode.name = parent->name;   // 목록 항목은 그 목록의 키로 말한다
            // List items typically don't have children in our use case
        } else {
            // Regular key-value pair
            YamlNode& newNode = parent->children[parsed.key];
            newNode.value = parsed.value;
            newNode.name = parsed.key;
            
            // Push to stack if this might have children
            if (parsed.value.empty()) {
                nodeStack.push_back({parsed.indent, &newNode, 0});
            }
        }
    }
    
    return root;
}

GrowthType YamlConfigReader::parseGrowthType(const std::string& str) {
    std::string lower = str;
    std::transform(lower.begin(), lower.end(), lower.begin(), [](unsigned char c){ return (char)std::tolower(c); });
    
    if (lower == "geometric") return GrowthType::GEOMETRIC;
    if (lower == "exponential") return GrowthType::EXPONENTIAL;
    return GrowthType::LINEAR;
}

ZoneConfig YamlConfigReader::parseZoneConfig(const YamlNode* node) {
    ZoneConfig config;
    if (!node) return config;
    
    if (auto* length = node->getChild("length")) {
        config.length = length->asDouble();
    }
    if (auto* num = node->getChild("num_elements")) {
        config.numElements = num->asInt();
    }
    if (auto* growth = node->getChild("growth_type")) {
        config.growthType = parseGrowthType(growth->asString("linear"));
    }
    
    return config;
}

VariableDensityConfig YamlConfigReader::nodeToConfig(const YamlNode& root) {
    VariableDensityConfig config;
    
    // Parse reference
    if (auto* ref = root.getChild("reference")) {
        if (auto* flatMesh = ref->getChild("flat_mesh")) {
            config.reference.flatMeshFile = flatMesh->asString();
        }
        if (auto* dims = ref->getChild("dimensions")) {
            if (auto* li = dims->getChild("length_i")) {
                config.reference.lengthI = li->asDouble();
            }
            if (auto* lj = dims->getChild("length_j")) {
                config.reference.lengthJ = lj->asDouble();
            }
            if (auto* lk = dims->getChild("length_k")) {
                config.reference.lengthK = lk->asDouble();
            }
        }
    }
    
    // Parse elements J, K
    if (auto* ej = root.getChild("elements_j")) {
        config.elementsJ = ej->asInt();
    }
    if (auto* ek = root.getChild("elements_k")) {
        config.elementsK = ek->asInt();
    }
    
    // Parse variable density zones
    if (auto* vd = root.getChild("variable_density")) {
        config.zone1_denseStart = parseZoneConfig(vd->getChild("zone1_dense_start"));
        config.zone2_increasing = parseZoneConfig(vd->getChild("zone2_increasing"));
        config.zone3_sparse = parseZoneConfig(vd->getChild("zone3_sparse"));
        config.zone4_decreasing = parseZoneConfig(vd->getChild("zone4_decreasing"));
        config.zone5_denseEnd = parseZoneConfig(vd->getChild("zone5_dense_end"));
    }
    
    // Parse options
    if (auto* opts = root.getChild("options")) {
        if (auto* center = opts->getChild("center_at_origin")) {
            std::string val = center->asString("false");
            std::transform(val.begin(), val.end(), val.begin(), [](unsigned char c){ return (char)std::tolower(c); });
            config.centerAtOrigin = (val == "true" || val == "yes" || val == "1");
        }
    }
    
    return config;
}

// ============================================================
// Extended configuration (flat or curved)
// ============================================================

ExtendedMeshConfig YamlConfigReader::readExtendedFile(const std::string& filename) {
    KooRemapper::YamlIn file(filename);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!file.is_open()) {
        throw std::runtime_error(file.error().empty() ? "Cannot open file: " + filename : file.error());
    }
    
    std::stringstream buffer;
    buffer << file.rdbuf();
    return readExtendedString(buffer.str());
}

ExtendedMeshConfig YamlConfigReader::readExtendedString(const std::string& yamlContent) {
    YamlNode root = parseYaml(yamlContent);
    warnings_.clear();
    checkKeys(root, "");   // D12 — 모르는 키는 경고 한 줄(rc 그대로)
    return nodeToExtendedConfig(root);
}

// D12(2026-12-03 사용자 결정 「경고 한 줄 — rc 는 그대로」) — 자리마다 아는 키(위 nodeToConfig · parseCurvedConfig ·
//   nodeToExtendedConfig 가 읽는 그대로). 표가 없는 자리(centerline_points 의 목록 항목 등)는 보지 않는다 · 목록 항목(숫자 키)도 보지 않는다
void YamlConfigReader::checkKeys(const YamlNode& node, const std::string& path) {
    static const std::vector<std::string> zone = {"length", "num_elements", "growth_type"};
    static const std::map<std::string, std::vector<std::string>> known = {
        {"", {"type", "reference", "elements_j", "elements_k", "variable_density", "options", "centerline_points",
              "interpolation", "cross_section", "elements_along_curve"}},
        {"reference", {"flat_mesh", "dimensions"}},
        {"reference.dimensions", {"length_i", "length_j", "length_k"}},
        {"variable_density", {"zone1_dense_start", "zone2_increasing", "zone3_sparse", "zone4_decreasing", "zone5_dense_end"}},
        {"variable_density.zone1_dense_start", zone}, {"variable_density.zone2_increasing", zone},
        {"variable_density.zone3_sparse", zone}, {"variable_density.zone4_decreasing", zone},
        {"variable_density.zone5_dense_end", zone},
        {"options", {"center_at_origin"}},
        {"cross_section", {"width", "thickness"}},
    };
    auto it = known.find(path);
    if (it == known.end()) return;
    for (const auto& [key, child] : node.children) {
        if (!key.empty() && std::all_of(key.begin(), key.end(), [](unsigned char c) { return std::isdigit(c); })) continue;
        if (!KooRemapper::yamlKnownKey(key, it->second)) {
            KooRemapper::yamlRefusePidKey("generate-var", key, it->second, path.empty() ? "" : path + " 아래");   // 파트를 고르는 칸 — rc 1
            warnings_.push_back(KooRemapper::yamlUnknownKeyMessage("generate-var", key, it->second, path.empty() ? "" : path + " 아래"));
            continue;
        }
        checkKeys(child, path.empty() ? key : path + "." + key);
    }
}

MeshGenType YamlConfigReader::parseMeshType(const std::string& str) {
    std::string lower = str;
    std::transform(lower.begin(), lower.end(), lower.begin(), [](unsigned char c){ return (char)std::tolower(c); });
    
    if (lower == "curved" || lower == "curve") {
        return MeshGenType::CURVED;
    }
    return MeshGenType::FLAT;
}

InterpolationType YamlConfigReader::parseInterpolationType(const std::string& str) {
    std::string lower = str;
    std::transform(lower.begin(), lower.end(), lower.begin(), [](unsigned char c){ return (char)std::tolower(c); });
    
    if (lower == "linear") return InterpolationType::LINEAR;
    if (lower == "bspline" || lower == "b-spline") return InterpolationType::BSPLINE;
    return InterpolationType::CATMULL_ROM;  // Default
}

Vector2D YamlConfigReader::parsePoint(const std::string& str) {
    // 괄호 목록 꼴 [x, y] 에 수 둘(사용자 결정 Q5 · U4 — util/YamlComment.h yamlRealList). 그 꼴이 아니거나 원소 수가 틀리거나 수가 아니면
    //   「centerline_points 를 수 목록으로 읽지 못했다」 · 「… 를 수로 읽지 못했다」(rc 1). 예전엔 괄호 없는 「x, y」 도 받았고 못 읽으면 (0, 0) 으로,
    //   쉼표가 없으면 (0, 0) 으로 떨어졌다 — 그 점은 아래 parseCenterlinePoints 가 말없이 버리기도 했다
    const std::vector<double> v = yamlRealList("centerline_points", str, 2);
    return Vector2D(v[0], v[1]);
}

std::vector<Vector2D> YamlConfigReader::parseCenterlinePoints(const YamlNode* node) {
    std::vector<Vector2D> points;
    if (!node) return points;
    
    // Points are stored as children with numeric keys (from list parsing)
    // or as a single value with multiple lines
    
    // Check for child nodes (list items become children)
    if (!node->children.empty()) {
        // Collect all numeric-keyed children and sort them
        std::vector<std::pair<int, Vector2D>> indexedPoints;
        
        // 점마다 parsePoint 가 괄호 목록 꼴 수 둘을 본다(못 읽으면 rc 1 · Q5 · U4). 예전엔 못 읽은 점이 (0, 0) 이 되어 이름 붙은 칸이면
        //   말없이 빠졌다(그래서 진짜 (0, 0) 점도 빠졌다).
        //   ★목록만 받는다(2026-12-19 · 검토 결정 D7) — 이름 붙은 칸(`p1: [0, 0]`)은 거절한다. 예전엔 받되 점 차례가 이름의 사전 차례였다
        //   (`p10` 이 `p2` 앞) — 곡선이 말없이 엉켰다
        for (const auto& [key, child] : node->children) {
            const bool listItem = !key.empty() && std::all_of(key.begin(), key.end(), [](unsigned char c) { return std::isdigit(c) != 0; });
            if (!listItem)
                throw std::runtime_error("centerline_points 는 목록만 받는다 — 이름 붙은 칸 '" + key +
                                         "'(점마다 대시 줄 `- [x, y]` 로 차례대로 적으십시오)");
            const Vector2D pt = parsePoint(child.value);
            indexedPoints.push_back({std::stoi(key), pt});
        }
        
        // Sort by index
        std::sort(indexedPoints.begin(), indexedPoints.end(),
            [](const auto& a, const auto& b) { return a.first < b.first; });
        
        for (const auto& [idx, pt] : indexedPoints) {
            points.push_back(pt);
        }
    }
    
    return points;
}

CurvedMeshConfig YamlConfigReader::parseCurvedConfig(const YamlNode& root) {
    CurvedMeshConfig config;
    
    // Parse centerline points
    if (auto* pts = root.getChild("centerline_points")) {
        config.centerlinePoints = parseCenterlinePoints(pts);
    }
    
    // Parse interpolation type
    if (auto* interp = root.getChild("interpolation")) {
        config.interpolation = parseInterpolationType(interp->asString("catmull_rom"));
    }
    
    // Parse cross section (when no reference)
    if (auto* cs = root.getChild("cross_section")) {
        if (auto* w = cs->getChild("width")) {
            config.width = w->asDouble();
        }
        if (auto* t = cs->getChild("thickness")) {
            config.thickness = t->asDouble();
        }
    }
    
    // Parse element counts
    if (auto* e = root.getChild("elements_along_curve")) {
        config.elementsAlongCurve = e->asInt();
    }
    if (auto* ej = root.getChild("elements_j")) {
        config.elementsWidth = ej->asInt();
    }
    if (auto* ek = root.getChild("elements_k")) {
        config.elementsThickness = ek->asInt();
    }
    
    // Parse options
    if (auto* opts = root.getChild("options")) {
        if (auto* center = opts->getChild("center_at_origin")) {
            std::string val = center->asString("false");
            std::transform(val.begin(), val.end(), val.begin(), [](unsigned char c){ return (char)std::tolower(c); });
            config.centerAtOrigin = (val == "true" || val == "yes" || val == "1");
        }
    }
    
    return config;
}

ExtendedMeshConfig YamlConfigReader::nodeToExtendedConfig(const YamlNode& root) {
    ExtendedMeshConfig config;
    
    // Parse type (default: flat)
    if (auto* typeNode = root.getChild("type")) {
        config.type = parseMeshType(typeNode->asString("flat"));
    }
    
    // Parse reference (shared by both types)
    if (auto* ref = root.getChild("reference")) {
        if (auto* flatMesh = ref->getChild("flat_mesh")) {
            config.reference.flatMeshFile = flatMesh->asString();
        }
        if (auto* dims = ref->getChild("dimensions")) {
            if (auto* li = dims->getChild("length_i")) {
                config.reference.lengthI = li->asDouble();
            }
            if (auto* lj = dims->getChild("length_j")) {
                config.reference.lengthJ = lj->asDouble();
            }
            if (auto* lk = dims->getChild("length_k")) {
                config.reference.lengthK = lk->asDouble();
            }
        }
    }
    
    if (config.type == MeshGenType::FLAT) {
        // Parse flat mesh config
        config.flatConfig = nodeToConfig(root);
        config.flatConfig.reference = config.reference;
    } else {
        // Parse curved mesh config
        config.curvedConfig = parseCurvedConfig(root);
    }
    
    return config;
}

} // namespace KooRemapper
