#pragma once

#include <cstddef>
#include <functional>
#include <memory>
#include <utility>
#include <variant>

namespace startup {
    // Store a single value without allocating buckets. Promote in the original
    // insertion order so that the existing container still breaks all ties.
    template<class T, class Set>
    class InlineSet {
        std::variant<std::monostate, T, std::unique_ptr<Set>> data;
    public:
        template<class U>
        void emplace(U&& value) {
            if (data.index() == 0) {
                data.template emplace<1>(std::forward<U>(value));
            } else if (data.index() == 1) {
                auto& old = std::get<1>(data);
                if (old == value) return;
                auto many = std::make_unique<Set>();
                many->emplace(old);
                many->emplace(std::forward<U>(value));
                data.template emplace<2>(std::move(many));
            } else {
                std::get<2>(data)->emplace(std::forward<U>(value));
            }
        }
        std::size_t size() const {
            if (data.index() == 0) return 0;
            return data.index() == 1 ? 1 : std::get<2>(data)->size();
        }
        bool empty() const { return size() == 0; }
        const T& first() const {
            if (data.index() == 1) return std::get<1>(data);
            return *std::get<2>(data)->begin();
        }
        template<class F>
        void visit(F&& action) const {
            if (data.index() == 1) action(std::get<1>(data));
            else if (data.index() == 2)
                for (const auto& value : *std::get<2>(data)) action(value);
        }
    };

    template<class K, class T, class Map>
    class InlineMap {
        std::variant<std::monostate, std::pair<K, T>, std::unique_ptr<Map>> data;
    public:
        T& operator[](const K& key) {
            if (data.index() == 0)
                return data.template emplace<1>(key, T{}).second;
            if (data.index() == 1) {
                auto& old = std::get<1>(data);
                if (old.first == key) return old.second;
                auto many = std::make_unique<Map>();
                (*many)[old.first] = std::move(old.second);
                data.template emplace<2>(std::move(many));
            }
            return (*std::get<2>(data))[key];
        }
        template<class F>
        void visit(F&& action) const {
            if (data.index() == 1) {
                const auto& [k,v] = std::get<1>(data);
                action(k, v);
            } else if (data.index() == 2) {
                for (const auto& [k,v] : *std::get<2>(data)) action(k, v);
            }
        }
    };
}
