#include "../startup/walkcache/OverlapCore.h"
#include <filesystem>
#include <iostream>
#include <fstream>
using namespace overlap;
#define CHECK(c) do { if (!(c)) { std::cerr << "FAIL line " << __LINE__ << '\n'; return 1; } } while (0)
int wmain(int argc, wchar_t** argv) {
    CHECK(argc == 2);
    const std::string base = "G:\\GAME\\DATA\\";
    walk_study::Trace trace;
    trace.opens = trace.ends = 2;
    trace.rows = {{"G:\\Game\\data\\Strings\\\\*", "." , FILE_ATTRIBUTE_DIRECTORY},
                  {"", "sub", FILE_ATTRIBUTE_DIRECTORY},
                  {"G:\\Game\\data\\Strings\\sub\\\\*", "Example.strings", FILE_ATTRIBUTE_ARCHIVE},
                  {"", "",0,0,0,ERROR_NO_MORE_FILES}, {"", "Other.txt", FILE_ATTRIBUTE_NORMAL},
                  {"", "",0,0,0,ERROR_NO_MORE_FILES}};
    Tree tree;
    CHECK(tree.build(trace, base));
    auto match = [&](auto s){ return tree.match(classify(s, base)); };
    CHECK(match("Data/Strings/sub/EXAMPLE.STRINGS") == 5);
    CHECK(match("g:/Game/data/strings//Other.txt") == 5);
    CHECK(match("Data/strings/sub") == 6);
    CHECK(match("Data/strings/sub/none") == 7);
    CHECK(match("Data/strings/sub/*") == 3);
    CHECK(match("Data/strings/sub/*.txt") == 4);
    CHECK(match("Data/strings/absent/a") == 2);
    CHECK(match("Data/strings/../x") == 1);
    CHECK(match("Data/strings2/a") == 0 && match("Z:/data/strings/a") == 0);
    trace.failed = true;
    CHECK(!Tree{}.build(trace, base));
    namespace fs = std::filesystem;
    auto folder = fs::path(argv[1])/("watch-test-"+std::to_string(GetCurrentProcessId()));
    CHECK(fs::create_directory(folder));
    CHECK(fs::create_directory(folder/"physical") && fs::create_directory(folder/"virtual"));
    Watch physical, other;
    CHECK(physical.inTree(L"textures\\a") && !physical.inTree(L"textures2\\a"));
    physical.providerTree = true;
    CHECK(physical.inTree(L"provider\\Meshes\\file") && !physical.inTree(L"provider\\other"));
    physical.start((folder/"physical").c_str());
    other.start((folder/"virtual").c_str());
    CHECK(physical.pending && other.pending);
    CHECK(fs::create_directory(folder/"physical/sub"));
    std::ofstream(folder/"physical/sub/OverlapStudy15.tmp").put('x');
    CHECK(WaitForSingleObject(physical.op.hEvent, 3000) == WAIT_OBJECT_0);
    physical.drain(0);
    fs::rename(folder/"physical/sub",folder/"physical/new");
    CHECK(WaitForSingleObject(physical.op.hEvent, 3000) == WAIT_OBJECT_0);
    physical.drain(1);
    other.drain(1);
    physical.close();
    other.close();
    CHECK(physical.marker[0] && physical.names[0] && physical.names[1] && !other.count[1]);
    CHECK(!physical.lost && !physical.error && !other.lost && !other.error);
    std::cout << "PASS overlap paths, nested enumeration, physical create/rename, sibling isolation\n";
}
