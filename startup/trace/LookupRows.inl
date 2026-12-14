    // Interface available only in the local tkl.2 statistics build. Stock
    // Faster USVFS and all other processes have no active collector.
    LookupProfile::End stopLookup{};
    LookupProfile::Snapshot snapshot{};
    void startLookup()
    {
        const auto module = GetModuleHandleW(L"usvfs_x64.dll");
        if (!module) return;
        const auto start = reinterpret_cast<LookupProfile::Begin>(
            GetProcAddress(module, "usvfsBeginLookupProfileV1"));
        if (!start) return;
        stopLookup = reinterpret_cast<LookupProfile::End>(
            GetProcAddress(module, "usvfsEndLookupProfileV1"));
        snapshot = reinterpret_cast<LookupProfile::Snapshot>(
            GetProcAddress(module, "usvfsLookupSnapshotV1"));
        if (!stopLookup || !snapshot || !start()) ++failures;
    }

    void lookupRows(std::ostream& out)
    {
        if (!snapshot) return;
        const auto* view = snapshot();
        if (!view || view->dropped) { ++failures; return; }
        const auto base = std::chrono::duration_cast<Ns>(origin.time_since_epoch()).count();
        out << "LOOKUP\t" << view->count << '\n';
        std::map<std::wstring_view,unsigned> ids;
        for (unsigned i=0; i<view->count; ++i) {
            const auto& r = view->rows[i];
            if (r.pos > view->chars || r.length > view->chars-r.pos) { ++failures; return; }
            const std::wstring_view full(view->text+r.pos, r.length);
            // Keep only virtual Data-relative paths. Do not publish absolute
            // system and user paths, even in the private diagnostic log.
            std::wstring_view relative = L"<outside-Data>";
            for (std::size_t p=0; p+5<=full.size(); ++p) {
                if ((p==0 || full[p-1]==L'\\' || full[p-1]==L'/') &&
                    (full[p+4]==L'\\' || full[p+4]==L'/') &&
                    _wcsnicmp(full.data()+p, L"data",4)==0) {
                    relative = full.substr(p+5);
                    break;
                }
            }
            const auto [it,inserted] = ids.emplace(relative,static_cast<unsigned>(ids.size()+1));
            if (inserted) {
                out << "VNAME\t" << it->second << '\t';
                constexpr char hex[] = "0123456789abcdef";
                for (wchar_t c : relative) {
                    out << hex[(c>>4)&15] << hex[c&15] << hex[c>>12] << hex[(c>>8)&15];
                }
                out << '\n';
            }
            out << "Q\t" << r.tid << '\t' << it->second << '\t' << r.startNs-base << '\t'
                << r.endNs-base << '\t' << r.found << '\n';
        }
    }
