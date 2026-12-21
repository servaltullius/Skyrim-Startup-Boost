#pragma once
#include "../combo/MatchModule.h"
#include "../combo/OptionalStorage.h"

namespace startup::suite::MenuFaces {
    // Keep any CommonLib storage alive for the full lifetime of the plugin.
    // Only the mapped-face call verified by MenuSite is eligible.
    struct MappedCall {
        SKSE::Trampoline storage;
        std::uintptr_t installed{};
        bool relay{};

        template<class Reserve>
        bool update(std::uintptr_t module, std::uintptr_t caller, std::uintptr_t parser,
                    std::uintptr_t handler, bool install, Reserve reserve) {
            if (!module || caller<5 || !parser || !handler || install==bool(installed)) return false;
            const auto call=caller-5;
            const auto from=install?parser:installed;
            const std::uintptr_t to[]{install?handler:parser};
            const std::uint32_t offsets[]{static_cast<std::uint32_t>(call-module)};
            if (call<=module || call-module!=offsets[0] || !modules::directCall(call,from)) return false;
            bridge::LocalRoute request(storage,module,offsets,to);
            const bool local=bridge::supportsLocalRoute(request);
            auto target=to[0];
            if (!local) {
                if (!install || bridge::localRange(module,offsets,to) || !storage.empty() ||
                    !reserve(storage,caller+bridge::block) || storage.allocated_size() ||
                    storage.free_size()!=bridge::block) return false;
                target=reinterpret_cast<std::uintptr_t>(storage.allocate(0));
                if (!bridge::acceptable(module,offsets,target,storage.allocated_size(),storage.free_size()) ||
                    !modules::directCall(call,from)) return false;
            }
            const auto old=storage.write_call<5>(call,to[0]);
            if (!local)
                FlushInstructionCache(GetCurrentProcess(),reinterpret_cast<void*>(target),storage.allocated_size());
            FlushInstructionCache(GetCurrentProcess(),reinterpret_cast<void*>(call),5);
            if (old!=from || !modules::directCall(call,target)) return false;
            installed=install?target:0;
            if (install) relay=!local;
            return true;
        }
    };
}
