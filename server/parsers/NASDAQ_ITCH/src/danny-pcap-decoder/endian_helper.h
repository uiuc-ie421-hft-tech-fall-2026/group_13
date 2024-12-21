#pragma once

#if defined(_WIN32) || defined(_MSC_VER)
    #include <cstdlib> 
    #include <cstdint>

    inline uint16_t be16toh(uint16_t x) {
        return _byteswap_ushort(x);
    }

    inline uint32_t be32toh(uint32_t x) {
        return _byteswap_ulong(x);
    }

    inline uint64_t be64toh(uint64_t x) {
        return _byteswap_uint64(x);
    }
#else
    #include <endian.h>    // for be16toh, etc. linux/unix systems, not windows
#endif
