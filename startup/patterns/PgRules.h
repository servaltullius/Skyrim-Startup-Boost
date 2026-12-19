#pragma once
#include <cstdint>
#include <string_view>

namespace startup::suite::PgRules {
    inline wchar_t fold(wchar_t c) noexcept {
        return c>=L'A' && c<=L'Z'?static_cast<wchar_t>(c+32):c;
    }
    inline std::wstring_view bounded(const wchar_t* s,std::size_t limit) noexcept {
        if (s) for (std::size_t i=0;i<=limit;++i) if (!s[i]) return {s,i};
        return {};
    }
    // Only *literal or *literal* with an absent literal can be rejected.
    // Windows still decides all candidates and all other pattern syntax.
    inline bool miss(std::wstring_view path,std::wstring_view rule) noexcept {
        if (rule.size()<4 || rule.size()>65 || rule.front()!=L'*' || path.empty() || path.size()>259) return false;
        const auto term=rule.substr(1,rule.size()-(rule.back()==L'*'?2:1));
        if (term.size()<3) return false;
        wchar_t literal[64],lower[259];
        for (std::size_t i=0;i<term.size();++i) {
            const auto ch=fold(term[i]);
            if (!(ch>=L'a' && ch<=L'z') && !(ch>=L'0' && ch<=L'9') &&
                ch!=L'\\' && ch!=L'_' && ch!=L'.' && ch!=L'-') return false;
            literal[i]=ch;
        }
        for (std::size_t i=0;i<path.size();++i) {
            if (path[i]<32 || path[i]>=127 || path[i]==L'/' || path[i]==L';') return false;
            lower[i]=fold(path[i]);
        }
        return std::wstring_view(lower,path.size()).find(std::wstring_view(literal,term.size()))==std::wstring_view::npos;
    }
    struct Trial {
        std::uint64_t visits{},eligible{},checked{},used{},different{},matched{};
        std::uint64_t sequence{14695981039346656037ull};
        bool audit{};
        void feed(std::wstring_view s) noexcept {
            sequence=(sequence^s.size())*1099511628211ull;
            for (auto ch:s) sequence=(sequence^ch)*1099511628211ull;
        }
        template<class Native>
        int apply(const wchar_t* path,const wchar_t* rule,Native native) {
            ++visits;
            const auto p=bounded(path,259),r=bounded(rule,65);
            feed(p);
            feed(r);
            int result{};
            if (!different && miss(p,r)) {
                ++eligible;
                if (audit || eligible<=1024 || eligible%128==0) {
                    ++checked;
                    result=native(path,rule);
                    if (result) ++different;
                } else ++used;
            } else result=native(path,rule);
            matched+=result!=0;
            sequence=(sequence^static_cast<unsigned>(result!=0))*1099511628211ull;
            return result;
        }
    };
}
