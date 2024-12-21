#pragma once

#include <fstream>
#include <stdexcept>
#include <cstdint>
#include <vector>
#include <cstring>

namespace ITCH {

class Reader {
public:
    Reader(const char* filename, size_t bufferSize = 8192);
    ~Reader();

    Reader(const Reader&) = delete;
    Reader& operator=(const Reader&) = delete;

    const char* nextMessage();
    long long getTotalBytesRead() const;

private:
    struct PcapPacketHeader {
        uint32_t ts_sec;  
        uint32_t ts_usec; 
        uint32_t incl_len;   
        uint32_t orig_len;    
    };

    std::ifstream ifs_;
    size_t bufferSize_;
    std::vector<char> buffer_;
    size_t bufferPos_;
    size_t bufferEnd_;
    long long totalBytesRead_;

    const size_t headerOffset_ = 46;
    bool parseNextPacket();
    void manageBuffer();
};

} 
