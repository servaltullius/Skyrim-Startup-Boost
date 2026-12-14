            const auto mode = startup::get_mode();
            const auto startTime = startup::Clock::now();
            std::vector<ImGui::Texture*> items;
            std::vector<std::wstring> paths;
            for (auto& files : overlays | std::views::values) {
                for (auto& entry : files | std::views::values) {
                    items.push_back(&entry);
                    paths.emplace_back(entry.path);
                }
            }
            std::size_t indexLoaded=0, published=0, comparisons=0, mismatches=0;
            std::size_t bytes=0, fallback=0, reordered=0;
            const auto thread=GetCurrentThreadId();
            startup::DecodeSummary report{};
            if (mode == startup::Mode::original) {
                for (auto* item: items) {
                    published+=item->Load(true);
                    ++indexLoaded;
                }
            } else {
                report = startup::decode(paths, [&](std::size_t i, startup::Buffer incoming) {
                    auto& entry = *items.at(i);
                    if (indexLoaded++ != i || thread != GetCurrentThreadId()) ++reordered;
                    if (!incoming) {
                        ++fallback;
                        published+=entry.Load(true);
                        return;
                    }
                    bytes+=incoming->GetPixelsSize();
                    if (mode == startup::Mode::review) {
                        entry.image=std::make_shared<DirectX::ScratchImage>();
                        const auto result=DirectX::LoadFromWICFile(entry.path.c_str(),DirectX::WIC_FLAGS_IGNORE_SRGB,nullptr,*entry.image);
                        ++comparisons;
                        if (FAILED(result) || !startup::same_image(*entry.image,*incoming)) ++mismatches;
                        // Always consume the caller's original buffer in review mode.
                        published+=entry.FinishStartupImage(true,result);
                    } else {
                        entry.image = std::move(incoming);
                        published+=entry.FinishStartupImage(true,S_OK);
                    }
                });
            }
            logger::info("ResourceImages1 pid={} mode={} count={} loaded={} workers={} slots={} largest={} bytes={} compared={} mismatch={} fallback={} order={} us={}",
                GetCurrentProcessId(),static_cast<int>(mode),indexLoaded,published,report.workers,report.peakSlots,
                report.maxBytes,bytes,comparisons,mismatches,fallback,reordered,startup::microseconds(startTime));
