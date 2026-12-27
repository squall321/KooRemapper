// 실행 덱(인클루드까지)과 초기응력 이력을 견줘 해석 앞에서 막는다 — 덱은 고치지 않는다
#include "commands/prestressgate.h"

#include "cli/ConsoleOutput.h"
#include "cli/Version.h"
#include "core/Platform.h"
#include "parser/DeckScan.h"
#include "parser/KFileReader.h"
#include "parser/OutputGuard.h"
#include "parser/Prestress.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/Sha256.h"
#include "util/StagedWrite.h"
#include "util/Utf8.h"
#include "util/YamlTree.h"
#include "util/YamlUnknownKey.h"

#include <iostream>
#include <sstream>

using namespace KooRemapper;

namespace {

constexpr const char* kOp = "prestressgate";

std::string q(const std::string& s) { return json::quote(util::validUtf8(s)); }

int gate(const std::string& yamlFile, ConsoleOutput& console) {
    const auto stop = [&](const std::string& s) { std::cout.flush(); std::cerr << "[ERROR] [" << kOp << "] " << s << "\n"; return 1; };
    std::string model, manifestPath, setinstall, report;
    {
        YamlKeyGuard guard("prestressgate", {"model", "manifest", "setinstall", "report"});
        const json::Value y = yamltree::read(yamlFile);
        const size_t cut = yamlFile.find_last_of("/\\");
        const std::string dir = cut == std::string::npos ? std::string() : yamlFile.substr(0, cut);
        for (const auto& [key, v] : y.obj) {
            if (const auto w = guard.check(key); !w.empty()) { console.warning(w); continue; }
            if (v.isNull()) continue;
            if (v.type != json::Value::Type::String) return stop(key + " 는 파일 하나다");
            (key == "model" ? model : key == "manifest" ? manifestPath : key == "setinstall" ? setinstall : report) = yamlResolvePath(dir, v.s);
        }
    }
    if (model.empty()) return stop("model: 이 필요하다(실행 덱)");
    if (manifestPath.empty()) return stop("manifest: 가 필요하다(pressmap 이 낸 <이름>.prestress.json)");
    if (report.empty()) {
        const bool dotK = model.size() > 2 && deckscan::upper(model.substr(model.size() - 2)) == ".K";
        report = (dotK ? model.substr(0, model.size() - 2) : model) + "_prestressgate.json";
    }
    {
        auto reads = output_guard::configAndModel(yamlFile, model);
        reads.push_back({manifestPath, "manifest"});
        if (!setinstall.empty()) reads.push_back({setinstall, "setinstall"});
        std::string why;
        if (output_guard::findClash({report}, reads, why)) return stop(why);
    }

    json::Value manifest;
    prestress::DeckView deck;
    Mesh mesh;
    prestress::Bundle bundle;
    std::string manifestSha, why;
    try {
        std::string body = prestress::readBytes(manifestPath);
        manifestSha = util::sha256Hex(body);
        json::stripBom(body);
        if (!json::parse(body, manifest, why)) return stop("이력을 읽지 못했다(" + manifestPath + ") — " + why);
        const json::Value* schema = manifest.type == json::Value::Type::Object ? manifest.get("schema") : nullptr;
        const json::Value* parts = schema ? manifest.get("parts") : nullptr;
        if (!schema || schema->s != "prestress.manifest/1") return stop("prestress.manifest/1 이 아니다: " + manifestPath);
        if (!parts || parts->arr.empty()) return stop("이력에 parts 가 없다 — 견줄 초기응력이 없다: " + manifestPath);
        if (!setinstall.empty() && !prestress::openBundle(setinstall, bundle, why)) return stop("설치 정보를 읽지 못했다 — " + why);
        deck = prestress::openDeck(model);
        mesh = KFileReader().readFileWithIncludes(model);
    } catch (const std::exception& e) { return stop(e.what()); }

    auto v = prestress::check(deck, mesh, manifest, bundle.jsonSha);
    if (const std::string w = midorder::tet10OrderWarning(mesh); !w.empty()) v.warnings.push_back(w);
    std::ostringstream j;
    j << "{\n  \"format\": \"kooremapper.prestressgate\",\n  \"version\": 1,\n  \"by\": " << q(std::string("KooRemapper ") + kVersion + "+" + buildCommit())
      << ",\n  \"model\": " << q(Platform::getFilename(model)) << ",\n  \"manifest\": {\"name\": " << q(Platform::getFilename(manifestPath)) << ", \"sha256\": \"" << manifestSha << "\"}"
      << ",\n  \"setinstall\": " << (setinstall.empty() ? std::string("null") : q(Platform::getFilename(setinstall))) << ",\n  \"ok\": " << (v.blocks.empty() ? "true" : "false")
      << ",\n  \"elements\": {\"stress\": " << v.stressElements << ", \"refgeom\": " << v.refgeomElements << "},\n  \"blocks\": [";
    for (size_t k = 0; k < v.blocks.size(); ++k) j << (k ? "," : "") << "\n    {\"code\": " << q(v.blocks[k].code) << ", \"count\": " << v.blocks[k].count << ", \"detail\": " << q(v.blocks[k].detail) << "}";
    j << (v.blocks.empty() ? "" : "\n  ") << "],\n  \"warnings\": [";
    for (size_t k = 0; k < v.warnings.size(); ++k) j << (k ? ", " : "") << q(v.warnings[k]);
    j << "]\n}\n";
    staged_write::StagedFiles staged;
    if (!staged.writeText(report, j.str(), why) || !staged.commit(report, why)) return stop("보고를 쓰지 못했다 — " + staged.unstage(why));
    for (const auto& n : staged.takeNotes()) n.warn ? console.warning(n.text) : console.info(n.text);

    console.info("초기응력 요소 " + std::to_string(v.stressElements) + " · 기준 형상 요소 " + std::to_string(v.refgeomElements));
    for (const auto& w : v.warnings) console.warning(w);
    console.info("Report: " + report);
    if (v.blocks.empty()) {
        console.success("초기응력이 이력과 맞는다");
        return 0;
    }
    std::cout.flush();
    for (const auto& b : v.blocks) std::cerr << "[ERROR] [" << kOp << "] " << b.code << " — " << b.detail << "\n";
    return 5;
}

}  // namespace

int runPrestressGate(const std::string& yamlFile, ConsoleOutput& console) {
    try {
        return gate(yamlFile, console);
    } catch (const YamlNumberError& e) {
        std::cout.flush();
        std::cerr << "[ERROR] [" << kOp << "] " << e.what() << "\n";
        return 1;
    } catch (const std::exception& e) {
        std::cout.flush();
        std::cerr << "[ERROR] [" << kOp << "] 내부 오류 — " << e.what() << "\n";
        return 2;
    }
}
