// zip 묶음 하나를 메모리로 읽는다 — 저장(0)과 deflate(8)만, 풀어 쓰지 않는다
#pragma once

#include <map>
#include <string>

namespace KooRemapper {
namespace zipread {

// StepForge 의 설치 정보(setinstall)가 zip 으로 온다. 외부 라이브러리를 더하지 않으려고 풀기를 여기 둔다(Sha256.h 와 같은 까닭).
// 이름 → 내용. 못 읽으면 false 와 까닭 — 중앙 목록이 없다 · 암호 · zip64 · 모르는 압축 · CRC 가 다르다 · 같은 이름 두 번 · 푼 크기의 합이 2 GiB 를 넘는다.
bool read(const std::string& path, std::map<std::string, std::string>& files, std::string& why);

}  // namespace zipread
}  // namespace KooRemapper
