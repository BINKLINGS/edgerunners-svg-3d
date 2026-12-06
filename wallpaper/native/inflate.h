#pragma once
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <vector>

namespace edgerunners_inflate {

struct HuffTree {
    uint16_t counts[16]{};
    uint16_t symbols[288]{};
    int num_syms = 0;

    bool build(const uint8_t* lengths, int count) {
        std::memset(counts, 0, sizeof(counts));
        num_syms = count;
        for (int i = 0; i < count; ++i) {
            if (lengths[i] > 15) return false;
            counts[lengths[i]]++;
        }
        if (counts[0] == count) return true;

        int left = 1;
        for (int len = 1; len <= 15; ++len) {
            left <<= 1;
            left -= counts[len];
            if (left < 0) return false;
        }

        uint16_t offs[16]{};
        for (int len = 1; len < 15; ++len) {
            offs[len + 1] = offs[len] + counts[len];
        }
        for (int sym = 0; sym < count; ++sym) {
            uint8_t len = lengths[sym];
            if (len != 0) {
                symbols[offs[len]++] = static_cast<uint16_t>(sym);
            }
        }
        return true;
    }
};

class BitReader {
public:
    BitReader(const uint8_t* data, size_t len) : m_data(data), m_len(len) {}

    bool read_bits(int n, uint32_t& out) {
        while (m_bitcount < n) {
            if (m_pos >= m_len) return false;
            m_bitbuf |= static_cast<uint32_t>(m_data[m_pos++]) << m_bitcount;
            m_bitcount += 8;
        }
        out = m_bitbuf & ((1u << n) - 1u);
        m_bitbuf >>= n;
        m_bitcount -= n;
        return true;
    }

    bool read_stored(std::vector<uint8_t>& out) {
        m_bitbuf = 0;
        m_bitcount = 0;
        if (m_pos + 4 > m_len) return false;
        uint16_t len = static_cast<uint16_t>(m_data[m_pos]) | (static_cast<uint16_t>(m_data[m_pos + 1]) << 8);
        uint16_t nlen = static_cast<uint16_t>(m_data[m_pos + 2]) | (static_cast<uint16_t>(m_data[m_pos + 3]) << 8);
        m_pos += 4;
        if (len != static_cast<uint16_t>(~nlen)) return false;
        if (m_pos + len > m_len) return false;
        out.insert(out.end(), m_data + m_pos, m_data + m_pos + len);
        m_pos += len;
        return true;
    }

