#pragma once

#include "itch_reader.hpp"
#include <vector>
#include <string>

class NasdaqParser
{
public:
    NasdaqParser(const std::string& itch_file, size_t bufferSize = 2048);

    NasdaqParser(const NasdaqParser&) = delete;
    NasdaqParser& operator=(const NasdaqParser&) = delete;

    std::vector<std::string> parse_next_message();

    std::vector<std::vector<std::string>> parse_all_messages();

private:
    ITCH::Reader reader_;
};
