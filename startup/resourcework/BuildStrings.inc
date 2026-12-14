    const auto mode = startup::get_mode();
    const auto startTime = startup::Clock::now();
    const bool empty = subtitleToID.empty() && idToSubtitle.empty();
    bool fallback = !empty;
    int checked = 0, mismatch = 0;
    const auto original = [this]() {
        MultiSubtitleToIDMap byText;
        MultiIDToSubtitleMap byID;
        ReadILStringFiles(byText,byID);
        MergeDuplicateSubtitles(byText,byID);
    };
    if (mode == startup::Mode::fast && empty) {
        try {
            BuildCompact();
        } catch (...) {
            subtitleToID.clear();
            idToSubtitle.clear();
            fallback = true;
            original();
        }
    } else {
        original();
        if (mode == startup::Mode::review && empty) {
            try {
                LocalizedSubtitles alternative{};
                alternative.gameLanguage = gameLanguage;
                alternative.BuildCompact();
                checked = 1;
                mismatch = alternative.subtitleToID != subtitleToID || alternative.idToSubtitle != idToSubtitle;
            } catch (...) {
                fallback = true;
            }
        }
    }
    const auto shape=TraceShape();
    logger::info("ResourceStrings1 pid={} mode={} texts={} identifiers={} shape={} compared={} mismatch={} fallback={} us={}",
        GetCurrentProcessId(),static_cast<int>(mode),subtitleToID.size(),idToSubtitle.size(),shape,checked,
        mismatch,static_cast<int>(fallback),startup::microseconds(startTime));