    bool decode_symbol(const HuffTree& tree, int& sym_out) {
        int code = 0;
        int first = 0;
        int index = 0;
        for (int len = 1; len <= 15; ++len) {
            uint32_t b = 0;
            if (!read_bits(1, b)) return false;
            code |= static_cast<int>(b);
            int count = tree.counts[len];
            if (code - count < first) {
                sym_out = tree.symbols[index + (code - first)];
                return true;
            }
            index += count;
            first += count;
            first <<= 1;
            code <<= 1;
        }
        return false;
    }

private:
    const uint8_t* m_data;
    size_t m_len;
    size_t m_pos = 0;
    uint32_t m_bitbuf = 0;
    int m_bitcount = 0;
};

inline bool decompress_raw(const uint8_t* src, size_t src_len, size_t expected_len, std::vector<uint8_t>& out) {
    static const uint16_t kLenBase[29] = {
        3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
        35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258
    };
    static const uint8_t kLenExtra[29] = {
        0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2,
        3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0
    };
    static const uint16_t kDistBase[30] = {
        1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193,
        257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577
    };
    static const uint8_t kDistExtra[30] = {
        0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6,
        7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13
    };
    static const uint8_t kClOrder[19] = {
        16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15
    };

    out.clear();
    if (expected_len > 0) out.reserve(expected_len);

    BitReader br(src, src_len);
    uint32_t bfinal = 0;
    do {
        uint32_t btype = 0;
        if (!br.read_bits(1, bfinal) || !br.read_bits(2, btype)) return false;

        if (btype == 0) {
            if (!br.read_stored(out)) return false;
            continue;
        }
        if (btype > 2) return false;

        HuffTree lit_tree, dist_tree;
        if (btype == 1) {
            uint8_t lit_lens[288];
            uint8_t dist_lens[32];
            for (int i = 0; i <= 143; ++i) lit_lens[i] = 8;
            for (int i = 144; i <= 255; ++i) lit_lens[i] = 9;
            for (int i = 256; i <= 279; ++i) lit_lens[i] = 7;
            for (int i = 280; i <= 287; ++i) lit_lens[i] = 8;
            for (int i = 0; i < 32; ++i) dist_lens[i] = 5;
            if (!lit_tree.build(lit_lens, 288) || !dist_tree.build(dist_lens, 32)) return false;
        } else {
            uint32_t hlit = 0, hdist = 0, hclen = 0;
            if (!br.read_bits(5, hlit) || !br.read_bits(5, hdist) || !br.read_bits(4, hclen)) return false;
            int nlit = static_cast<int>(hlit) + 257;
            int ndist = static_cast<int>(hdist) + 1;
            int ncl = static_cast<int>(hclen) + 4;
            if (nlit > 286 || ndist > 30) return false;

            uint8_t cl_lens[19]{};
            for (int i = 0; i < ncl; ++i) {
                uint32_t v = 0;
                if (!br.read_bits(3, v)) return false;
                cl_lens[kClOrder[i]] = static_cast<uint8_t>(v);
            }
            HuffTree cl_tree;
            if (!cl_tree.build(cl_lens, 19)) return false;

            uint8_t all_lens[320]{};
            int idx = 0;
            const int total = nlit + ndist;
            while (idx < total) {
                int sym = 0;
                if (!br.decode_symbol(cl_tree, sym)) return false;
                if (sym < 16) {
                    all_lens[idx++] = static_cast<uint8_t>(sym);
                } else {
                    uint8_t rep_val = 0;
                    int rep_cnt = 0;
                    uint32_t extra = 0;
                    if (sym == 16) {
                        if (idx == 0 || !br.read_bits(2, extra)) return false;
                        rep_val = all_lens[idx - 1];
                        rep_cnt = 3 + static_cast<int>(extra);
                    } else if (sym == 17) {
                        if (!br.read_bits(3, extra)) return false;
                        rep_cnt = 3 + static_cast<int>(extra);
                    } else {
                        if (!br.read_bits(7, extra)) return false;
                        rep_cnt = 11 + static_cast<int>(extra);
                    }
                    if (idx + rep_cnt > total) return false;
                    for (int r = 0; r < rep_cnt; ++r) all_lens[idx++] = rep_val;
                }
            }
            if (all_lens[256] == 0) return false;
            if (!lit_tree.build(all_lens, nlit) || !dist_tree.build(all_lens + nlit, ndist)) return false;
        }

        for (;;) {
            int sym = 0;
            if (!br.decode_symbol(lit_tree, sym)) return false;
            if (sym < 256) {
                out.push_back(static_cast<uint8_t>(sym));
            } else if (sym == 256) {
                break;
            } else {
                int len_idx = sym - 257;
                if (len_idx < 0 || len_idx >= 29) return false;
                uint32_t extra = 0;
                if (kLenExtra[len_idx] > 0 && !br.read_bits(kLenExtra[len_idx], extra)) return false;
                size_t match_len = kLenBase[len_idx] + extra;

                int dist_sym = 0;
                if (!br.decode_symbol(dist_tree, dist_sym) || dist_sym >= 30) return false;
                uint32_t dist_extra = 0;
                if (kDistExtra[dist_sym] > 0 && !br.read_bits(kDistExtra[dist_sym], dist_extra)) return false;
                size_t dist = kDistBase[dist_sym] + dist_extra;
                if (dist == 0 || dist > out.size()) return false;

                size_t copy_pos = out.size() - dist;
                for (size_t k = 0; k < match_len; ++k) {
                    out.push_back(out[copy_pos + k]);
                }
            }
        }
    } while (!bfinal);

    return expected_len == 0 || out.size() == expected_len;
}

} // namespace edgerunners_inflate
