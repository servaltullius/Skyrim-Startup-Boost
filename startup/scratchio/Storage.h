// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <atomic>
#include <cstdint>
#include <string>
#include <utility>

namespace startup::pathscratch {
// A slot holds capacity, never an answer to an earlier path lookup.
// Recursion and hash collisions go through the existing allocation path.
constexpr std::size_t slotCount=128;
constexpr std::size_t maxUnits=2048;
enum class Mode: unsigned { off=0, compare=1, reuse=2 };

struct alignas(64) Slot {
    std::atomic_flag held=ATOMIC_FLAG_INIT;
    std::wstring output,real,joined;
    std::string utf8;
    std::atomic<std::uint64_t> claims{0},warm{0},checked{0},different{0},stored{0},fallback{0},relative{0};

    template<class String>
    static void clear(String& s,bool keep) noexcept {
        if(!keep || s.capacity()>maxUnits)String().swap(s);
        else s.clear();
    }
    void put(std::wstring& out,std::wstring& wide,std::string& narrow,bool keep) noexcept {
        output.swap(out);
        real.swap(wide);
        utf8.swap(narrow);
        clear(output,keep);
        clear(real,keep);
        clear(utf8,keep);
        clear(joined,keep);
        held.clear(std::memory_order_release);
    }
    bool empty() const noexcept {
        return output.empty()&&real.empty()&&utf8.empty()&&joined.empty();
    }
};

struct Counters {
    std::uint64_t claims{},warm{},checked{},different{},stored{},fallback{},relative{},busy{};
};

class Pool {
    std::atomic<Mode> active{Mode::off};
    std::array<Slot,slotCount> buffers{};
public:
    Mode mode() const noexcept {return active.load(std::memory_order_acquire);}
    void begin(Mode requested) noexcept {active.store(requested,std::memory_order_release);}
    Slot* take(std::uint32_t id,std::wstring& out,std::wstring& wide,std::string& narrow) noexcept {
        if(mode()==Mode::off || !out.empty() || !wide.empty() || !narrow.empty())return nullptr;
        auto& s=buffers[((id*0x9e3779b9u)>>25u)&(slotCount-1)];
        if(s.held.test_and_set(std::memory_order_acquire))return nullptr;
        if(mode()==Mode::off || !s.empty()){
            s.held.clear(std::memory_order_release);
            return nullptr;
        }
        s.claims.fetch_add(1,std::memory_order_relaxed);
        if(s.real.capacity()>std::wstring().capacity() && s.utf8.capacity()>std::string().capacity())
            s.warm.fetch_add(1,std::memory_order_relaxed);
        s.output.swap(out);
        s.real.swap(wide);
        s.utf8.swap(narrow);
        return &s;
    }
    void fail(Slot& s) noexcept {
        s.different.fetch_add(1,std::memory_order_relaxed);
        active.store(Mode::off,std::memory_order_release);
    }
    void put(Slot*& s,std::wstring& out,std::wstring& wide,std::string& narrow) noexcept {
        if(auto* ptr=std::exchange(s,nullptr))ptr->put(out,wide,narrow,mode()!=Mode::off);
    }
    Counters stop() noexcept {
        active.store(Mode::off,std::memory_order_release);
        Counters t{};
        for(auto& s:buffers){
            if(!s.held.test_and_set(std::memory_order_acquire)){
                std::wstring out,real;
                std::string narrow;
                s.put(out,real,narrow,false);
            } else ++t.busy;
            t.claims+=s.claims.load();
            t.warm+=s.warm.load();
            t.checked+=s.checked.load();
            t.different+=s.different.load();
            t.stored+=s.stored.load();
            t.fallback+=s.fallback.load();
            t.relative+=s.relative.load();
        }
        return t;
    }
};
inline Pool paths;
} // namespace startup::pathscratch
