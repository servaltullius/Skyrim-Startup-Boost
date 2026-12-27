#pragma once
#include "PluginImage.h"

namespace startup::suite {
    // Look up one unambiguous, named import in this image only. Neither a
    // version number nor an address from a previous run grants ownership.
    struct ScopedImport {
        const char* name;
        void* wrapper;
        void** slot{};
        void* original{};
        bool attached{};
        WORD ordinal{};  // For a library that the image imports by number.
        bool locate(HMODULE image,const char* lib) {
            const auto img=PluginImage::view(image);
            if (!img.base) return false;
            const auto nt=img.read<IMAGE_NT_HEADERS64>(img.read<DWORD>(offsetof(IMAGE_DOS_HEADER,e_lfanew)));
            const auto dir=nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
            std::size_t first{},last{};  // Known to be readable. An import table has thousands of entries.
            auto valid=[&](std::size_t off,std::size_t len) {
                if (!off || off>=img.data.size() || len>img.data.size()-off) return false;
                if (off>=first && off+len<=last) return true;
                MEMORY_BASIC_INFORMATION info;
                if (!PluginImage::readable(img.data.data()+off,len,image,info)) return false;
                first=reinterpret_cast<std::uintptr_t>(info.BaseAddress)-img.base;
                last=first+info.RegionSize;
                return true;
            };
            if (!valid(dir.VirtualAddress,dir.Size)) return false;
            void** found{};
            for (std::size_t j=0;j<dir.Size/sizeof(IMAGE_IMPORT_DESCRIPTOR);++j) {
                const auto desc=img.read<IMAGE_IMPORT_DESCRIPTOR>(dir.VirtualAddress+j*sizeof(IMAGE_IMPORT_DESCRIPTOR));
                if (!desc.Name) {
                    slot=found;
                    return slot!=nullptr;
                }
                const auto n=std::strlen(lib);
                if (!valid(desc.Name,n+1) || _strnicmp(reinterpret_cast<const char*>(img.base+desc.Name),lib,n+1)) continue;
                if (!desc.OriginalFirstThunk || !desc.FirstThunk || desc.FirstThunk%8) return false;
                for (std::size_t i=0;;i+=8) {
                    if (!valid(desc.OriginalFirstThunk+i,8)) return false;
                    const auto entry=img.read<std::uint64_t>(desc.OriginalFirstThunk+i);
                    if (!entry) break;
                    if (IMAGE_SNAP_BY_ORDINAL64(entry)) {
                        if (!ordinal || IMAGE_ORDINAL64(entry)!=ordinal) continue;
                    } else if (entry>UINT32_MAX || !valid(entry,3+std::strlen(name)) ||
                        std::memcmp(reinterpret_cast<const void*>(img.base+entry+2),name,std::strlen(name)+1)) continue;
                    if (found || !valid(desc.FirstThunk+i,8)) return false;
                    found=reinterpret_cast<void**>(img.base+desc.FirstThunk+i);
                }
            }
            return false;
        }
        bool resolve(HMODULE image,const char* lib) {
            const auto h=GetModuleHandleA(lib);
            original=h?reinterpret_cast<void*>(GetProcAddress(h,name)):nullptr;
            return original && locate(image,lib) && *slot==original;
        }
        bool change(bool enable) {
            DWORD old{},ignored{};
            if (!slot || !VirtualProtect(slot,sizeof(void*),PAGE_READWRITE,&old)) return false;
            const auto from=enable?original:wrapper;
            const auto to=enable?wrapper:original;
            const bool ok=InterlockedCompareExchangePointer(slot,to,from)==from;
            if (ok) attached=enable;
            return VirtualProtect(slot,sizeof(void*),old,&ignored) && ok;
        }
    };
}
