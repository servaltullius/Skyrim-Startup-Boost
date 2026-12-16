#include "PCH.h"
#include "SuiteModules.h"
#include "async_pixel_shader/async_pixel_shader.h"
#include "nvapi_drs_pool/nvapi_drs_pool.h"

namespace startup::suite::Nexus {
    void graphics(Message* msg) {
        using Bus = SKSE::MessagingInterface;
        static bool pixels{}, settings{};
        switch (msg->type) {
        case Bus::kPostPostLoad:
            pixels = asyncshader::async_ps::Install({});
            settings = asyncshader::nvapi_drs::Install({});
            SKSE::log::info("GRAPHICS_START pixels={} settings={}", pixels, settings);
            break;
        case Bus::kDataLoaded: {
            if (pixels) asyncshader::async_ps::OnDataLoaded();
            if (settings) asyncshader::nvapi_drs::OnDataLoaded();
            const auto p = asyncshader::async_ps::GetStats();
            const auto d = asyncshader::nvapi_drs::GetStats();
            SKSE::log::info("GRAPHICS_END queued={} compiled={} failed={} fallback={} loads={} hits={} mutations={} refs={}",
                p.queued,p.compiled,p.failed,p.syncFallback,d.loads,d.loadHits,d.mutations,d.openRefs);
            break;
        }
        }
    }
}
