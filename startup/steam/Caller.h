#pragma once
#include "../suite/PluginImage.h"

namespace startup::suite::SteamInput {
    // How far the second and the third call of the function below return behind the first one.
    inline constexpr std::uintptr_t afterManifest = 33, afterControllers = 60;

    // Whether the code behind a call of ISteamInput::Init is the function of the game that can go on
    // without Steam. It uses what Init returns only to decide about the next two calls. It drops
    // the result of the second one and prints the number that the third one returns.
    inline bool goesOn(const void* next) noexcept {
        constexpr std::string_view code =
            "84 C0 74 +e "                                                    // if (Init(false)) {
            "48 8D 0D @s FF 15 @i 48 8D 15 @m 48 8B 08 48 8B 01 FF 50 10 "    //     SteamInput()->SetInputActionManifestFilePath("steam_input_manifest.vdf");
            "48 8D 0D @s FF 15 @i 48 8D 54 24 20 48 8B 08 48 8B 01 FF 50 30 " //     n = SteamInput()->GetConnectedControllers(local);
            "8B D0 48 8D 0D @n E8 @p "                                        //     printf("\n#Controllers: %d", n);
            ":e 48 81 C4 A0 00 00 00 5B C3 ";                                 // }
        const auto game = GetModuleHandleW(nullptr);
        const auto image = PluginImage::around(game, reinterpret_cast<std::uintptr_t>(next), PluginImage::size(code));
        PluginImage::Names names;
        if (!image.base || !image.pattern(image.code.begin, code, names)) return false;
        const auto text = [&](char name, std::string_view wanted) {
            const auto at = names[name];
            return at < image.data.size() && PluginImage::readable(image.data.data() + at, wanted.size(), game) &&
                !std::memcmp(image.data.data() + at, wanted.data(), wanted.size());
        };
        return text('m', {"steam_input_manifest.vdf", 25}) && text('n', "\n#Controllers: %d");
    }
}
