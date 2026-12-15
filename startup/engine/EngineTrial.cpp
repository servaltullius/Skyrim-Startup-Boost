#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include <intrin.h>
#include <set>
#include "Location.h"
#include "../walkcache/WalkAudit.h"

namespace startup::suite {
    namespace {
        using Address=std::uintptr_t;
        bool matches(Address pc,std::size_t n,std::string_view digest) {
            return modules::sha256({reinterpret_cast<const StartupShaders::Byte*>(pc),n})==digest;
        }
        bool hook(void*& target,Address pc,auto replacement,auto& original) {
            target=reinterpret_cast<void*>(pc);
            return MH_CreateHook(target,reinterpret_cast<void*>(replacement),
                                 reinterpret_cast<void**>(&original))==MH_OK;
        }
    }

    namespace MasterSize {
        namespace {
            Address base{};
            std::array<void*,1> targets{};
            unsigned (*native)(void*){};
            std::atomic_bool active{};
            std::atomic_uint64_t skipped{}, other{};
            unsigned compare(void* file) {
                if (active.load() && reinterpret_cast<Address>(_ReturnAddress())==base+0x1b9854) {
                    // The caller reloads RCX, calls the pinned accessor and tests its AL.
                    // No search, no handle, and no result is needed for this call site.
                    ++skipped;
                    return 0;
                }
                ++other;
                return native(file);
            }
        }
        void start() {
            base=REL::Module::get().base();
            active=REL::ID(13958).address()==base+0x1c6d40 && REL::ID(13753).address()==base+0x1b96e0 &&
                matches(base+0x1c6d40,217,"400582928BDEF3024517ABFEA865A199A0D69C60C287F52CD80788E0C8D9EAA0") &&
                matches(base+0x1b984f,13,"64DD3BD9F52AFEA90989A6A569B87428E47FB6E300ABDBE3AAA05E804A5E9E95") &&
                matches(base+0x1c8ee0,13,"8195C3FEA3B0E6862783C1983FDF62550AC8BC0E903077A9ABE10FF662A56942") &&
                SuiteMinHook::initialize()==MH_OK && hook(targets[0],base+0x1c6d40,compare,native) &&
                SuiteMinHook::enableTargets(targets)==MH_OK;
            SKSE::log::info("MASTER_START installed={}",int(active.load()));
        }
        void finish() {
            const auto status=active.exchange(false)?SuiteMinHook::disableTargets(targets):MH_ERROR_NOT_CREATED;
            SKSE::log::info("MASTER_DONE calls={} skipped={} other={} disable={}",
                skipped.load()+other.load(),skipped.load(),other.load(),int(status));
        }
    }

    namespace GlobalLocations {
        extern "C" void LocationNode();
        namespace {
            using Open=unsigned(*)(void*,const char*,void*,void*,bool);
            Open global{},loose{};
            Address base{};
            std::array<void*,2> targets{};
            DWORD owner{};
            std::atomic_bool active{};
            std::atomic_flag busy{};
            bool audit{};
            struct Loop {
                size_t visits{};
                Visit first;
                bool nested{};
            };
            thread_local Loop* current{};
            thread_local Visit* visiting{};
            struct Stats {
                size_t loops{}, empty{}, single{}, multi{}, peak{}, visits{}, native{}, misses{}, directories{};
                size_t pairs{}, sameNode{}, adjacent{}, sameObject{}, samePointer{}, sameText{};
                size_t eligible{}, checked{}, skipped{}, different{}, invalid{};
                std::set<Node*> nodes;
                std::set<void*> objects;
                std::set<std::string> prefixes;
            } stats;

            unsigned open(void* self,const char* name,void* stream,void* location,bool write) {
                if (!active || GetCurrentThreadId()!=owner) return global(self,name,stream,location,write);
                if (current) {
                    current->nested=true;
                    return global(self,name,stream,location,write);
                }
                if (busy.test_and_set()) return global(self,name,stream,location,write);
                struct Reset { ~Reset(){current=nullptr; busy.clear();} } reset;
                if (!active || write) return global(self,name,stream,location,write);
                Loop loop;
                current=&loop;
                ++stats.loops;
                const auto result=global(self,name,stream,location,write);
                stats.empty+=!loop.visits;
                stats.single+=loop.visits==1;
                stats.multi+=loop.visits>1;
                stats.peak=std::max(stats.peak,loop.visits);
                return result;
            }

