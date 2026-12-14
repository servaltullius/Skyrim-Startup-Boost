#pragma once
#include <windows.h>
#include <objbase.h>
#include <DirectXTex.h>
#include "Ordered.h"

#include <chrono>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

namespace startup {
    using Buffer = std::shared_ptr<DirectX::ScratchImage>;

    struct Grid {
        DirectX::TexMetadata metadata{};
        std::size_t bytes{};
    };
    inline bool same_grid(const DirectX::TexMetadata& x, const DirectX::TexMetadata& y)
    {
        return x.width == y.width && x.height == y.height && x.depth == y.depth &&
            x.arraySize == y.arraySize && x.mipLevels == y.mipLevels &&
            x.miscFlags == y.miscFlags && x.miscFlags2 == y.miscFlags2 &&
            x.format == y.format && x.dimension == y.dimension;
    }
    inline bool same_image(const DirectX::ScratchImage& a, const DirectX::ScratchImage& b)
    {
        if (!same_grid(a.GetMetadata(),b.GetMetadata()) ||
            a.GetImageCount() != 1 || b.GetImageCount() != 1 ||
            !a.GetPixels() || !b.GetPixels() ||
            a.GetPixelsSize() != b.GetPixelsSize() || !a.GetPixelsSize()) return false;
        const auto& x = *a.GetImages();
        const auto& y = *b.GetImages();
        return x.rowPitch == y.rowPitch && x.slicePitch == y.slicePitch &&
            std::memcmp(a.GetPixels(),b.GetPixels(),a.GetPixelsSize()) == 0;
    }
    struct ComSession {
        const HRESULT status{CoInitializeEx(nullptr,COINIT_MULTITHREADED)};
        ComSession() = default;
        ComSession(const ComSession&) = delete;
        ~ComSession() { if (SUCCEEDED(status)) CoUninitialize(); }
    };
    struct DecodeSummary {
        std::size_t workers{}, peakSlots{}, maxBytes{};
    };

    // Probe WIC on the caller. Use the same flags for the parallel CPU buffers.
    // All device calls and engine work remain in 'publish', in the original order.
    template<class Publish>
    DecodeSummary decode(const std::vector<std::wstring>& paths, Publish publish)
    {
        constexpr auto flags = DirectX::WIC_FLAGS_IGNORE_SRGB;
        constexpr std::size_t budget = 192u * 1024u * 1024u;
        DecodeSummary report;
        const auto original = [&]() {
            for (std::size_t i=0; i<paths.size(); ++i) publish(i, Buffer{});
            return report;
        };
        if (paths.size() < 2) return original();
        std::vector<Grid> expected(paths.size());
        for (std::size_t i=0; i<paths.size(); ++i) {
            auto& [m,bytes] = expected[i];
            std::size_t pitch{};
            if (FAILED(DirectX::GetMetadataFromWICFile(paths[i].c_str(),flags,m)) ||
                !m.width || !m.height || m.depth != 1 || m.arraySize != 1 || m.mipLevels != 1 ||
                m.dimension != DirectX::TEX_DIMENSION_TEXTURE2D ||
                FAILED(DirectX::ComputePitch(m.format,m.width,m.height,pitch,bytes)) || !bytes)
                return original();
            report.maxBytes = (std::max)(report.maxBytes,bytes);
        }
        std::size_t cores = std::thread::hardware_concurrency();
        MEMORYSTATUSEX memory{sizeof(MEMORYSTATUSEX)};
        if (cores < 4 || !GlobalMemoryStatusEx(&memory) || memory.ullAvailPhys < 1024ull*1024*1024)
            return original();
        const auto slots = (std::min)({paths.size(),budget/report.maxBytes,cores/2,std::size_t{6}});
        if (slots < 2) return original();
        report.peakSlots = slots;
        report.workers = ordered<Buffer>(paths.size(),slots,slots,
            [&](std::size_t i)->std::optional<Buffer> {
                ComSession apartment;
                if (FAILED(apartment.status)) return {};
                auto image = std::make_shared<DirectX::ScratchImage>();
                if (FAILED(DirectX::LoadFromWICFile(paths[i].c_str(),flags,nullptr,*image)) ||
                    image->GetImageCount() != 1 || !image->GetPixels() ||
                    image->GetPixelsSize() != expected[i].bytes ||
                    !same_grid(image->GetMetadata(),expected[i].metadata)) return {};
                return image;
            },
            [&](std::size_t i,std::optional<Buffer> data) {
                publish(i, data ? std::move(*data) : Buffer{});
            });
        return report;
    }
}
