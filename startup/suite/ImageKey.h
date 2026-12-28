#pragma once
#include "PluginImage.h"

namespace startup::suite {
    // Names one build of a plugin by its code. Where a plugin gets its memory is changed only for
    // builds that an audit has watched.
    struct ImageKey {
        DWORD time{}, size{};
        std::uint64_t code{};
        bool operator==(const ImageKey&) const = default;

        static ImageKey of(HMODULE module) { return read(module, nullptr); }
        // Reads the code only if the list has a build with this time and size. Otherwise the code is 0.
        static ImageKey of(HMODULE module, std::span<const ImageKey> list) { return read(module, &list); }
        // Only up to the end of the last function. MinGW puts an absolute address behind it, which changes with every load.
        static ImageKey ofFunctions(HMODULE module) { return read(module, nullptr, true); }
        bool in(std::span<const ImageKey> list) const { return std::ranges::find(list, *this) != list.end(); }

    private:
        static ImageKey read(HMODULE module, const std::span<const ImageKey>* list, bool functions = false) {
            const auto image = PluginImage::mapped(module);
            if (!image.base) return {};
            const auto header = image.read<DWORD>(offsetof(IMAGE_DOS_HEADER, e_lfanew));
            ImageKey key{image.read<DWORD>(header + offsetof(IMAGE_NT_HEADERS64, FileHeader.TimeDateStamp)),
                         static_cast<DWORD>(image.data.size())};
            if (list && std::ranges::none_of(*list, [&](const auto& k) { return k.time == key.time && k.size == key.size; })) return key;
            const auto end = !functions ? image.code.end : image.functions.empty() ? 0 : image.functions.back().EndAddress;
            if (end <= image.code.begin || end > image.code.end) return key;
            key.code = 0xcbf29ce484222325;
            for (auto text = image.data.subspan(image.code.begin, end - image.code.begin); !text.empty();) {
                std::uint64_t word{};
                const auto bytes = (std::min)(text.size(), sizeof word);
                std::memcpy(&word, text.data(), bytes);
                key.code = (key.code ^ word) * 0x100000001b3;
                text = text.subspan(bytes);
            }
            return key;
        }
    };
}
