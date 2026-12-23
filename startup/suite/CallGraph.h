#pragma once
#include "PluginImage.h"
#include <hde64.h>
#include <string>
#include <vector>

namespace startup::suite {
    // One value for all the code that a call can reach inside a plugin. A boost
    // that supplies the result of a call itself depends on every one of those
    // functions, not only on the one whose address it knows.
    //
    // Instructions count byte by byte. A displacement that a relink moves counts
    // as what it names: the function or variable by its order of first use, an
    // import by its name, a number or a text by its content. Zero means that the
    // code could not be followed.
    class CallGraph {
    public:
        using Index = PluginImage::Index;
        // A call that another boost has already redirected: the end of the
        // instruction and the function that it called before.
        struct Redirect { Index end{}, target{}; };

        // Without `follow` only the given functions count, and the ones that they
        // call are told apart but not opened.
        static std::uint64_t hash(const PluginImage& image, std::span<const Index> starts, bool follow,
                                  std::span<const Redirect> redirects={}) noexcept {
            try {
                CallGraph graph{image,redirects};
                for (const auto start:starts) if (!graph.function(start,0)) return 0;
                const auto given=graph.functions.size();
                for (std::size_t n=0; n<(follow?graph.functions.size():given); ++n)
                    if (n>=256 || !graph.body(graph.functions[n],follow)) return 0;
                return graph.value;
            } catch (...) { return 0; }
        }

    private:
        const PluginImage& image;
        std::span<const Redirect> redirects;
        std::vector<Index> functions, variables;
        std::uint64_t value=14695981039346656037ull;
        unsigned steps{};

        CallGraph(const PluginImage& plugin, std::span<const Redirect> known) : image(plugin), redirects(known) {}

        void feed(const void* bytes, Index size) {
            for (Index i=0; i<size; ++i)
                value=(value^static_cast<const unsigned char*>(bytes)[i])*1099511628211ull;
        }
        void tag(char kind, std::uint64_t number) { feed(&kind,1); feed(&number,sizeof(number)); }
        void order(char kind, std::vector<Index>& known, Index at) {
            const auto it=std::ranges::find(known,at);
            tag(kind,static_cast<std::uint64_t>(it-known.begin()));
            if (it==known.end()) known.push_back(at);
        }
        bool function(Index at, Index end) {
            if (!image.code.contains(at,1)) {
                const auto it=std::ranges::find(redirects,end,&Redirect::end);
                if (!end || it==redirects.end() || !image.code.contains(it->target,1)) return false;
                at=it->target;
            }
            order('f',functions,at);
            return true;
        }
        const RUNTIME_FUNCTION* row(Index at) const {
            for (const auto& entry:image.functions)
                if (entry.BeginAddress<=at && at<entry.EndAddress) return &entry;
            return nullptr;
        }
        // Does a jump leave the function? Its parts have chained unwind rows.
        // Only a function that calls nothing can have no row.
        bool leaves(Index start, Index to) const {
            const auto* entry=row(to);
            if (!entry) return row(start)!=nullptr;
            return to!=start && entry->BeginAddress==to && !(image.read<unsigned char>(entry->UnwindData)>>3 & UNW_FLAG_CHAININFO);
        }
        std::string text(Index at, Index limit) const {
            std::string result;
            while (result.size()<limit && image.constants.contains(at+result.size(),1)) {
                const auto c=image.data[at+result.size()];
                if (!c) return result;
                if ((c<0x20 && (c<'\t' || c>'\r')) || c>0x7e) break;
                result+=static_cast<char>(c);
            }
            return {};
        }
        IMAGE_OPTIONAL_HEADER64 header() const {
            return image.read<IMAGE_NT_HEADERS64>(image.read<IMAGE_DOS_HEADER>(0).e_lfanew).OptionalHeader;
        }
        // The text behind a pointer. A file that is only mapped keeps the
        // addresses of the linker.
        std::string pointed(Index at) const {
            const auto pointer=image.read<std::uint64_t>(at);
            const auto loaded=text(pointer-image.base,64);
            return loaded.empty() ? text(pointer-header().ImageBase,64) : loaded;
        }
        std::string imported(Index slot) const {
            const auto dir=header().DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
            for (Index at=dir.VirtualAddress; at+sizeof(IMAGE_IMPORT_DESCRIPTOR)<=Index{dir.VirtualAddress}+dir.Size;
                 at+=sizeof(IMAGE_IMPORT_DESCRIPTOR)) {
                const auto entry=image.read<IMAGE_IMPORT_DESCRIPTOR>(at);
                if (!entry.Name) break;
                if (!entry.OriginalFirstThunk || slot<entry.FirstThunk || (slot-entry.FirstThunk)%8) continue;
                // The slot belongs to this DLL when no list end comes before it.
                for (Index n=0;; n+=8) {
                    const auto name=image.read<std::uint64_t>(entry.OriginalFirstThunk+n);
                    if (!name) break;
                    if (entry.FirstThunk+n==slot)
                        return IMAGE_SNAP_BY_ORDINAL64(name) ? "#"+std::to_string(name&0xffff) : text(name+sizeof(WORD),512);
                }
            }
            return {};
        }

