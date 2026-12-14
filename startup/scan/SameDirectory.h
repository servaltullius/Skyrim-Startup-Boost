#pragma once
#include <string_view>

// Require the complete same local drive path, including case. No suffix
// comparisons, reparse resolution, short-name equivalence or UNC guessing.
constexpr bool sameDirectory(std::wstring_view actual,std::wstring_view expected)
{
    constexpr std::wstring_view prefix=LR"(\\?\)";
    if(!actual.starts_with(prefix)) return false;
    actual.remove_prefix(prefix.size());
    if(expected.starts_with(prefix)) expected.remove_prefix(prefix.size());
    return actual.size()>3 && actual[1]==L':' && actual[2]==L'\\' &&
           ((actual[0]>=L'A' && actual[0]<=L'Z') || (actual[0]>=L'a' && actual[0]<=L'z')) &&
           actual==expected;
}
