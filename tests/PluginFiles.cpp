#include "../startup/pluginfiles/FileModel.h"
#include <cstdlib>

using namespace startup::suite::PluginFiles;
static void check(bool ok) { if (!ok) std::abort(); }
int main() {
    check(plugin("Data/mod.ESP") && plugin(L"경로/파일.EsL") && plugin("x.esm"));
    check(!plugin("x.esp.bak") && !plugin("a.esx") && !plugin(".esp") && !plugin("ini"));
    check(binary("rb") && binary(L"rbS") && !binary("r+b") && !binary("wb") && !binary("r"));
    const Cursor c{21, 6};
    check(c.seek(8, SEEK_SET) == 8 && c.seek(-2, SEEK_CUR) == 4 && c.seek(-21, SEEK_END) == 0);
    check(!c.seek(-7, SEEK_CUR) && !c.seek(INT64_MIN, SEEK_END) && !c.seek(INT64_MAX, SEEK_CUR));
    check(c.seek(2, SEEK_END) == 23 && !c.seek(1, -1));
    check(c.bytes(3,4) == 12 && c.bytes(4,4) == 15 && c.bytes(0,1) == 0);
    check(!c.bytes(SIZE_MAX,2) && Cursor{21,24}.bytes(2,3) == 0);
    const Cursor large{INT64_MAX,INT64_MAX-1};
    check(large.bytes(1,2) == 1 && large.seek(1, SEEK_CUR) == INT64_MAX);
    std::puts("PASS plugin paths, modes, seek origins, EOF, partial elements, overflow and 64-bit positions");
}
