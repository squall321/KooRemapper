// zip 의 중앙 목록을 따라 파일마다 풀고 CRC 를 맞춰 본다
#include "util/ZipRead.h"

#include <array>
#include <cstdint>
#include <fstream>
#include <sstream>
#include <vector>

namespace KooRemapper {
namespace zipread {

namespace {

constexpr size_t kLimit = size_t(2) << 30;

uint32_t le(const std::string& s, size_t at, int n) {
    uint32_t v = 0;
    for (int k = n - 1; k >= 0; --k) v = v << 8 | static_cast<unsigned char>(s[at + static_cast<size_t>(k)]);
    return v;
}

uint32_t crc32(const std::string& s) {
    static const std::array<uint32_t, 256> table = [] {
        std::array<uint32_t, 256> t{};
        for (uint32_t i = 0; i < 256; ++i) {
            uint32_t c = i;
            for (int k = 0; k < 8; ++k) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            t[i] = c;
        }
        return t;
    }();
    uint32_t c = 0xFFFFFFFFu;
    for (unsigned char b : s) c = table[(c ^ b) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

// RFC 1951 — 길이마다의 부호 수로 푸는 허프만
struct Huffman {
    std::array<uint16_t, 16> count{};
    std::vector<uint16_t> symbol;
    bool build(const uint8_t* len, size_t n) {
        count.fill(0);
        for (size_t i = 0; i < n; ++i) ++count[len[i]];
        count[0] = 0;
        int left = 1;
        for (size_t k = 1; k < 16; ++k) if ((left = left * 2 - count[k]) < 0) return false;
        std::array<uint16_t, 16> at{};
        for (size_t k = 1; k < 15; ++k) at[k + 1] = static_cast<uint16_t>(at[k] + count[k]);
        symbol.assign(n, 0);
        for (size_t i = 0; i < n; ++i) if (len[i]) symbol[at[len[i]]++] = static_cast<uint16_t>(i);
        return true;
    }
};

struct Inflate {
    const std::string& in;
    size_t at, end, limit;
    std::string out;
    uint32_t hold = 0;
    int have = 0;
    bool bad = false;

    uint32_t bits(int n) {
        while (have < n) {
            if (at >= end) { bad = true; return 0; }
            hold |= static_cast<uint32_t>(static_cast<unsigned char>(in[at++])) << have;
            have += 8;
        }
        const uint32_t v = n ? hold & ((1u << n) - 1) : 0;
        hold >>= n;
        have -= n;
        return v;
    }
    int decode(const Huffman& h) {
        int code = 0, first = 0, index = 0;
        for (size_t k = 1; k < 16; ++k) {
            code |= static_cast<int>(bits(1));
            if (bad) return -1;
            const int c = h.count[k];
            if (code - c < first) return h.symbol[static_cast<size_t>(index + code - first)];
            index += c;
            first = (first + c) << 1;
            code <<= 1;
        }
        bad = true;
        return -1;
    }
    bool codes(const Huffman& lit, const Huffman& dist) {
        static const uint16_t lb[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
        static const uint8_t le_[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
        static const uint16_t db[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
        static const uint8_t de[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
        for (;;) {
            const int s = decode(lit);
            if (bad || out.size() > limit) return false;
            if (s < 256) { out.push_back(static_cast<char>(s)); continue; }
            if (s == 256) return true;
            if (s > 285) return false;
            const size_t len = lb[s - 257] + bits(le_[s - 257]);
            const int d = decode(dist);
            if (bad || d > 29) return false;
            const size_t back = db[d] + bits(de[d]);
            if (bad || back > out.size()) return false;
            for (size_t k = 0; k < len; ++k) out.push_back(out[out.size() - back]);
        }
    }
    bool run() {
        for (bool last = false; !last;) {
            last = bits(1) != 0;
            const uint32_t type = bits(2);
            if (bad || type == 3) return false;
            if (type == 0) {
                hold = 0;
                have = 0;
                if (at + 4 > end) return false;
                const size_t n = le(in, at, 2);
                at += 4;
                if (at + n > end || out.size() + n > limit) return false;
                out.append(in, at, n);
                at += n;
                continue;
            }
            uint8_t len[320] = {0};
            size_t nl = 288, nd = 30;
            if (type == 1) {
                for (size_t i = 0; i < 288; ++i) len[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
                for (size_t i = 0; i < 30; ++i) len[288 + i] = 5;
            } else {
                static const uint8_t order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
                nl = bits(5) + 257;
                nd = bits(5) + 1;
                const size_t nc = bits(4) + 4;
                if (bad || nl > 286 || nd > 30) return false;
                uint8_t cl[19] = {0};
                for (size_t i = 0; i < nc; ++i) cl[order[i]] = static_cast<uint8_t>(bits(3));
                Huffman h;
                if (bad || !h.build(cl, 19)) return false;
                for (size_t i = 0; i < nl + nd;) {
                    const int s = decode(h);
                    if (bad) return false;
                    if (s < 16) { len[i++] = static_cast<uint8_t>(s); continue; }
                    if (s == 16 && i == 0) return false;
                    const uint8_t v = s == 16 ? len[i - 1] : 0;
                    const size_t n = s == 16 ? 3 + bits(2) : s == 17 ? 3 + bits(3) : 11 + bits(7);
                    if (bad || i + n > nl + nd) return false;
                    for (size_t k = 0; k < n; ++k) len[i++] = v;
                }
            }
            Huffman lit, dist;
            if (!lit.build(len, nl) || !dist.build(len + nl, nd) || !codes(lit, dist)) return false;
        }
        return true;
    }
};

}  // namespace

bool read(const std::string& path, std::map<std::string, std::string>& files, std::string& why) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) { why = "열 수 없다: " + path; return false; }
    std::stringstream buf;
    buf << f.rdbuf();
    const std::string z = buf.str();
    size_t eocd = std::string::npos;
    if (z.size() >= 22)
        for (size_t p = z.size() - 22;; --p) {
            if (le(z, p, 4) == 0x06054b50u) { eocd = p; break; }
            if (p == 0 || z.size() - p > 22 + 65535) break;
        }
    if (eocd == std::string::npos) { why = "zip 이 아니다(끝 표지가 없다): " + path; return false; }
    const size_t n = le(z, eocd + 10, 2);
    size_t at = le(z, eocd + 16, 4), total = 0;
    if (n == 0xFFFF || at == 0xFFFFFFFFu) { why = "zip64 묶음은 읽지 않는다: " + path; return false; }
    for (size_t k = 0; k < n; ++k) {
        if (at + 46 > z.size() || le(z, at, 4) != 0x02014b50u) { why = "zip 의 목록이 깨졌다: " + path; return false; }
        const uint32_t flag = le(z, at + 8, 2), method = le(z, at + 10, 2), crc = le(z, at + 16, 4);
        const size_t packed = le(z, at + 20, 4), size = le(z, at + 24, 4), nameLen = le(z, at + 28, 2), extra = le(z, at + 30, 2), note = le(z, at + 32, 2), local = le(z, at + 42, 4);
        if (at + 46 + nameLen > z.size()) { why = "zip 의 목록이 깨졌다: " + path; return false; }
        const std::string name = z.substr(at + 46, nameLen);
        at += 46 + nameLen + extra + note;
        if (!name.empty() && name.back() == '/') continue;   // 폴더
        if (flag & 1) { why = "암호가 걸린 묶음이다: " + name; return false; }
        if (local + 30 > z.size() || le(z, local, 4) != 0x04034b50u) { why = "zip 의 머리가 깨졌다: " + name; return false; }
        const size_t data = local + 30 + le(z, local + 26, 2) + le(z, local + 28, 2);
        if (data + packed > z.size()) { why = "zip 이 잘렸다: " + name; return false; }
        if ((total += size) > kLimit) { why = "푼 크기가 2 GiB 를 넘는다: " + path; return false; }
        std::string body;
        if (method == 0) body = z.substr(data, packed);
        else if (method == 8) {
            Inflate inf{z, data, data + packed, size, {}};
            inf.out.reserve(size);
            if (!inf.run()) { why = "압축을 풀지 못했다: " + name; return false; }
            body = std::move(inf.out);
        } else { why = "모르는 압축이다(" + std::to_string(method) + "): " + name; return false; }
        if (body.size() != size || crc32(body) != crc) { why = "크기나 CRC 가 목록과 다르다: " + name; return false; }
        if (!files.emplace(name, std::move(body)).second) { why = "같은 이름이 두 번 들었다: " + name; return false; }
    }
    return true;
}

}  // namespace zipread
}  // namespace KooRemapper
