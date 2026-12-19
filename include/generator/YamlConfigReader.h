#pragma once

#include "generator/VariableDensityConfig.h"
#include "generator/CurvedMeshGenerator.h"
#include <string>
#include <map>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/generator]]

namespace KooRemapper {

/**
 * Extended configuration that can hold either flat or curved mesh settings
 */
struct ExtendedMeshConfig {
    MeshGenType type;
    
    // Reference specification (shared)
    ReferenceSpec reference;
    
    // Flat mesh configuration
    VariableDensityConfig flatConfig;
    
    // Curved mesh configuration
    CurvedMeshConfig curvedConfig;
    
    ExtendedMeshConfig() : type(MeshGenType::FLAT) {}
    
    bool isFlat() const { return type == MeshGenType::FLAT; }
    bool isCurved() const { return type == MeshGenType::CURVED; }
};

/**
 * Simple YAML parser for mesh generation configuration
 * 
 * Supports basic YAML features:
 * - Key-value pairs
 * - Nested structures (indentation-based)
 * - Comments (#)
 * - String and numeric values
 * - List items (- [x, y] format)
 */
class YamlConfigReader {
public:
    YamlConfigReader() = default;
    ~YamlConfigReader() = default;
    
    /**
     * Read flat mesh configuration from YAML file
     * @param filename Path to YAML file
     * @return Parsed configuration
     * @throws std::runtime_error on parse errors
     */
    VariableDensityConfig readFile(const std::string& filename);
    
    /**
     * Read flat mesh configuration from string
     * @param yamlContent YAML content as string
     * @return Parsed configuration
     */
    VariableDensityConfig readString(const std::string& yamlContent);
    
    /**
     * Read extended configuration (flat or curved) from file
     */
    ExtendedMeshConfig readExtendedFile(const std::string& filename);
    
    /**
     * Read extended configuration from string
     */
    ExtendedMeshConfig readExtendedString(const std::string& yamlContent);
    
    /**
     * Get last error message
     */
    const std::string& getErrorMessage() const { return errorMessage_; }

    /**
     * 읽다 본 모르는 키(D12 · 2026-12-03 — 경고 한 줄씩 · rc 그대로). readExtended* 가 채운다
     */
    const std::vector<std::string>& warnings() const { return warnings_; }

private:
    std::string errorMessage_;
    std::vector<std::string> warnings_;
    
    // Simple nested map structure for YAML data
    struct YamlNode {
        std::string value;
        std::string name;   // 이 칸의 키(목록 항목이면 그 목록의 키) — 수로 못 읽을 때 글에 쓴다(2026-12-19 · U4)
        std::map<std::string, YamlNode> children;
        
        bool hasValue() const { return !value.empty(); }
        bool hasChildren() const { return !children.empty(); }
        
        const YamlNode* getChild(const std::string& key) const {
            auto it = children.find(key);
            return (it != children.end()) ? &it->second : nullptr;
        }
        
        // 수 칸 — 값 전체가 수일 때만(사용자 결정 Q3 · U4 · util/YamlComment.h yamlReal · yamlInt). 빈 값(`width:` — null 이나 아래 칸이 있는
        //   구역)도 「<키> 를 수로 읽지 못했다」(YamlNumberError) — 키가 없을 때의 기본값은 부르는 쪽이 정한다
        double asDouble() const;
        int asInt() const;
        std::string asString(const std::string& defaultVal = "") const;
    };
    
    // Parse YAML content into node tree
    YamlNode parseYaml(const std::string& content);

    // D12 — 나무를 아는 키 표(이 리더가 읽는 자리 그대로)와 견줘 모르는 키를 warnings_ 에 담는다
    void checkKeys(const YamlNode& node, const std::string& path);
    
    // Parse a single line
    struct ParsedLine {
        int indent;
        std::string key;
        std::string value;
        bool isComment;
        bool isEmpty;
        bool isListItem;
        int listIndex;
    };
    ParsedLine parseLine(const std::string& line);
    
    // Convert node tree to config
    VariableDensityConfig nodeToConfig(const YamlNode& root);
    
    // Parse zone config from node
    ZoneConfig parseZoneConfig(const YamlNode* node);
    
    // Parse growth type
    GrowthType parseGrowthType(const std::string& str);
    
    // Parse interpolation type
    InterpolationType parseInterpolationType(const std::string& str);
    
    // Parse mesh type
    MeshGenType parseMeshType(const std::string& str);
    
    // Convert node tree to extended config
    ExtendedMeshConfig nodeToExtendedConfig(const YamlNode& root);
    
    // Parse curved mesh config from node
    CurvedMeshConfig parseCurvedConfig(const YamlNode& root);
    
    // Parse centerline points (list of [x, y] arrays)
    std::vector<Vector2D> parseCenterlinePoints(const YamlNode* node);
    
    // Parse a single point [x, y] from string
    Vector2D parsePoint(const std::string& str);
    
    // Helper: trim whitespace
    std::string trim(const std::string& str);
};

} // namespace KooRemapper
