// SPDX-License-Identifier: MIT
#pragma once

// Read-only TES4 directory tables for clients that only occasionally request
// file contents. The original rsm-bsa reader remains the fallback. Neither
// hashes nor file names are regenerated from paths during enumeration.
#include <bsa/tes4.hpp>
#include <mmio/mmio.hpp>

#include <algorithm>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <functional>
#include <memory>
#include <optional>
#include <span>
#include <string_view>
#include <utility>
#include <variant>
#include <vector>

namespace startup::bsa_index {
using Bytes = std::span<const std::byte>;

struct Key {
    std::uint64_t value{};
    std::string_view text;
    [[nodiscard]] std::string_view name() const noexcept { return text; }
};

struct Entry {
    std::uint32_t offset{}, encoded{};

    [[nodiscard]] bool compressed() const noexcept { return (encoded & 0x40000000u) != 0; }
    [[nodiscard]] std::uint32_t size() const noexcept { return encoded & 0x3fffffffu; }
};

using File = std::pair<Key, Entry>;
using Directory = std::pair<Key, std::span<const File>>;

class View {
    std::vector<File> files_;
    std::vector<Directory> directories_;

    template<class T>
    static T number(Bytes source, std::size_t at) noexcept {
        T result;
        std::memcpy(&result, source.data() + at, sizeof result);
        return result;
    }

    template<class Items>
    static bool order(Items& items) {
        const auto less = [](const auto& a, const auto& b) { return a.first.value < b.first.value; };
        if (!std::is_sorted(items.begin(), items.end(), less))
            std::sort(items.begin(), items.end(), less);
        return std::adjacent_find(items.begin(), items.end(), [](const auto& a, const auto& b) {
            return a.first.value == b.first.value;
        }) == items.end();
    }

    template<class Items>
    static auto find(const Items& items, std::uint64_t value) noexcept {
        return std::lower_bound(items.begin(), items.end(), value,
            [](const auto& item, auto target) { return item.first.value < target; });
    }

    bool parse(Bytes source) {
        static_assert(std::endian::native == std::endian::little && sizeof(std::size_t) >= 8);
        if (source.size() < 36 || std::memcmp(source.data(), "BSA\0", 4) != 0) return false;
        auto u32 = [source](std::size_t at) { return number<std::uint32_t>(source, at); };
        const auto flags = u32(12);
        // Windows SE/AE, standard table layout, both sets of names present.
        // Embedded names, console archives and unknown flags use rsm-bsa.
        if (u32(4) != 105 || u32(8) != 36 || (flags & 3u) != 3u || (flags & ~0xbfu) != 0) return false;
        const std::size_t dirs = u32(16), files = u32(20);
        const std::size_t dirNames = u32(24), fileNames = u32(28);
        std::size_t cursor = 36 + dirs * 24;
        const std::size_t recordsEnd = cursor + dirs + dirNames + files * 16;
        const std::size_t namesEnd = recordsEnd + fileNames;
        if (namesEnd > source.size() || namesEnd > 128u * 1024u * 1024u ||
            dirs > 262144 || files > 2000000 || dirNames < dirs || fileNames < 2 * files)
            return false;
        auto nameCursor = recordsEnd;
        files_.reserve(files);
        directories_.reserve(dirs);
        const auto* chars = reinterpret_cast<const char*>(source.data());
        for (std::size_t d = 0; d < dirs; ++d) {
            // Some writers have invalid stored directory offsets. Like rsm-bsa,
            // consume contiguous file blocks using the per-directory counts.
            const std::size_t record = 36 + d * 24;
            const auto folderHash = number<std::uint64_t>(source, record);
            const std::size_t count = u32(record + 8);
            if (cursor >= recordsEnd || count > files - files_.size()) return false;
            const std::size_t len = std::to_integer<unsigned>(source[cursor++]);
            if (len == 0 || len + count * 16 > recordsEnd - cursor || chars[cursor + len - 1] != 0)
                return false;
            const Key folder{folderHash, {chars + cursor, len - 1}};
            cursor += len;
            const auto first = files_.size();
            for (std::size_t f = 0; f < count; ++f, cursor += 16) {
                const auto hash = number<std::uint64_t>(source, cursor);
                const auto encoded = u32(cursor + 8);
                const auto position = u32(cursor + 12);
                if ((position & 0x80000000u) || nameCursor >= namesEnd) return false;
                const Entry item{position, encoded ^ ((flags & 4u) ? 0x40000000u : 0u)};
                if ((item.compressed() && item.size() < 4) || position < namesEnd ||
                    position > source.size() || item.size() > source.size() - position) return false;
                const auto* firstName = chars + nameCursor;
                const auto* end = static_cast<const char*>(std::memchr(firstName, 0, namesEnd - nameCursor));
                if (!end || end == firstName) return false;
                const auto length = static_cast<std::size_t>(end - firstName);
                files_.emplace_back(Key{hash, {firstName, length}}, item);
                nameCursor += length + 1;
            }
            auto entries = std::span<File>(files_).subspan(first, count);
            if (!order(entries)) return false;
            directories_.emplace_back(folder, entries);
        }
        // Unused bytes after the last filename are outside the index.
        return cursor == recordsEnd && files_.size() == files && order(directories_);
    }

public:
    View() = default;
    View(const View&) = delete;
    View& operator=(const View&) = delete;
    View(View&&) noexcept = default;
    View& operator=(View&&) noexcept = default;

