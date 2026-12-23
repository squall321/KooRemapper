// 공용 임시 폴더에 덱 사본 자리 하나를 잡는 함수 — 나만 읽는 권한 · 새로 만들기 · 이름에 프로세스 번호
#pragma once

#include <chrono>
#include <filesystem>
#include <string>
#ifdef _WIN32
#include <process.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif

namespace KooRemapper {

// 빈 파일을 먼저 만들어 이름을 잡는다(0600 · O_EXCL — 덱 본문을 다른 계정이 읽지 못하고, 남이 놓아 둔 이름을 따라가지 않는다). 못 만들면 빈 경로.
//   지우는 것은 부르는 쪽이다. 앞머리 `.kr_tmp_` — 죽은 잡이 남겨도 산출로 올리지 않는다
inline std::filesystem::path reserveTempDeck(const std::string& tag) {
    std::error_code ec;
    const auto dir = std::filesystem::temp_directory_path(ec);   // 못 정하면 빈 경로 — 지금 폴더에 만든다
#ifdef _WIN32
    const long long pid = _getpid();
#else
    const long long pid = ::getpid();
#endif
    const std::filesystem::path p =
        dir / (".kr_tmp_" + tag + "_" + std::to_string(pid) + "_" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + ".k");
#ifndef _WIN32
    const int fd = ::open(p.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) return {};
    ::close(fd);
#endif
    return p;
}

}  // namespace KooRemapper
