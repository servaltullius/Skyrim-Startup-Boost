void LocalizedSubtitles::BuildCompact()
{
    CompactIndex byText;
    CompactStrings byID;
    ReadCompact(byText, byID);

    for (const auto& [text, ids] : byText) {
        SubtitleID selected = ids.first();
        if (ids.size() > 1) {
            std::size_t fewest = (std::numeric_limits<std::size_t>::max)();
            std::size_t longest = 0;
            ids.visit([&](SubtitleID id) {
                std::size_t count = 0;
                std::size_t length = 0;
                byID.at(id).visit([&](Language, const Variants& strings) {
                    count+=strings.size();
                    strings.visit([&](const auto& s) { length+=s.size(); });
                });
                if (count < fewest || (count == fewest && length > longest)) {
                    fewest = count;
                    longest = length;
                    selected = id;
                }
            });
        }
        if (subtitleToID.try_emplace(text, selected).second) {
            auto [where, added] = idToSubtitle.try_emplace(selected);
            if (added) {
                byID.at(selected).visit([&](Language language, const Variants& group) {
                    if (!group.empty()) where->second.try_emplace(language, group.first());
                });
            }
        }
    }
}

// Auxiliary counters for subsequent runs. Only review compares every byte.
std::uint64_t LocalizedSubtitles::TraceShape() const
{
    std::uint64_t value = 0;
    for (const auto& [text,id] : subtitleToID) value += (id + text.size()*131u) * (text.size()+5u);
    for (const auto& [id,map] : idToSubtitle) {
        for (const auto& [lang,s] : map)
            value += (id + 17u*static_cast<unsigned>(lang)) * (s.size()+31u);
    }
    return value;
}