    // The caller keeps the read-only mapping alive. Failure never exposes a
    // partial table. Use Archive for an owning mapping plus native fallback.
    static std::optional<View> open(Bytes bytes) {
        View candidate;
        if (!candidate.parse(bytes)) return std::nullopt;
        return candidate;
    }
    [[nodiscard]] const auto& directories() const noexcept { return directories_; }
    [[nodiscard]] std::size_t count() const noexcept { return files_.size(); }
    [[nodiscard]] const Entry* lookup(std::uint64_t folder, std::uint64_t name) const noexcept {
        const auto d = find(directories_, folder);
        if (d == directories_.end() || d->first.value != folder) return nullptr;
        const auto f = find(d->second, name);
        if (f == d->second.end() || f->first.value != name) return nullptr;
        return &f->second;
    }
};

class Archive {
    struct Mapped {
        mmio::mapped_file_source source;
        View view;
    };
    std::variant<bsa::tes4::archive, std::unique_ptr<const Mapped>> storage_;
    using Native = bsa::tes4::archive;

public:
    Archive() = default;
    Archive(Archive&&) noexcept = default;
    Archive& operator=(Archive&&) noexcept = default;
    Archive(const Archive&) = delete;
    Archive& operator=(const Archive&) = delete;

    [[nodiscard]] const View* index() const noexcept {
        const auto* p = std::get_if<1>(&storage_);
        return p && *p ? &(*p)->view : nullptr;
    }
    void clear() { if (storage_.index() != 0) storage_.emplace<0>(); else std::get<0>(storage_).clear(); }

    bsa::tes4::version read(const std::filesystem::path& path, bool enabled) {
        clear();
        if (enabled) {
            auto file = std::make_unique<Mapped>();
            if (file->source.open(path)) {
                auto view = View::open({file->source.data(), file->source.size()});
                if (view) {
                    file->view = std::move(*view);
                    storage_.emplace<1>(std::move(file));
                    return bsa::tes4::version::sse;
                }
            }
        }
        return std::get<0>(storage_).read(path);
    }

    template<class Visitor>
    void visit(Visitor&& visitor) const {
        if (const auto* fast = index()) {
            for (const auto& [dir, entries] : fast->directories()) visitor(dir, entries);
        } else {
            for (const auto& [dir, entries] : std::get<0>(storage_)) visitor(dir, entries);
        }
    }

    // All file and name views are borrowed only for the duration of the call.
    // Nothing is cached on demand, so concurrent readers never change the index.
    template<class Visitor>
    bool with_file(const Native::key_type& folder, const bsa::tes4::directory::key_type& name,
                   Visitor&& visitor) const {
        if (const auto* fast = index()) {
            const auto* entry = fast->lookup(folder.hash().numeric(), name.hash().numeric());
            if (!entry) return false;
            const auto& mapped = std::get<1>(storage_)->source;
            auto bytes = Bytes(mapped.data(), mapped.size()).subspan(entry->offset, entry->size());
            std::optional<std::size_t> original;
            if (entry->compressed()) {
                std::uint32_t size;
                std::memcpy(&size, bytes.data(), sizeof size);
                original = size;
                bytes = bytes.subspan(sizeof size);
            }
            bsa::tes4::file file;
            file.set_data(bytes, original);
            std::invoke(visitor, std::as_const(file));
            return true;
        }
        const auto& file = std::get<0>(storage_)[folder][name];
        if (!file) return false;
        std::invoke(visitor, *file);
        return true;
    }
};
} // namespace startup::bsa_index