            // 70164 returns false for directories as well. Observe its original API
            // call to distinguish those from genuine ERROR_{FILE,PATH}_NOT_FOUND.
            BOOL WINAPI query(LPCSTR path,GET_FILEEX_INFO_LEVELS level,LPVOID out) {
                if (!visiting || !current || current->nested || reinterpret_cast<Address>(_ReturnAddress())!=base+0xd171d6 ||
                    static_cast<const Address*>(_AddressOfReturnAddress())[0x60/8]!=base+0xd0f98c ||
                    level!=GetFileExInfoStandard || !out)
                    return GetFileAttributesExA(path,level,out);
                const auto result=GetFileAttributesExA(path,level,out);
                const auto error=GetLastError();
                auto& v=*visiting;
                ++v.queries;
                v.end=Clock::now();
                v.error=error;
                v.success=result!=FALSE;
                v.directory=result && (static_cast<WIN32_FILE_ATTRIBUTE_DATA*>(out)->dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY);
                Visit::copy(v.path,path);
                SetLastError(error);
                return result;
            }
            walk_study::Import attributes{"GetFileAttributesExA",reinterpret_cast<void*>(query)};
            bool install() {
                if (REL::ID(69914).address()!=base+0xd0cb30 || REL::ID(69987).address()!=base+0xd100f0 ||
                    REL::ID(69981).address()!=base+0xd0f8e0 || REL::ID(70164).address()!=base+0xd171c0 ||
                    REL::ID(188191).address()!=base+0x1786260 ||
                    *reinterpret_cast<Address*>(base+0x1786278)!=base+0xd100f0 ||
                    !matches(base+0xd0cb30,212,"00F46DB3A5C76081EEC3084F85B977C5DB5B53C7370CFF104AC01FF2755B265C") ||
                    !matches(base+0xd100f0,247,"B4259F013C475CC514CE0A50D8A04EA185DCA83D0519BBC699A4B6C6A6B72EE9") ||
                    !matches(base+0xd0f8e0,534,"5D23A080DB6FD1FB93888E4A74921BC161A8320597F86D3F21EE1664DEA6BB66") ||
                    !matches(base+0xd171c0,73,"59338302AA36AFA3B7E8D5E86BE4AE893C288BA259725DE9003F618598F09865"))
                    return false;
                attributes.slot=SKSE::GetIATPtr<void*>(reinterpret_cast<REX::W32::HMODULE>(base),"KERNEL32.dll",attributes.name);
                attributes.original=reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"),attributes.name));
                if (reinterpret_cast<Address>(attributes.slot)!=base+0x174f388 || !attributes.original ||
                    *attributes.slot!=attributes.original || SuiteMinHook::initialize()!=MH_OK ||
                    !hook(targets[0],base+0xd0cb30,open,global) || !hook(targets[1],base+0xd100f0,LocationNode,loose))
                    return false;
                if (attributes.change(true) && SuiteMinHook::enableTargets(targets)==MH_OK) return true;
                if (attributes.attached) attributes.change(false);
                return false;
            }
        }

        extern "C" unsigned ObserveLocation(void* self,const char* name,void* stream,void* location,
                                             bool write,Node* node,Address caller) {
            if (!current || current->nested || caller!=base+0xd0cba4 || write)
                return loose(self,name,stream,location,write);
            auto& loop=*current;
            auto& s=stats;
            ++loop.visits;
            ++s.visits;
            if (!node || node->location!=self || *static_cast<Address*>(self)!=base+0x1786260) {
                ++s.invalid;
                return loose(self,name,stream,location,write);
            }
            const auto prior=GetLastError();
            Visit second;
            auto& first=loop.first;
            auto& v=loop.visits==1?first:second;
            v.node=node;
            v.next=node->next;
            v.object=self;
            v.prefix=*reinterpret_cast<const char**>(static_cast<char*>(self)+0x10);
            Visit::copy(v.text,v.prefix);
            Visit::copy(v.name,name);
            if (audit) {
                try {
                    s.nodes.insert(node);
                    s.objects.insert(self);
                    s.prefixes.insert(v.text);
                } catch (const std::bad_alloc&) { ++s.invalid; }
            }
            if (loop.visits==2 && first.node) {
                ++s.pairs;
                s.sameNode+=first.node==node;
                s.adjacent+=first.next==node;
                s.sameObject+=first.object==self;
                s.samePointer+=first.prefix==v.prefix;
                s.sameText+=!std::strcmp(first.text,v.text);
            }
            const bool predict=!s.invalid && !s.different && active && attributes.slot &&
                *attributes.slot==attributes.observer &&
                first.eligible(v,loop.visits,Clock::now());
            if (predict) {
                ++s.eligible;
                if (!audit) {
                    ++s.skipped;
                    SetLastError(first.error);
                    return 1;
                }
            }
            ++s.native;
            visiting=&v;
            struct Clear { ~Clear(){visiting=nullptr;} } clear;
            SetLastError(prior);
            v.result=loose(self,name,stream,location,write);
            const auto error=GetLastError();
            if (v.queries!=1) ++s.invalid;
            s.misses+=v.missing();
            s.directories+=v.directory;
            if (predict) {
                ++s.checked;
                s.different+=!first.agrees(v);
            }
            SetLastError(error);
            return v.result;
        }

        void start() {
            base=REL::Module::get().base();
            owner=GetCurrentThreadId();
            audit=settings().audit(Module::GlobalLocations);
            active=install();
            SKSE::log::info("LOCATION_START installed={} audit={}",int(active.load()),int(audit));
        }
        void finish() {
            const auto status=active.exchange(false)?SuiteMinHook::disableTargets(targets):MH_ERROR_NOT_CREATED;
            while (busy.test()) SwitchToThread();
            const bool restored=!attributes.attached || attributes.change(false);
            auto& s=stats;
            SKSE::log::info("LOCATION_DONE loops={} empty={} single={} multi={} peak={} visits={} native={} misses={} "
                "directories={} nodes={} objects={} prefixes={} pairs={} same_loop={} same_node={} adjacent={} "
                "same_object={} same_pointer={} same_text={} eligible={} checked={} skipped={} different={} "
                "invalid={} disable={} restored={}",
                s.loops,s.empty,s.single,s.multi,s.peak,s.visits,s.native,s.misses,s.directories,
                s.nodes.size(),s.objects.size(),s.prefixes.size(),s.pairs,s.pairs,s.sameNode,s.adjacent,
                s.sameObject,s.samePointer,s.sameText,s.eligible,s.checked,s.skipped,s.different,
                s.invalid,int(status),int(restored));
            s={};
        }
    }
}
