#include "../startup/scan/SameDirectory.h"
constexpr auto demo=LR"(\\?\G:\Mods\한글 폴더\Meshes)";
static_assert(sameDirectory(demo,LR"(G:\Mods\한글 폴더\Meshes)"));
static_assert(sameDirectory(demo,demo));
static_assert(!sameDirectory(demo,LR"(G:\Mods\한글 폴더\meshes)"));
static_assert(!sameDirectory(demo,LR"(G:\Other\한글 폴더\Meshes)"));
static_assert(!sameDirectory(demo,LR"(D:\Mods\한글 폴더\Meshes)"));
static_assert(!sameDirectory(demo,LR"(G:\Mods\한글 폴더\Meshes2)"));
static_assert(!sameDirectory(LR"(\\?\UNC\Server\Name)",LR"(UNC\Server\Name)"));
static_assert(!sameDirectory(LR"(G:\Mods\Meshes)",LR"(G:\Mods\Meshes)"));
static_assert(!sameDirectory(L"",L""));
int main(){}
