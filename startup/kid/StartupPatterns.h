#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <queue>
#include <string_view>
#include <vector>

namespace Startup
{
    // One live bit per rule, in the order chosen by KID's dependency resolver.
    class Candidates
    {
        std::vector<std::uint64_t> words;
    public:
        explicit Candidates(std::size_t size) : words((size + 63) / 64) {}
        void mark(std::size_t n) { words[n / 64] |= std::uint64_t{1} << (n % 64); }
        bool contains(std::size_t n) const { return (words[n / 64] >> (n % 64)) & 1; }
        void merge(const Candidates& mask)
        {
            for (std::size_t i = 0; i < words.size(); ++i) words[i] |= mask.words[i];
        }
        template<class F>
        void ordered(F&& visit)
        {
            // A match can wake later rules, including ones in this same word.
            // KID never goes back to retest an earlier rule.
            for (std::size_t i = 0; i < words.size(); ++i) {
                auto pending = words[i];
                while (pending) {
                    auto bit = std::countr_zero(pending);
                    visit(i * 64 + bit);
                    pending = words[i] & (UINT64_MAX << bit << 1);
                }
            }
        }
    };

    inline unsigned char fold(unsigned char c)
    {
        return c >= 'a' && c <= 'z' ? static_cast<unsigned char>(c - 32) : c;
    }

    // Aho-Corasick over bytes. This only nominates candidates. The original
    // filter still decides whether a hit came from the correct field.
    class Patterns
    {
        struct Node {
            std::array<std::uint32_t, 256> next{};
            std::uint32_t fail{};
            std::uint32_t suffix{};
            std::vector<std::size_t> ids;
        };
        std::vector<Node> nodes{1};
    public:
        void add(std::string_view pattern, std::size_t id)
        {
            std::uint32_t p = 0;
            for (unsigned char c : pattern) {
                auto n = nodes[p].next[fold(c)];
                if (!n) {
                    n = static_cast<std::uint32_t>(nodes.size());
                    nodes[p].next[fold(c)] = n;
                    nodes.emplace_back();
                }
                p = n;
            }
            nodes[p].ids.push_back(id);
        }
        void build()
        {
            std::queue<std::uint32_t> todo;
            for (auto n : nodes.front().next) if (n) todo.push(n);
            while (!todo.empty()) {
                auto& cur = nodes[todo.front()];
                todo.pop();
                for (std::size_t c = 0; c < 256; ++c) {
                    auto& n = cur.next[c];
                    auto f = nodes[cur.fail].next[c];
                    if (n) {
                        nodes[n].fail = f;
                        nodes[n].suffix = nodes[f].ids.empty() ? nodes[f].suffix : f;
                        todo.push(n);
                    } else n = f;
                }
            }
        }
        void scan(std::string_view value, Candidates& out) const
        {
            if (nodes.size() == 1) return;
            std::uint32_t p = 0;
            for (unsigned char c : value) {
                p = nodes[p].next[fold(c)];
                for (auto n = p; n; n = nodes[n].suffix)
                    for (auto id : nodes[n].ids) out.mark(id);
            }
        }
    };
}
