#pragma once
#include <Windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <intrin.h>

// Open Animation Replacer leaves two things behind when the 1.5.97 engine shuts
// down: the temporary characters that it made in the main menu, and the Havok
// references that it releases only when its DLL unloads. The engine has dropped
// what both of them need by then. `Engine` is the game side of these decisions.
namespace startup::suite::OarExit {
    struct Range {
        std::uintptr_t begin{},end{};
        bool contains(const void* at) const noexcept {
            const auto address=reinterpret_cast<std::uintptr_t>(at);
            return address>=begin && address<end;
        }
    };

    // The start of a function, as it was when its hook was made. MinHook keeps
    // those bytes to call the original.
    class Start {
        const void* at{};
        std::array<std::uint8_t,32> bytes{};
    public:
        void take(const void* function) noexcept {
            at=function;
            std::memcpy(bytes.data(),at,bytes.size());
        }
        bool same() const noexcept { return at && !std::memcmp(bytes.data(),at,bytes.size()); }
    };

    // The callbacks replace three engine functions. Each one looks only at who
    // called it, so no build of the plugin has to be known.
    template<class Engine> struct Guard {
        struct Character {
            void* form{};
            std::uint32_t handle{};
        };
        inline static void (*makeTemporary)(void*){};
        inline static void (*shutdownEngine)(){};
        inline static void (*releaseReference)(const void*){};
        inline static Range plugin;
        inline static Start late;  // Of the function that releaseReference() calls.
        inline static Character made[8]{};  // The plugin makes one of each sex.
        inline static std::atomic_size_t count{};

        static void make(void* form) {
            const bool ours=plugin.contains(_ReturnAddress());
            makeTemporary(form);
            if (!ours || !Engine::isCharacter(form)) return;
            const auto at=count.fetch_add(1);
            if (at>=std::size(made)) return Engine::note("dummy not tracked\n");
            made[at]={form,Engine::handle(form)};
            Engine::note("dummy created\n");
        }

        static void shutdown() {
            if (Engine::alive()) {
                Engine::note("scene manager live\n");
                for (std::size_t i{},n=(std::min)(count.load(),std::size(made));i<n;++i) {
                    // A deleted character's address can belong to another form.
                    // The form ID finds nothing: makeTemporary() unregisters it.
                    const auto held=Engine::find(made[i].handle);
                    if (held.get()==made[i].form) Engine::detach(made[i].form);
                    else Engine::note("dummy unresolved\n");
                }
            } else Engine::note("scene manager missing\n");
            shutdownEngine();
            // Another mod can have patched the function since the game started.
            if (late.same()) Engine::stopped();
            else Engine::note("engine stopped, reference code changed\n");
        }

        // Havok calls this function all the time. Engine::stopped() puts the
        // hook in, when the Havok heap and every object in it are gone.
        static void release(const void* object) {
            if (plugin.contains(_ReturnAddress())) return Engine::note("late reference ignored\n");
            releaseReference(object);
        }
    };
}
