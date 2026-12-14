// Bounded native workload for checking a process-specific CPU sample.
#include <Windows.h>
#include <cstdint>
#include <iostream>
#include <array>
namespace {
__declspec(noinline) std::uint64_t inner(std::uint64_t input) {
    for (int i=0; i<4133; ++i) input = (input ^ (input>>15)) * 0x9e3779b185ebca87ull;
    return input;
}
__declspec(noinline) std::uint64_t batch(std::uint64_t input) {
    for (int k=1; k<60; ++k) input=inner(input)+k;
    return input;
}
__declspec(noinline) std::uint64_t simulate() {
    auto stop=GetTickCount64()+2600;
    std::uint64_t output=42;
    do { output=batch(output); } while(GetTickCount64()<stop);
    return output;
}
}
int main(){
    // Gives the collector time to attach. No filesystem or network activity.
    Sleep(3400);
    std::cout << simulate() << '\n';
    Sleep(1500);
}
