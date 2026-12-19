#pragma once
#include "../suite/PluginImage.h"
#include "LengthImport.h"
#include <hde64.h>

namespace startup::suite::OarNameScan {
    // Both compiler forms keep the live query in two nonvolatile registers.
    // Only the path to the original, side-effect-free data() call is eligible.
    enum class Loop { none, bx, di };
    struct Site {
        Loop loop{};
        std::uintptr_t getter{},after{};
        explicit operator bool() const noexcept {return loop!=Loop::none;}
    };

    struct Reader : PluginImage {
        Index length{},compare{};

        static Reader inspect(HMODULE mod, bool live) {
            using namespace OarStringLength;
            const auto pe=mapped(mod);
            if (!pe.base) return {};
            auto slot=[&](Symbol symbol,const wchar_t* dll,const char* api)->Index {
                const auto ptr=crtImport(mod,symbol).slot;
                const auto at=reinterpret_cast<std::uintptr_t>(ptr)-pe.base;
                if (!ptr || !pe.constants.contains(at,sizeof(void*))) return 0;
                if (live) {
                    auto crt=GetModuleHandleW(dll);
                    if (!crt || !*ptr || *ptr!=reinterpret_cast<void*>(GetProcAddress(crt,api))) return 0;
                }
                return at;
            };
            return {pe,slot(Symbol::Length,L"ucrtbase.dll","strlen"),
                       slot(Symbol::Compare,L"vcruntime140.dll","memcmp")};
        }

        bool calls(Index pc,Index slot) const {
            const auto thunk=relative(pc+5);
            return is(pc,{0xe8}) && is(thunk,{0xff,0x25}) && relative(thunk+6)==slot;
        }

        // Alignment varies with the surrounding code. Accept only complete
        // Intel NOPs, never a skipped instruction or an arbitrary byte gap.
        bool padding(Index at,Index end) const {
            while (at<end) {
                if (is(at,{0x90})) ++at;
                else if (is(at,{0x66,0x90})) at+=2;
                else if (is(at,{0x0f,0x1f,0})) at+=3;
                else if (is(at,{0x0f,0x1f,0x40,0})) at+=4;
                else if (is(at,{0x0f,0x1f,0x44,0,0})) at+=5;
                else if (is(at,{0x66,0x0f,0x1f,0x44,0,0})) at+=6;
                else if (is(at,{0x0f,0x1f,0x80,0,0,0,0})) at+=7;
                else {
                    for (int i=0;i<3 && at<end && data[at]==0x66;++i) ++at;
                    if (!is(at,{0x0f,0x1f,0x84,0,0,0,0,0})) return false;
                    at+=8;
                }
            }
            return at==end;
        }

