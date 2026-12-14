// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <atomic>
#include <cstdint>
#include <cstddef>
#include <string>
#include <string_view>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <utility>
#include <emmintrin.h>

namespace startup::entries {
enum class Mode: unsigned {old,compare,move};
inline constexpr Mode mode(int verify,int fast) noexcept {
    return verify==1 && fast==0?Mode::compare:verify==0 && fast==1?Mode::move:Mode::old;
}
struct Report {
    std::atomic<Mode> selected{Mode::old};
    std::atomic<std::uint64_t> texts{},ascii{},converted{},checked{},different{},moved{},bytes{},fallback{};
    void fail() noexcept {
        ++different;
        selected.store(Mode::old,std::memory_order_relaxed);
    }
};
inline Report state;
struct Count {
    std::uint64_t texts{},ascii{},converted{},checked{},moved{},bytes{},fallback{};
    ~Count(){
        if(!texts&&!moved&&!checked)return;
        if(texts) {
            state.texts.fetch_add(texts,std::memory_order_relaxed);
            state.ascii.fetch_add(ascii,std::memory_order_relaxed);
            state.converted.fetch_add(converted,std::memory_order_relaxed);
            state.bytes.fetch_add(bytes,std::memory_order_relaxed);
            if(fallback)state.fallback.fetch_add(fallback,std::memory_order_relaxed);
        }
        if(checked)state.checked.fetch_add(checked,std::memory_order_relaxed);
        if(moved)state.moved.fetch_add(moved,std::memory_order_relaxed);
    }
};

// Offsets remain valid when an individual directory's private text block grows.
// No pointer into MO2's tree is retained outside its existing read scope.
struct Text {
    std::size_t at{},length{};
    static Text add(std::string& block,const char* data,std::size_t length) {
        Text where{block.size(),length};
        block.append(data,length);
        block.push_back('\0');
        return where;
    }
    std::string_view get(const std::string& block) const {
        if(at>=block.size() || length>=block.size()-at || block[at+length]!=0)
            throw std::out_of_range("invalid private directory string");
        return {block.data()+at,length};
    }
};

inline bool widen_ascii(std::string_view s,std::wstring& dest) {
    static_assert(sizeof(wchar_t)==2);
    dest.resize(s.size());
    std::size_t i{};
    auto zero=_mm_setzero_si128();
    for(;i+16<=s.size();i+=16){
        auto v=_mm_loadu_si128(reinterpret_cast<const __m128i*>(s.data()+i));
        if(_mm_movemask_epi8(_mm_or_si128(v,_mm_cmpeq_epi8(v,zero))))return false;
        _mm_storeu_si128(reinterpret_cast<__m128i*>(dest.data()+i),_mm_unpacklo_epi8(v,zero));
        _mm_storeu_si128(reinterpret_cast<__m128i*>(dest.data()+i+8),_mm_unpackhi_epi8(v,zero));
    }
    for(;i<s.size();++i){
        auto c=static_cast<unsigned char>(s[i]);
        if(!c||c>127)return false;
        dest[i]=static_cast<wchar_t>(c);
    }
    return true;
}

// The source adapter uses strlen and MultiByteToWideChar(CP_UTF8, 0, ...).
// Exercise the exact old adapter on embedded NUL, oversized input or API failure.
template<class Original>
inline std::wstring take(std::string_view s,const std::string& original,
                         Mode selected,Count& count,Original&& old) {
    if(selected==Mode::old)return old(original.c_str());
    ++count.texts;
    count.bytes+=s.size();
    std::wstring converted;
    if(widen_ascii(s,converted)) {
        ++count.ascii;
    } else {
        int written{};
        if(s.size()<=static_cast<std::size_t>((std::numeric_limits<int>::max)()) &&
            s.find('\0')==std::string_view::npos) {
            auto n=static_cast<int>(s.size());
            written=::MultiByteToWideChar(CP_UTF8,0,s.data(),n,converted.data(),n);
        }
        if(written>0 && converted[written-1]!=L'\0') {
            converted.resize(static_cast<std::size_t>(written));
            ++count.converted;
        } else {
            ++count.fallback;
            converted=old(s.data());
        }
    }
    if(selected==Mode::compare) {
        auto reference=old(original.c_str());
        ++count.checked;
        if(s!=original || converted!=reference)state.fail();
        return reference;
    }
    return converted;
}

inline std::wstring handoff(std::wstring& src,Mode selected,Count& count) {
    if(selected==Mode::old)return src;
    if(selected==Mode::move){
        ++count.moved;
        return std::move(src);
    }
    auto expected=src;
    auto moved=std::move(src);
    ++count.checked;
    if(expected!=moved)state.fail();
    return expected;
}
} // namespace startup::entries
