#define STARTUP_STREAM_TEST
#include "../startup/pluginfiles/SuiteFiles.cpp"
#include <array>
#include <cstdlib>
#include <fcntl.h>

namespace io = startup::suite::PluginFiles;
static void check(bool ok, int line) {
    if (!ok) {
        std::fprintf(stderr, "stream test failed at %d, errors %d/%lu, faults %llu, differences %llu\n",
                     line,errno,GetLastError(),io::faults,io::mismatches);
        std::exit(1);
    }
}
#define check(...) check((__VA_ARGS__), __LINE__)

int main() {
    std::array<unsigned char, 131077> data{};
    for (std::size_t i=0; i<data.size(); ++i) data[i] = static_cast<unsigned char>(i*37+13);
    char output[4096]{};
    io::active = true;
    io::mapped = true;
    const auto make = [&] {
        FILE* f{};
        check(!tmpfile_s(&f) && f);
        check(std::fwrite(data.data(),1,data.size(),f) == data.size());
        check(!std::fflush(f) && !std::fseek(f,0,SEEK_SET));
        // tmpfile_s gives us a w+b stream. Reopen the seeded file with a
        // read-only descriptor, keeping the automatic delete-on-close lifetime.
        check(!io::binary("w+b"));
        const auto process = GetCurrentProcess();
        HANDLE copy{};
        check(DuplicateHandle(process,reinterpret_cast<HANDLE>(_get_osfhandle(_fileno(f))),
                              process,&copy,0,FALSE,DUPLICATE_SAME_ACCESS));
        check(!std::fclose(f));
        const int fd = _open_osfhandle(reinterpret_cast<intptr_t>(copy),_O_RDONLY | _O_BINARY);
        check(fd >= 0);
        f = _fdopen(fd,"rb");
        check(f);
        io::opened(f, "test.esp", "rb", 0, 1);
        check(io::files.at(f).view == nullptr);
        return f;
    };
    auto* f = make();
    for (unsigned i=0; i<1024; ++i) {
        const auto pos = (i * 7919u) % (data.size() - sizeof(output));
        const auto count = 1u + i%1024u;
        check(!io::seek<long,::fseek>(f, static_cast<long>(pos), SEEK_SET));
        check(io::read(output,4,count,f) == count);
        check(!std::memcmp(output,data.data()+pos,count*4));
        check(_ftelli64(f) == static_cast<__int64>(pos+count*4));
        check(!std::ferror(f) && !std::feof(f));
    }
    check(io::transfers == 1024 - io::warmupReads - 4 && !io::mismatches && !io::faults);
    check(!io::seek<__int64,::_fseeki64>(f, -5, SEEK_END));
    check(io::read(output,1,16,f) == 5 && std::feof(f));
    check(io::read(output,1,1,f) == 0 && std::feof(f));
    check(!io::seek<long,::fseek>(f, -4, SEEK_CUR) && !std::feof(f));
    check(io::read(output,2,1,f)==1);
    check(io::pushBack('Q', f) == 'Q' && io::retired == 1);
    check(io::read(output,1,1,f)==1 && output[0]=='Q');
    check(!io::close(f) && io::files.empty() && !io::mismatches);
    f = make();
    for (std::size_t i=0; i<=io::warmupReads; ++i) check(io::read(output,1,1,f)==1);
    check(io::files.at(f).view != nullptr);
    // Simulate an external position change outside the measured callbacks.
    check(!std::fseek(f, 170, SEEK_SET));
    check(io::read(output,1,12,f)==12 && !std::memcmp(output,data.data()+170,12));
    check(io::mismatches == 1 && !io::files.at(f).view);
    check(!io::close(f) && io::files.empty() && io::releases==2 && !io::faults);
    std::puts("PASS 1024 reads, positions, EOF, pushback, external reposition, cleanup");
}
