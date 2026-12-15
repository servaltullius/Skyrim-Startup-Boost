// Standalone Windows test. Caller supplies a fresh directory under the build root.
#include "../startup/walkcache/WalkStudy.h"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace fs = std::filesystem;
void check(bool yes) {
    if (!yes) throw std::runtime_error("walk trace mismatch");
}
int main(int argc, char** argv) {
    check(argc == 2);
    const fs::path root = fs::absolute(argv[1]);
    check(fs::create_directory(root));
    for (auto name : {"TEXTURES","MESHES","INTERFACE","MUSIC","SOUND","SCRIPTS","GRASS","STRINGS"})
        fs::create_directories(root/"data"/name);
    const auto parent = root/"data"/"MESHES"/"Nested";
    fs::create_directory(parent);
    const auto file = parent/"one.hkx";
    auto read = [&] { return walk_study::enumerate(root.string()+"\\"); };
    std::ofstream(file) << "abc";
    auto a = read();
    check(!a.failed && a.opens == 9 && a.ends == 9 && a.files == 1);
    check(a.rows == read().rows);
    std::ofstream(file) << "d";
    check(a.rows != read().rows);
    std::ofstream(file) << "abc";
    check(a.rows == read().rows);
    check(SetFileAttributesA(file.string().c_str(),FILE_ATTRIBUTE_ARCHIVE|FILE_ATTRIBUTE_HIDDEN));
    check(a.rows != read().rows);
    check(SetFileAttributesA(file.string().c_str(),FILE_ATTRIBUTE_ARCHIVE));
    fs::rename(file,parent/"two.hkx");
    check(a.rows != read().rows);
    std::ofstream(file) << "abc";
    check(read().files == 2);
    fs::remove(file);
    fs::remove(parent/"two.hkx");
    check(read().files == 0);
    fs::remove(root/"data"/"SOUND");
    check(read().failed);
    std::cout << "PASS nested traversal, order, size, attribute, rename, add, delete, missing root\n";
}
