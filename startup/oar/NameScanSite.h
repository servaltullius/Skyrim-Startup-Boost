#pragma once
#include "../suite/PluginImage.h"
#include "LengthImport.h"
#include <hde64.h>

namespace startup::suite::OarNameScan {
    // Every compiler form keeps the live query in two nonvolatile registers.
    // Only the path to the original, side-effect-free data() call is eligible.
    // The names are the registers of the index and, where two forms share it,
    // of the query or the array.
    enum class Loop { none, bx, di, bx_r14, di_rdx };
    constexpr const char* name(Loop loop) noexcept {
        constexpr const char* names[]{"none","BX","DI","BX_R14","DI_RDX"};
        return names[static_cast<int>(loop)];
    }

    // One compiled form of the loop that compares a path with each known path.
    // `setup` runs once before the first round and only NOPs may follow it.
    // See PluginImage::pattern for the notation. The names are:
    // o = field of the owner that holds the array, reloaded on every round
    // a, b = stack copy of the query, p = loop, n = next round, e = array end
    // m = exit on an equal path, g = data(), s = strlen, c = memcmp
    // v = limit setting, l = exit when the array is full
    struct Form {
        Loop loop;
        std::string_view setup,round;
    };
    inline constexpr Form forms[]{
        // 3.0.2
        {Loop::bx,"41 0F B7 DF 49 8B 96 =o 83 7A 38 00 7E +e 41 0F 10 04 24 0F 29 45 .a 48 8B 7D .b 4C 8B 7D .a",
            ":p 0F B7 CB 48 8B 42 30 48 8D 0C C8 E8 @g 48 8B F0 48 8B C8 E8 @s 48 3B F8 75 +n 48 85 FF 74 +m "
            "4C 8B C7 48 8B D6 49 8B CF E8 @c 85 C0 74 +m :n 66 FF C3 49 8B 96 =o 0F B7 C3 3B 42 38 7C +p :e "
            "0F B7 7A 38 66 3B 3D @v 0F 83 @l"},
        // 3.2.1
        {Loop::di,"0F B7 FE 49 8B 9F =o 83 7B 38 00 7E +e 41 0F 10 04 24 0F 29 45 .a 48 8B 75 .b 4C 8B 75 .a",
            ":p 0F B7 CF 48 8B 43 30 48 8D 0C C8 E8 @g 48 8B D8 48 8B C8 E8 @s 48 3B F0 75 +n 48 85 F6 0F 84 @m "
            "4C 8B C6 48 8B D3 49 8B CE E8 @c 85 C0 0F 84 @m :n 66 FF C7 49 8B 9F =o 0F B7 C7 3B 43 38 7C +p :e "
            "44 0F B7 73 38 66 44 89 75 ?? 66 44 3B 35 @v 0F 83 @l"},
        // 3.1.5, 3.1.6 and 3.2.0
        {Loop::bx_r14,"41 0F B7 DE 49 8B 97 =o 83 7A 38 00 7E +e 0F 10 06 0F 29 45 .a 48 8B 7D .b 4C 8B 75 .a",
            ":p 0F B7 CB 48 8B 42 30 48 8D 0C C8 E8 @g 48 8B F0 48 8B C8 E8 @s 48 3B F8 75 +n 48 85 FF 0F 84 @m "
            "4C 8B C7 48 8B D6 49 8B CE E8 @c 85 C0 0F 84 @m :n 66 FF C3 49 8B 97 =o 0F B7 C3 3B 42 38 7C +p :e "
            "0F B7 7A 38 66 89 7D ?? 66 3B 3D @v 0F 83 @l"},
        // 2.3.6. strlen is inlined. The index register is zero from the entry.
        {Loop::di_rdx,"49 8B 94 24 =o 39 7A 38 7E +e 41 0F 10 06 0F 29 45 .a 48 8B 5D .b 48 8B 75 .a",
            ":p 0F B7 CF 48 8B 42 30 48 8D 0C C8 E8 @g 48 C7 C1 FF FF FF FF 48 FF C1 80 3C 08 00 75 F7 48 3B D9 75 +n "
            "4C 8B C3 48 8B D0 48 8B CE E8 @c 85 C0 74 +m :n 66 FF C7 49 8B 94 24 =o 0F B7 C7 3B 42 38 7C +p :e "
            "0F B7 7A 38 66 3B 3D @v 0F 83 @l"},
    };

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

        bool imports(Index thunk,Index slot) const {
            return slot && is(thunk,{0xff,0x25}) && relative(thunk+6)==slot;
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
            for (const auto& form:forms) {
                Names names;
                const auto round=size(form.round),setup=size(form.setup);
                if (p<begin+setup+15 || round>end-p || !pattern(p,form.round,names)) continue;
                // The caller supplies a nonempty array and a live string_view.
                Index entry{};
                for (Index n=0;n<=15;++n) {
                    const auto at=p-setup-n;
                    auto linked=names;
                    if (!pattern(at,form.setup,linked) || !padding(at+setup,p)) continue;
                    if (entry) return {};
                    entry=at;
                    if (linked['a']+8!=linked['b']) return {};
                }
                const auto getter=names['g'],limit=names['v'];
                if (!entry || !is(getter,{0x48,0x8b,0x01,0x48,0x83,0xe0,0xfe,0xc3}) ||
                    // Empty and byte-equal paths leave through one exit.
                    names['m']<names['n']+18 || names['m']>=end ||
                    !imports(names['c'],compare) || (names['s'] && !imports(names['s'],length)) ||
                    // A completed miss must go to the original limit check. Its
                    // setting may move, but the branch must remain in this function.
                    limit>data.size()-2 || limit%2 || names['l']<=p+round || names['l']>=end) return {};
                return {form.loop,base+getter,base+p+16};
            }
            return {};
        }

        Site find() const {
            if (!compare || length==compare) return {};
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
