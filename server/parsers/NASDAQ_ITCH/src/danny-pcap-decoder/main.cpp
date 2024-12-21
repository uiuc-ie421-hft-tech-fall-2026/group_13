#include "NasdaqParser.hpp"
#include <iostream>
#include <exception>

int main()
{
    std::cout << "=== NASDAQ ITCH PCAP Parser ===\n\n";
    try {
        const std::string pcap_file = 
            "C:\\data\\dev\\group_02_project\\server\\parsers\\NASDAQ_ITCH\\data\\nasdaq_itch_v5.pcap";

        std::cout << "[Main] Using PCAP file: " << pcap_file << "\n";

        std::cout << "[Main] Initializing NasdaqParser with 8KB buffer...\n";
        NasdaqParser parser(pcap_file, 8192);

        std::cout << "[Main] Starting to parse all messages...\n";
        auto allMessages = parser.parse_all_messages();

        std::cout << "[Main] Parsing complete. Parsed " 
                  << allMessages.size() 
                  << " message(s).\n";

        if (allMessages.empty()) {
            std::cout << "[Main] [WARNING] No messages were parsed from the file.\n"
                         "Possible reasons:\n"
                         "  1) The PCAP might not actually contain raw ITCH data.\n"
                         "  2) The parser needs to correctly strip Ethernet/IP/UDP headers.\n"
                         "  3) The feed version or byte offsets in the parser are mismatched.\n"
                         "Check your data or parser logic.\n";
        } 
        else {
            size_t printCount = (allMessages.size() < 5 ? allMessages.size() : 5);
            std::cout << "[Main] Showing the first " << printCount << " message(s):\n\n";

            for (size_t i = 0; i < printCount; ++i)
            {
                std::cout << "  MSG[" << i << "]: ";
                const auto& row = allMessages[i];
                for (size_t k = 0; k < row.size(); k++) {
                    std::cout << row[k];
                    if (k < row.size() - 1) {
                        std::cout << ", ";
                    }
                }
                std::cout << "\n";
            }
            std::cout << "\n[Main] Finished printing sample messages.\n";
        }

        std::cout << "[Main] Done.\n";
    }
    catch (const std::exception& ex) {
        std::cerr << "[Main] [ERROR] FATAL: " << ex.what() << std::endl;
        return 1;
    }

    return 0;
}
