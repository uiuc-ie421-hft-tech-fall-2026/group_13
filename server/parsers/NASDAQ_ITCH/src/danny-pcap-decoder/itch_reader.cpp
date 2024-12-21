#include "itch_reader.hpp"
#include <iostream>
#include <cstring>

namespace ITCH {

Reader::Reader(const char* filename, size_t bufferSize)
    : ifs_(filename, std::ios::binary),
      bufferSize_(bufferSize),
      buffer_(bufferSize, 0),
      bufferPos_(0),
      bufferEnd_(0),
      totalBytesRead_(0)
{
    if (!ifs_.is_open()) {
        throw std::runtime_error(std::string("Failed to open PCAP file: ") + filename);
    }
    std::cout << "[Reader] Opened PCAP file: " << filename << "\n";
}

Reader::~Reader()
{
    if (ifs_.is_open()) {
        ifs_.close();
        std::cout << "[Reader] Closed PCAP file.\n";
    }
}

bool Reader::parseNextPacket()
{
    PcapPacketHeader ph;
    ifs_.read(reinterpret_cast<char*>(&ph), sizeof(ph));
    if (ifs_.gcount() != sizeof(ph)) {
        return false;
    }

    if (ph.incl_len == 0) {
        std::cerr << "[Reader] Warning: Packet with zero length. Skipping.\n";
        return true; // Continue to the next packet
    }

    if (ph.incl_len < headerOffset_) {
        std::cerr << "[Reader] Warning: Packet too small (" << ph.incl_len << " bytes). Skipping.\n";
        return true; // Continue to the next packet
    }

    std::vector<char> packetData(ph.incl_len);
    ifs_.read(packetData.data(), ph.incl_len);
    if (static_cast<size_t>(ifs_.gcount()) != ph.incl_len) {
        throw std::runtime_error("Failed to read full packet data.");
    }

    size_t itchDataLength = ph.incl_len - headerOffset_;
    if (bufferEnd_ + itchDataLength > bufferSize_) {
        manageBuffer();

        if (bufferEnd_ + itchDataLength > bufferSize_) {
            std::cerr << "[Reader] Error: Insufficient buffer space after managing.\n";
            return false; 
        }
    }

    std::memcpy(buffer_.data() + bufferEnd_, packetData.data() + headerOffset_, itchDataLength);
    bufferEnd_ += itchDataLength;
    totalBytesRead_ += itchDataLength;

    return true;
}

void Reader::manageBuffer()
{
    if (bufferPos_ > 0 && bufferPos_ < bufferEnd_) {
        size_t remaining = bufferEnd_ - bufferPos_;
        std::memmove(buffer_.data(), buffer_.data() + bufferPos_, remaining);
        bufferPos_ = 0;
        bufferEnd_ = remaining;
    } else if (bufferPos_ >= bufferEnd_) {
        bufferPos_ = 0;
        bufferEnd_ = 0;
    }
}

const char* Reader::nextMessage()
{
    while (true) {
        if (bufferEnd_ - bufferPos_ < 1) {
            manageBuffer();
            if (!parseNextPacket()) {
                return nullptr;
            }
            continue;
        }

        char messageType = buffer_[bufferPos_];
        size_t expectedMessageLength = 0;

        switch (messageType) {
            default:
                bufferPos_ += 1;
                continue;
        }

        if (bufferEnd_ - bufferPos_ < 1 + expectedMessageLength) {
            manageBuffer();
            if (!parseNextPacket()) {
                return nullptr;
            }
            continue;
        }

        const char* messagePtr = buffer_.data() + bufferPos_;
        bufferPos_ += 1 + expectedMessageLength;
        return messagePtr;
    }
}

long long Reader::getTotalBytesRead() const
{
    return totalBytesRead_;
}

} 
