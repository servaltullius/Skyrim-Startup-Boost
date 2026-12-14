#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include "../startup/traversal/Watch.h"
#include <cassert>
#include <filesystem>
#include <iostream>

using namespace StartupTree;
using namespace std::literals;
constexpr auto plain=classify(LR"(\??\Z:\Game\Data\Meshes\Textures\New)"sv);
static_assert(plain.top==LR"(Z:\Game\Data\Meshes)"sv && plain.slot==0);
static_assert(classify(LR"(\\?\D:\스카이림\Data\SOUND\테스트)"sv).slot==2);
static_assert(classify(LR"(D:\Steam\Data\Game\Data\interface\a)"sv).slot==3);
static_assert(classify(LR"(D:\Steam\Data\musical\test)"sv).slot<0);
static_assert(classify(LR"(D:\Steam\Data\music\..\Meshes)"sv).slot<0);
static_assert(classify(LR"(D:\Steam\Data\music\test~1)"sv).slot<0);
static_assert(classify(LR"(D:\Steam\Data\music\test.)"sv).slot<0);
static_assert(classify(LR"(\\server\game\Data\music\a)"sv).slot<0);
static_assert(classify(LR"(D:\Steam\Data\music\test:x)"sv).slot<0);
static_assert(classify(LR"(D:\Steam\Data\music\foo*bar)"sv).slot<0);

#undef assert
#define assert(expr) do { if (!(expr)) {std::cerr<<"failed line "<<__LINE__<<" "<<#expr<<" error "<<GetLastError()<<"\n"; return 1;} } while(false)
int main(int argc, char** argv) try {
    namespace fs=std::filesystem;
    assert(argc==2);
    auto game=fs::absolute(argv[1])/std::to_string(GetCurrentProcessId());
    assert(fs::create_directory(game));
    fs::path data=game/L"Data";
    assert(fs::create_directory(data));
    auto top=data/L"Meshes";
    auto existing=data/L"Sound";
    assert(fs::create_directory(existing));
    std::wstring a=(top/L"new").native(), b=(existing/L"test").native();
    unsigned calls=0;
    auto absent=[&](const auto& key) {++calls;return !fs::exists(key);};
    for (int i=0;i<10000;++i) assert(watch.lookup(classify(a),absent));
    assert(calls==1 && watch.hits==10000);
    assert(!watch.lookup(classify(b),absent));
    assert(calls==2);
    assert(fs::create_directory(top));
    assert(!watch.lookup(classify(a),absent));
    assert(watch.signals==1 && watch.stopped);
    assert(fs::remove(top));
    assert(!watch.lookup(classify(a),absent));
    Watch fresh;
    assert(fresh.lookup(classify(a),absent));
    fs::rename(data,game/L"Moved");
    assert(!fresh.lookup(classify(a),absent));
    assert(fresh.signals==1);
    fresh.close();
    assert(fs::remove(game/L"Moved"/L"Sound"));
    assert(fs::remove(game/L"Moved"));
    assert(fs::remove(game));
    std::cout<<"10000 hits, existing folder, directory creation, deletion and parent rename passed\n";
} catch (const std::exception& ex) {std::cerr<<ex.what()<<"\n";return 1;}
