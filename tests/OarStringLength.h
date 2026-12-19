#pragma once
#include "../startup/oar/StringLength.h"
#include "../startup/oar/LengthImport.h"
#include "../startup/vmsync/VmSyncCore.h"
#include <thread>
#include <vector>

inline bool testLengthProvider() {
    using namespace startup::suite::OarStringLength;
    struct Fixture {
        char* data;
        ~Fixture() { if (data) VirtualFree(data,0,MEM_RELEASE); }
    } mem{static_cast<char*>(VirtualAlloc(nullptr,4096,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE))};
    if (!mem.data) return false;
    const auto get = [&] { return lengthImport(reinterpret_cast<HMODULE>(mem.data)); };
    if (get().slot || lengthImport(nullptr).slot) return false;
    auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(mem.data);
    dos->e_magic = IMAGE_DOS_SIGNATURE;
    dos->e_lfanew = 128;
    auto* nt = reinterpret_cast<IMAGE_NT_HEADERS64*>(mem.data+128);
    nt->Signature = IMAGE_NT_SIGNATURE;
    nt->OptionalHeader.Magic = IMAGE_NT_OPTIONAL_HDR64_MAGIC;
    nt->OptionalHeader.NumberOfRvaAndSizes = IMAGE_NUMBEROF_DIRECTORY_ENTRIES;
    nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT] = {512,3*sizeof(IMAGE_IMPORT_DESCRIPTOR)};
    auto* entries = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(mem.data+512);
    entries[0].Name = 640;
    entries[0].OriginalFirstThunk = 704;
    entries[0].FirstThunk = 768;
    auto* first = reinterpret_cast<IMAGE_THUNK_DATA64*>(mem.data+704);
    first[0].u1.Ordinal = IMAGE_ORDINAL_FLAG64 | 1;
    first[1].u1.AddressOfData = 832;
    std::memcpy(mem.data+834, "strlen", 7);
    auto* expected = reinterpret_cast<void**>(mem.data+776);
    const auto dll = [&](std::string_view name) {
        std::memcpy(mem.data+640,name.data(),name.size()+1);
    };
    dll("short.dll");
    if (get().slot) return false;
    dll("ucrtbase.dll");
    if (get().slot != expected || std::string_view(get().provider) != "ucrtbase") return false;
    dll("API-MS-WIN-CRT-STRING-L1-1-0.DLL");
    if (get().slot != expected || std::string_view(get().provider) != "api-set") return false;
    entries[1] = entries[0];
    if (get().slot) return false;
    entries[1] = {};
    entries[0].TimeDateStamp = 1;
    if (get().slot) return false;
    entries[0].TimeDateStamp = 0;
    first[1].u1.AddressOfData = 0xfffffff0u;
    if (get().slot) return false;
    entries[0].OriginalFirstThunk = 0;
    return !get().slot;
}

inline bool testOarStringLength() {
    using namespace startup::suite::OarStringLength;
    if (!testLengthProvider()) return false;
    const auto crt = GetModuleHandleW(L"ucrtbase.dll");
    if (!crt) return false;
    const auto native = reinterpret_cast<Length>(GetProcAddress(crt, "strlen"));
    const auto find = reinterpret_cast<Search>(GetProcAddress(crt, "strchr"));
    if (!native || !find) return false;
    original.store(native);
    search.store(find);
    SYSTEM_INFO sys{};
    GetSystemInfo(&sys);
    const auto bytes = std::size_t(sys.dwPageSize);
    struct Pages {
        char* base;
        ~Pages(){ if (base) VirtualFree(base, 0, MEM_RELEASE); }
    } pages{static_cast<char*>(VirtualAlloc(nullptr, bytes*4, MEM_RESERVE, PAGE_NOACCESS))};
    if (!pages.base) return false;
    auto* data = pages.base + bytes;
    if (!VirtualAlloc(data, bytes*2, MEM_COMMIT, PAGE_READWRITE)) return false;
    std::memset(data, 0xff, bytes*2);
    data[2*bytes-1] = 0;
    for (std::size_t n=0; n<2*bytes; ++n) {
        const auto* s = data + 2*bytes-1-n;
        if (auditLength(s) != n || length(s) != n) return false;
    }
    data[bytes-1] = 0;
    std::vector<std::jthread> workers;
    for (int i=0; i<4; ++i) workers.emplace_back([&] {
        for (std::size_t n=0; n<bytes; ++n) auditLength(data+n);
    });
    workers.clear();
    if (different.load() || !seen.load() || checked.load() != 6*bytes || length("ab\0c") != 2) return false;
    auditing.fetch_add(1);
    if (closeAudit() != 1) return false;
    auditing.fetch_sub(1);
    if (auditLength("late") != 4 || checked.load() != 6*bytes || closeAudit()) return false;

    // A reader that fetched the replacement before restoration can still run.
    Length slot = native;
    const auto replacement = reinterpret_cast<std::uintptr_t>(&length);
    const auto address = reinterpret_cast<std::uintptr_t>(&slot);
    StartupVMSync::VtablePatchSite patch(address, reinterpret_cast<std::uintptr_t>(native), replacement);
    if (!patch.install() || slot != &length) return false;
    const auto saved = slot;
    if (!patch.rollback() || slot != native || saved("after") != 5) return false;
    slot = auditLength;
    if (patch.install() || slot != &auditLength) return false;
    slot = native;
    if (!patch.install()) return false;
    slot = auditLength;
    if (patch.rollback() || slot != &auditLength) return false;
    std::puts("PASS OarStringLength: page ends, all alignments, concurrent audit, restore, foreign ownership");
    return true;
}
