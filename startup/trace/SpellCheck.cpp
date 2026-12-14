// Read-only snapshot on the first main menu. No modifications to game records.
#include "PCH.h"
#include <bit>
#include <sstream>

namespace {
#ifdef SPELL_AUDIT
    constexpr char name[] = "SkyrimSpellAudit";
#else
    constexpr char name[] = "SkyrimLoadTrace";
#endif
    constexpr REL::Version version{0, 1, 1, 0};
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;

    void snapshot()
    {
        auto* data = RE::TESDataHandler::GetSingleton();
        if (!data) return;
        std::ostringstream out;
        std::size_t count = 0;
        for (auto* spell : data->GetFormArray<RE::SpellItem>()) {
            if (!spell) continue;
            out << spell->GetFormID() << '\t' << spell->data.flags.underlying() << '\t';
            for (auto* k : spell->GetKeywords()) out << (k ? k->GetFormID() : 0) << ',';
            out << '\t';
            for (const auto* fx : spell->effects) {
                if (!fx) { out << "null,"; continue; }
                out << (fx->baseEffect ? fx->baseEffect->GetFormID() : 0) << '/'
                    << std::bit_cast<std::uint32_t>(fx->effectItem.magnitude) << '/'
                    << fx->effectItem.area << '/' << fx->effectItem.duration << ',';
            }
            out << '\n';
            ++count;
        }
        SKSE::log::info("SPELL1\t{}\n{}ENDSPELL\t{}",count,std::move(out).str(),count);
    }

    struct Listener final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
        bool done{};
        RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* event,
            RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
        {
            if (!done && event && event->opening && event->menuName == RE::MainMenu::MENU_NAME) {
                done = true;
                try { snapshot(); }
                catch (...) { SKSE::log::error("Incomplete spell capture"); }
            }
            return RE::BSEventNotifyControl::kContinue;
        }
    };
    void onMessage(SKSE::MessagingInterface::Message* message)
    {
        if (message->type == SKSE::MessagingInterface::kDataLoaded) {
            static Listener listener;
            if (auto* ui = RE::UI::GetSingleton()) ui->AddEventSink(&listener);
        }
    }
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData data{};
    data.PluginName(name);
    data.PluginVersion(version);
    data.CompatibleVersions({runtime});
    return data;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info = {SKSE::PluginInfo::kVersion, name, version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* messages = SKSE::GetMessagingInterface();
    return messages && messages->RegisterListener(onMessage);
}
