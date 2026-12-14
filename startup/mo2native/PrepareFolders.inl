// Called once from the MO2 source build on an application-owned worker.
// The normal interface remains valid when this optional entry point is absent.
extern "C" DWORD WINAPI usvfsStartupPrepareFoldersV1(
    LPCWSTR root, DWORD count, LPCWSTR const* names) noexcept {
  if (!root || !*root || !count || count > 100000 || !names) return 1;
  if (g_processDetaching.load() || g_mo2PreScanDoneEvent ||
      g_mo2PreScanReady.load() || g_mo2PreScanConsumed.load() ||
      g_mo2PreScanInvalidated.load() || g_mo2PreScanStarted.load()) return 2;
  try {
    std::wstring folder(root);
    if (folder.size() < 4 || folder[1] != L':' || folder[2] != L'\\' ||
        folder.find(L"..\\") != std::wstring::npos || folder.back()==L'\\') return 3;
    ::startup::dirs::Identity original{};
    if (!::startup::dirs::identify(folder,original)) return 4;
    std::vector<std::wstring> listed;
    listed.reserve(count);
    for (DWORD i=0;i<count;++i) {
      if (!names[i] || !*names[i]) return 5;
      std::wstring name(names[i]);
      if (name.find_first_of(L"\\/:")!=std::wstring::npos ||
          name.back()==L'.' || name.back()==L' ') return 6;
      listed.push_back(std::move(name));
    }
    bool off=false;
    if (!g_mo2PreScanStarted.compare_exchange_strong(off,true)) return 7;
    runMo2BackgroundPreScan(folder,std::move(listed));
    if (!snapshotAvailable() || !directoryWatch.clean(folder)) {
      g_mo2PreScanInvalidated.store(true);
      return 8;
    }
    return 0;
  } catch (...) {
    g_mo2PreScanInvalidated.store(true);
    return 9;
  }
}