        Site match(Index p,Index begin,Index end) const {
            if (p < begin+49 || p+100>end || !is(p,{0x0f,0xb7})) return {};
            const bool di=data[p+2]==0xcf;
            if (!di && data[p+2]!=0xcb) return {};
            const Index fixed=di?33:34;
            Index h{};
            for (Index n=0;n<=15;++n) {
                const auto at=p-fixed-n;
                if (!(di?is(at,{0x0f,0xb7,0xfe}):is(at,{0x41,0x0f,0xb7,0xdf})) ||
                    !padding(at+fixed,p)) continue;
                if (h) return {};
                h=at;
            }
            if (!h) return {};
            const auto owner=h+(di?3:4);
            // The caller supplies a nonempty array and a live string_view.
            // Validate that the very same owner is reloaded on each iteration.
            if (!(di ? is(h,{0x0f,0xb7,0xfe,0x49,0x8b,0x9f}) :
                       is(h,{0x41,0x0f,0xb7,0xdf,0x49,0x8b,0x96}))) return {};
            const auto load=owner+13;
            if (!(di ? is(owner+7,{0x83,0x7b,0x38,0,0x7e}) :
                       is(owner+7,{0x83,0x7a,0x38,0,0x7e})) ||
                load+data[load-1]!=p+(di?81:73) ||
                !is(load,{0x41,0x0f,0x10,4,0x24,0x0f,0x29,0x45}) ||
                !(di ? is(load+9,{0x48,0x8b,0x75}) && is(load+13,{0x4c,0x8b,0x75}) :
                       is(load+9,{0x48,0x8b,0x7d}) && is(load+13,{0x4c,0x8b,0x7d})) ||
                data[load+8]!=data[load+16] || data[load+8]+8!=data[load+12]) return {};

            if (!(di ? is(p+3,{0x48,0x8b,0x43,0x30}) : is(p+3,{0x48,0x8b,0x42,0x30})) ||
                !is(p+7,{0x48,0x8d,0x0c,0xc8,0xe8})) return {};
            const auto getter=relative(p+16);
            if (!is(getter,{0x48,0x8b,0x01,0x48,0x83,0xe0,0xfe,0xc3}) ||
                !(di ? is(p+16,{0x48,0x8b,0xd8,0x48,0x8b,0xc8}) :
                       is(p+16,{0x48,0x8b,0xf0,0x48,0x8b,0xc8})) ||
                !calls(p+22,length)) return {};
            // A mismatch only increments the zero-extended 16-bit index.
            // Empty and byte-equal paths must have the same success exit.
            const auto bytes=p+(di?50:46);
            const auto inc=p+(di?63:55);
            if (di) {
                if (!is(p+27,{0x48,0x3b,0xf0,0x75,0x1f,0x48,0x85,0xf6,0x0f,0x84}) ||
                    !is(p+41,{0x4c,0x8b,0xc6,0x48,0x8b,0xd3,0x49,0x8b,0xce}) ||
                    !is(p+55,{0x85,0xc0,0x0f,0x84}) || relative(p+41)!=relative(inc) ||
                    relative(inc)<inc+18 || relative(inc)>=end ||
                    !is(inc,{0x66,0xff,0xc7}) ||
                    !is(inc+10,{0x0f,0xb7,0xc7,0x3b,0x43,0x38,0x7c,0xaf,0x44,0x0f,0xb7,0x73,0x38}))
                    return {};
            } else {
                if (!is(p+27,{0x48,0x3b,0xf8,0x75,0x17,0x48,0x85,0xff,0x74}) ||
                    !is(p+37,{0x4c,0x8b,0xc7,0x48,0x8b,0xd6,0x49,0x8b,0xcf}) ||
                    !is(p+51,{0x85,0xc0,0x74}) || p+37+data[p+36]!=inc+data[p+54] ||
                    inc+data[p+54]<inc+18 || inc+data[p+54]>=end || data[p+36]>127 ||
                    !is(inc,{0x66,0xff,0xc3}) ||
                    !is(inc+10,{0x0f,0xb7,0xc3,0x3b,0x42,0x38,0x7c,0xb7,0x0f,0xb7,0x7a,0x38}))
                    return {};
            }
            if (!calls(bytes,compare) || std::memcmp(data.data()+owner,data.data()+inc+3,7)) return {};
            // A completed miss must go to the original limit check. Its
            // setting may move, but the branch must remain in this function.
            const auto limit=p+(di?99:84);
            if (!(di ? is(p+86,{0x66,0x44,0x89,0x75}) && is(p+91,{0x66,0x44,0x3b,0x35}) :
                       is(p+77,{0x66,0x3b,0x3d})) || !is(limit,{0x0f,0x83}) ||
                !relative(limit) || relative(limit)>data.size()-2 || relative(limit)%2 ||
                relative(limit+6)<=limit+6 || relative(limit+6)>=end) return {};
            return {di?Loop::di:Loop::bx,base+getter,base+p+16};
        }

        Site find() const {
            if (!length || !compare || length==compare) return {};
            Site result{};
            for (const auto& row:functions) {
                const Index begin=row.BeginAddress,end=row.EndAddress;
                if (end<=begin || end-begin<150 || end-begin>16384 || !code.contains(begin,end-begin)) continue;
                Site found{};
                bool marker=false;
                for (Index p=begin;p<end;) {
                    hde64s instruction{};
                    if (!code.contains(p,16)) {found={};break;}
                    const auto len=hde64_disasm(data.data()+p,&instruction);
                    if (!len || (instruction.flags & F_ERROR) || len>end-p) {found={};break;}
                    if (len==3 && is(p,{0x0f,0xb7})) {
                        if (auto s=match(p,begin,end)) {
                            if (found) return {};
                            found=s;
                        }
                    }
                    if (len==7 && (data[p]==0x48 || data[p]==0x4c) && data[p+1]==0x8d &&
                        (data[p+2]&0xc7)==0x05 && literal(p,"array filled to the max! not adding"))
                        marker=true;
                    p+=len;
                }
                if (!found || !marker) continue;
                if (result) return {};
                result=found;
            }
            return result;
        }
    };
}
