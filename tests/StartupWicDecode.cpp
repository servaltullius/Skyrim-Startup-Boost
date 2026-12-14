#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <d3d11.h>
#include "../startup/resourcework/Decode.h"

#include <iostream>
#include <filesystem>
#include <fstream>
#include <stdexcept>

int wmain(int argc, wchar_t** argv) {
    startup::ComSession session;
    if (FAILED(session.status) || argc < 2) return 2;
    std::vector<std::wstring> files;
    for (int j=1; j<argc; ++j) {
        for (const auto& x : std::filesystem::recursive_directory_iterator(argv[j]))
            if (x.is_regular_file() && x.path().extension()==L".png") files.push_back(x.path().wstring());
    }
    if (files.size() < 2) return 3;
    std::size_t fallback=0, diff=0, bytes=0;
    const auto main=std::this_thread::get_id();
    const auto begin=std::chrono::steady_clock::now();
    auto review=startup::decode(files,[&](std::size_t i, startup::Buffer buffer) {
        if (std::this_thread::get_id()!=main) throw std::runtime_error("wrong owner");
        if (!buffer) { ++fallback; return; }
        DirectX::ScratchImage a;
        if (FAILED(DirectX::LoadFromWICFile(files[i].c_str(),DirectX::WIC_FLAGS_IGNORE_SRGB,nullptr,a)) ||
            !startup::same_image(a,*buffer)) ++diff;
        else bytes+=a.GetPixelsSize();
    });
    const auto stamp=[](auto start){return std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();};
    std::cout<<"images="<<files.size()<<" workers="<<review.workers<<" fallback="<<fallback
             <<" diff="<<diff<<" bytes="<<bytes<<" max="<<review.maxBytes<<" audit_s="<<stamp(begin)<<'\n';
    if (fallback || diff || !bytes || review.workers<2) return 4;

    for(int phase : {0,1,1,0,0,1}) {
        auto start=std::chrono::steady_clock::now();
        // Hold the published buffers to match the lifetime of textures in the UI.
        std::vector<startup::Buffer> images;
        std::size_t total=0;
        auto consume=[&](std::size_t i, startup::Buffer img){
            if (std::this_thread::get_id()!=main || i!=images.size()) throw std::runtime_error("order");
            if (!img) {
                if (phase) throw std::runtime_error("worker failure");
                img=std::make_shared<DirectX::ScratchImage>();
                if(FAILED(DirectX::LoadFromWICFile(files.at(i).c_str(),DirectX::WIC_FLAGS_IGNORE_SRGB,nullptr,*img)))
                    throw std::runtime_error("read");
            }
            total+=img->GetPixelsSize();
            images.push_back(std::move(img));
        };
        if (phase) startup::decode(files,consume);
        else for(std::size_t i=0; i<files.size(); ++i)consume(i,{});
        if (total!=bytes) return 5;
        std::cout<<(phase ? "ordered_s=" : "original_s=")<<stamp(start)<<" bytes="<<total<<'\n';
    }
    files.push_back(L"?:\\invalid-path-for-fallback-test.png");
    std::size_t off=0;
    const auto failed=startup::decode(files,[&](auto i, startup::Buffer data){
        if (i!=off || data) throw std::runtime_error("unreadable file");
        ++off;
    });
    if(failed.workers || off!=files.size()) return 6;
    std::cout<<"fallback_ok="<<off<<'\n';
}
