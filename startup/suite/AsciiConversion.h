#pragma once
#include <Windows.h>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <cwchar>
#include <emmintrin.h>

namespace startup::suite::text {
    // Only the invariant ASCII subset. No path normalization, case folding,
    // default character substitution or retained pointers to mod data.
    inline bool ansiRoundTrip() noexcept {
        char bytes[128], back[128]{};
        wchar_t wide[128]{};
        for (int i=0;i<128;++i) bytes[i]=static_cast<char>(i);
        if (MultiByteToWideChar(CP_ACP,0,bytes,128,wide,128)!=128 ||
            WideCharToMultiByte(CP_ACP,0,wide,128,back,128,nullptr,nullptr)!=128) return false;
        for (int i=0;i<128;++i) if (wide[i]!=i || back[i]!=bytes[i]) return false;
        return true;
    }

    template<class T> int asciiLength(const T* s,int n) noexcept {
        constexpr int limit=1024;
        if (!s || !n || n < -1 || n>limit) return 0;
        int i=0;
        if (n==-1) {
            std::size_t length;
            if constexpr (sizeof(T)==1) length=strnlen(s,limit);
            else length=wcsnlen(s,limit);
            if (length>=limit) return 0;
            n=static_cast<int>(length)+1;
        }
        // Never vector-read beyond an explicitly supplied length.
        constexpr int step=16/sizeof(T);
        for (;i+step<=n;i+=step) {
            const auto v=_mm_loadu_si128(reinterpret_cast<const __m128i*>(s+i));
            if constexpr (sizeof(T)==1) {
                if (_mm_movemask_epi8(v)) return 0;
            } else {
                if (_mm_movemask_epi8(_mm_cmpeq_epi16(_mm_srli_epi16(v,7),_mm_setzero_si128()))!=65535)
                    return 0;
            }
        }
        for (;i<n;++i) if (static_cast<unsigned>(s[i])>127) return 0;
        return n;
    }

    template<class S,class D> void copyAscii(const S* s,D* d,int n) noexcept {
        int i=0;
        for (;i+16<=n;i+=16) {
            const auto v=_mm_loadu_si128(reinterpret_cast<const __m128i*>(s+i));
            if constexpr (sizeof(S)==1) {
                _mm_storeu_si128(reinterpret_cast<__m128i*>(d+i),_mm_unpacklo_epi8(v,_mm_setzero_si128()));
                _mm_storeu_si128(reinterpret_cast<__m128i*>(d+i+8),_mm_unpackhi_epi8(v,_mm_setzero_si128()));
            } else {
                const auto w=_mm_loadu_si128(reinterpret_cast<const __m128i*>(s+i+8));
                _mm_storeu_si128(reinterpret_cast<__m128i*>(d+i),_mm_packus_epi16(v,w));
            }
        }
        for (;i<n;++i) d[i]=static_cast<D>(s[i]);
    }

    struct Conversion {
        std::atomic_bool active{};
        bool audit{}, ansi{};
        std::atomic_uint64_t checked{},different{};
        std::atomic_uint64_t samples[8]{};
        std::atomic_bool validated[8]{};

        // Each group samples every 256th eligible call after validation.
        // Count only calls that did not delegate to Windows, without a second
        // contended increment in the conversion path.
        std::uint64_t used() const noexcept {
            std::uint64_t result{};
            for (const auto& sample : samples) {
                const auto count=sample.load(std::memory_order_relaxed);
                result+=count-count/256;
            }
            return result;
        }

        template<class S,class D,class Native>
        int apply(UINT cp,DWORD flags,const S* s,int n,D* d,int capacity,Native native) noexcept {
            if (!active.load(std::memory_order_acquire) || flags || (cp!=CP_UTF8 && !(ansi && cp==CP_ACP)) ||
                capacity<0 || (!d && capacity)) return native();
            const auto from=reinterpret_cast<std::uintptr_t>(s),to=reinterpret_cast<std::uintptr_t>(d);
            if (from==to || from%alignof(S) || to%alignof(D)) return native();
            const int count=asciiLength(s,n);
            if (!count || (capacity && capacity<count) ||
                (d && (to>=from ? to-from<sizeof(S)*count : from-to<sizeof(D)*count))) return native();

            // Check size-only and write calls separately in both directions.
            const auto group=(sizeof(S)==1 ? 0 : 4)+(capacity ? 2 : 0)+(cp==CP_UTF8 ? 1 : 0);
            if (audit || !validated[group].load(std::memory_order_acquire) ||
                samples[group].fetch_add(1,std::memory_order_relaxed)%256==255) {
                const auto before=GetLastError();
                const auto actual=native();
                const auto after=GetLastError();
                bool same=actual==count && before==after;
                if (capacity && same)
                    for (int i=0;i<count;++i) if (static_cast<D>(s[i])!=d[i]) { same=false; break; }
                ++checked;
                if (!same) {
                    active.store(false,std::memory_order_release);
                    ++different;
                } else validated[group].store(true,std::memory_order_release);
                SetLastError(after);
                return actual;
            }
            if (capacity) copyAscii(s,d,count);
            return count;
        }
    };
}
