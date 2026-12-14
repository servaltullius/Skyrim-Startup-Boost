#include "../startup/pixels/SvgPixels.h"
#include <cassert>
#include <iostream>
#include <random>
#include <algorithm>

using namespace startup::pixels;
using Bytes=std::vector<Byte>;

static void reference(Bytes& m,int start,int w,int h,int p) {
    for(int y=0;y<h;++y) for(int x=0;x<w;++x){
        const auto i=start+y*p+x*4;
        if (m[i+3]) for(int k=0;k<3;++k) m[i+k]=Byte(255*int(m[i+k])/m[i+3]);
    }
    const auto base=m;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x){
        const int i=start+y*p+x*4;
        if (base[i+3]) continue;
        for(int k=0;k<3;++k){
            int acc=0,n=0;
            const int ids[]={x>1?i-4:i,x+1<w?i+4:i,y>1?i-p:i,y+1<h?i+p:i};
            for(int j:ids) if(base[j+3]) { acc+=base[j+k]; ++n; }
            if(n) m[i+k]=Byte(acc/n);
        }
    }
}
static void blendReference(Byte* dst,int n,const Byte* coverage,std::uint32_t color) {
    auto q=[](unsigned v){return ((v+1)*257)>>16;};
    for (int i=0;i<n;++i) {
        auto amount=q(coverage[i]*(color>>24));
        for (int k=0;k<4;++k) {
            const auto a=k<3?q(((color>>(8*k))&255u)*amount):amount;
            auto& b=dst[4*i+k];
            b=Byte(a+q(b*(255-amount)));
        }
    }
}

int main() {
    std::mt19937 rng(12122026);
    Rows rows;
    std::size_t count=0,blends=0;
    for(int w=1;w<=100;++w) for(int h:{1,2,3,5,24})
        for(int alpha:{0,1,2,3,4,5,6,7}) {
            const int pad=(rng()%9),pitch=4*w+pad,begin=4+(rng()%16);
            Bytes actual(begin+pitch*h+31);
            for(auto& c:actual) c=Byte(rng());
            for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
                auto& a=actual[begin+y*pitch+x*4+3];
                switch (alpha) {
                    case 0:a=0;break;
                    case 1:a=255;break;
                    case 2:a=(rng()&1)?255:0;break;
                    case 3:a=(x&31)==31?255:0;break;
                    case 4:a=x%32==0?1:0;break;
                    case 5:a=(x==0 || y==0)?254:0;break;
                    case 6:a=(x+1==w && y+1==h)?128:0;break;
                }
            }
            auto expected=actual;
            reference(expected,begin,w,h,pitch);
            unpremultiply(actual.data()+begin,w,h,pitch,rows);
            assert(expected==actual);
            ++count;
        }
    assert(!acceptable(-1,10,10) && !acceptable(1,90,3) && !acceptable(65535,20,2));
    for(unsigned alpha=0;alpha<256;++alpha) {
        for(int n:{1,3,4,6,7,8,31,32,33,99,256,515}){
            const auto color=(alpha<<24)|(rng()&0x00ffffffu);
            Bytes mask(n), dst(4*n+32);
            for(int i=0;i<n;++i)mask[i]=Byte(i);
            if(n>=512) for(int i=256;i<n;++i)mask[i]=(i<380?0:255);
            for(auto& b:dst)b=Byte(rng());
            auto expected=dst;
            const auto offset=alpha&15;
            blendReference(expected.data()+offset,n,mask.data(),color);
            solid(dst.data()+offset,n,mask.data(),color);
            assert(dst==expected);
            blends+=n;
        }
    }
    std::cout<<count<<" images incl. padded rows, "<<blends<<" RGBA blends passed\n";
}
