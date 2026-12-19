// NanoSVG headers come from the external build root and are checked against
// the supported Wheeler build's PDB. Keep the same color table and settings.
#include "PreparedIcons.h"
#include <memory>
#include <string>
#define NANOSVG_IMPLEMENTATION
#define NANOSVG_ALL_COLOR_KEYWORDS
#define NANOSVGRAST_IMPLEMENTATION
#include <nanosvg.h>
#include <nanosvgrast.h>

namespace startup::suite::Images {
    bool render(const std::string& bytes,Icon& out) {
        if (bytes.empty() || bytes.size()>256*1024 || bytes.find('\0')!=std::string::npos) return false;
        std::string text=bytes;
        std::unique_ptr<NSVGimage,decltype(&nsvgDelete)> image(nsvgParse(text.data(),"px",96.f),nsvgDelete);
        if (!image || !image->shapes || !(image->width>=1 && image->width<=2048 &&
            image->height>=1 && image->height<=2048)) return false;
        const int w=static_cast<int>(image->width), h=static_cast<int>(image->height);
        std::unique_ptr<NSVGrasterizer,decltype(&nsvgDeleteRasterizer)> raster(
            nsvgCreateRasterizer(),nsvgDeleteRasterizer);
        if (!raster) return false;
        std::vector<Icon::Word> pixels(std::size_t(w)*h);
        nsvgRasterize(raster.get(),image.get(),0,0,1,reinterpret_cast<unsigned char*>(pixels.data()),w,h,w*4);
        return out.pack(w,h,pixels);
    }
}
