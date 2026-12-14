#pragma once
#include "BlockIndex.h"

namespace startup::inflate {
// Only for the validated, one-use record reader at the game boundary. The
// caller checks the status, calls inflateEnd immediately and drops z_stream.
// Never continue a stream after this path. Never set the decoder's fields.
struct Request {
    Bytef* src;
    uInt n;
    Bytef* dest;
    uInt capacity;
    explicit Request(const z_stream& s) noexcept :src(s.next_in),n(s.avail_in),dest(s.next_out),capacity(s.avail_out){}
    bool valid()const noexcept{
        if(!src||!dest||!eligible(n,capacity))return false;
        auto a=reinterpret_cast<std::uintptr_t>(src),b=reinterpret_cast<std::uintptr_t>(dest);
        return a<b ? b-a>=n : a-b>=capacity;
    }
    U32 checksum() const noexcept {
        return (U32(src[n-4])<<24)|(U32(src[n-3])<<16)|(U32(src[n-2])<<8)|src[n-1];
    }
    // Additional checks on the normal path, not fields to copy or synthesize.
    bool consumed(const z_stream& s) const noexcept {
        return s.next_in==src+n && !s.avail_in && s.total_in==n &&
               s.next_out==dest+capacity && !s.avail_out &&
               s.total_out==capacity && !s.msg && s.adler==checksum();
    }
    bool idle(const z_stream& s) const noexcept {
        return !s.total_in&&!s.total_out&&!s.msg;
    }
    // The input and destination may be borrowed from the game only until
    // the end of this call. Only the content of the output buffer changes.
    void deliver(const unsigned char* bytes) const noexcept {
        std::memcpy(dest,bytes,capacity);
    }
};
} // namespace startup::inflate