        // What a rip-relative operand names.
        bool operand(const hde64s& inst, Index at, Index end) {
            const bool lea=inst.opcode==0x8d, calls=inst.opcode==0xff, wide=inst.rex_w;
            if (image.code.contains(at,1)) return function(at,end);
            if (const auto name=imported(at); !name.empty()) {
                tag('i',name.size());
                feed(name.data(),name.size());
            } else if (image.constants.contains(at,1)) {
                if (lea) {
                    const auto content=text(at,256);
                    order('c',variables,at);
                    feed(content.data(),content.size());
                } else if (calls || (wide && inst.opcode!=0x0f)) {
                    order('c',variables,at);  // It can hold an address.
                } else {
                    // Scalar arithmetic reads one number, everything else up to a whole register.
                    const auto op=inst.opcode2;
                    const bool scalar=op==0x10 || (op>=0x2a && op<=0x2d) || op==0x51 || (op>=0x58 && op<=0x5f);
                    const Index size=inst.opcode!=0x0f ? 4 : op==0x2e || op==0x2f ? (inst.p_66 ? 8 : 4) :
                        scalar && inst.p_rep==PREFIX_REPX ? 4 : scalar && inst.p_rep==PREFIX_REPNZ ? 8 : 16;
                    if (!image.constants.contains(at,size)) return false;
                    tag('n',size);
                    feed(image.data.data()+at,size);
                }
            } else {
                order(at ? 'v' : 'b',variables,at);
                // A table of names and numbers, like the named colors of SVG.
                for (Index entry=at; lea && at; entry+=16) {
                    const auto word=pointed(entry);
                    if (word.empty()) break;
                    const auto number=image.read<std::uint32_t>(entry+8);
                    feed(word.data(),word.size()+1);
                    feed(&number,sizeof(number));
                }
            }
            return true;
        }

        // Every instruction that the function can reach, in the order of its jumps.
        bool body(Index start, bool follow) {
            std::vector<Index> todo{start}, seen;
            bool based{};
            tag('F',functions.size());
            while (!todo.empty()) {
                Index at=todo.back(), table{}, cases{};
                todo.pop_back();
                tag('@',at-start);
                for (;;) {
                    const auto place=std::ranges::lower_bound(seen,at);
                    if (place!=seen.end() && *place==at) break;
                    seen.insert(place,at);
                    hde64s inst{};
                    if (!image.code.contains(at,16) || ++steps>65536) return false;
                    const Index size=hde64_disasm(image.data.data()+at,&inst), next=at+size;
                    if (!size || (inst.flags & F_ERROR)) return false;
                    const auto* bytes=image.data.data()+at;
                    if (inst.flags & F_RELATIVE) {
                        if (inst.flags & F_IMM16) return false;
                        const auto to=next+(inst.flags & F_IMM32 ? static_cast<std::int32_t>(inst.imm.imm32) :
                                                                   static_cast<std::int8_t>(inst.imm.imm8));
                        const bool call=inst.opcode==0xe8, jump=inst.opcode==0xe9 || inst.opcode==0xeb;
                        if (call || (inst.opcode==0xe9 && leaves(start,to))) {
                            feed(bytes,size-4);
                            if (!function(to,next)) return false;
                            if (jump) break;
                        } else {
                            // The parts of one function keep their distance.
                            feed(bytes,size);
                            todo.push_back(to);
                            if (jump) break;
                        }
                    } else if ((inst.flags & F_MODRM) && !inst.modrm_mod && inst.modrm_rm==5) {
                        const Index immediate=inst.flags & F_IMM8 ? 1 : inst.flags & F_IMM16 ? 2 : inst.flags & F_IMM32 ? 4 : 0;
                        const auto field=size-immediate-4;
                        const auto to=next+image.read<std::int32_t>(at+field);
                        feed(bytes,field);
                        feed(bytes+field+4,immediate);
                        if (!operand(inst,to,next)) return false;
                        based|=!to;
                        if (inst.opcode==0xff && inst.modrm_reg==4) break;
                    } else if (based && inst.opcode==0x8b && inst.modrm_mod==2 && inst.modrm_rm==4 && inst.sib_scale==2 &&
                               image.code.contains(inst.disp.disp32,4)) {
                        // The table of a switch holds offsets from the image base.
                        table=inst.disp.disp32;
                        feed(bytes,size-4);
                    } else if (based && inst.opcode==0x0f && inst.opcode2==0xb6 && inst.modrm_mod==2 && inst.modrm_rm==4 &&
                               !inst.sib_scale && image.code.contains(inst.disp.disp32,1)) {
                        // Many cases share few targets: a table of bytes selects the offset.
                        cases=inst.disp.disp32;
                        feed(bytes,size-4);
                    } else {
                        feed(bytes,size);
                        if (inst.opcode==0xc3 || inst.opcode==0xc2 || inst.opcode==0xcc ||
                            (inst.opcode==0x0f && inst.opcode2==0x0b)) break;
                        if (inst.opcode==0xff && inst.modrm_reg==4) {
                            if (!table) {
                                if (follow) return false;
                                break;
                            }
                            Index entries{};
                            for (; entries<256; ++entries) {
                                const Index to=image.read<std::uint32_t>(table+entries*4);
                                if (to<=start || to-start>0x10000 || !image.code.contains(to,1)) break;
                                tag('t',to-start);
                                todo.push_back(to);
                            }
                            if (!entries) return false;
                            Index used{};
                            while (cases && used<256 && image.code.contains(cases+used,1) && image.data[cases+used]<entries) ++used;
                            tag('T',used);
                            feed(image.data.data()+cases,used);
                            break;
                        }
                    }
                    at=next;
                }
            }
            return true;
        }
    };
}
