#ifndef NASDAQ_ITCH_PARSER_H
#define NASDAQ_ITCH_PARSER_H

#include <iostream>
#include <fstream>
#include <vector>
#include <string>
#include <cstring>
#include <iomanip>
#include <stdexcept>
#include <cstdint>
#include <unordered_map>
#include <chrono>
#include <sstream>

// Define the ITCH message types with full range of known types
enum ITCHMessageType {
    SYSTEM_EVENT = 'S',
    STOCK_DIRECTORY = 'R',
    ADD_ORDER = 'A',
    ADD_ORDER_MPID = 'F',
    ORDER_EXECUTED = 'E',
    ORDER_EXECUTED_WITH_PRICE = 'C',
    ORDER_CANCEL = 'X',
    ORDER_DELETE = 'D',
    ORDER_REPLACE = 'U',
    TRADE = 'P',
    TRADE_CROSS = 'Q',
    BROKEN_TRADE = 'B',
    NET_ORDER_IMBALANCE = 'I',
    RETAIL_PRICE_IMPROVEMENT = 'N'
};

class ITCHParser {
private:
    std::ifstream input_file;
    std::ofstream trades_file;
    std::ofstream orders_file;
    std::ofstream system_events_file;
    std::ofstream market_data_file;

    // Tracking statistics
    struct ParserStats {
        uint64_t total_messages = 0;
        uint64_t trades_count = 0;
        uint64_t orders_count = 0;
        std::unordered_map<char, uint64_t> message_type_counts;
    } parser_stats;

    struct ITCHMessageHeader {
        uint16_t message_length;
        uint8_t message_type;
    };

    // Enhanced field extraction methods
    template <typename T>
    T extract_field(const std::vector<uint8_t>& buffer, size_t& offset) {
        if (offset + sizeof(T) > buffer.size()) {
            throw std::runtime_error("Buffer underflow while extracting field");
        }
        T field;
        std::memcpy(&field, buffer.data() + offset, sizeof(T));
        // Convert from network byte order (big-endian) if necessary
        if constexpr (sizeof(T) > 1) {
            field = be_to_host(field);
        }
        offset += sizeof(T);
        return field;
    }

    template <typename T>
T be_to_host(T value) {
    if constexpr (__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__) {
        T result = 0;
        for (size_t i = 0; i < sizeof(T); ++i) {
            result = (result << 8) | ((value >> (i * 8)) & 0xFF);
        }
        return result;
    } else {
        return value; // Big-endian systems don't need conversion
    }
}


    std::string extract_string(const std::vector<uint8_t>& buffer, size_t length, size_t& offset) {
        if (offset + length > buffer.size()) {
            throw std::runtime_error("Buffer underflow while extracting string");
        }
        std::string str(buffer.begin() + offset, buffer.begin() + offset + length);
        offset += length;
        return str;
    }

    // Enhanced message parsing methods
    void parse_system_event(const std::vector<uint8_t>& buffer, size_t& offset) {
        uint64_t timestamp = extract_field<uint64_t>(buffer, offset);
        uint8_t event_code = extract_field<uint8_t>(buffer, offset);
        
        system_events_file << timestamp << "," 
                            << static_cast<char>(event_code) << "\n";
        
        parser_stats.message_type_counts[SYSTEM_EVENT]++;
    }

    uint64_t extract_field_48bit(const std::vector<uint8_t>& buffer, size_t& offset) {
    if (offset + 6 > buffer.size()) {
        throw std::runtime_error("Buffer underflow while extracting 48-bit field");
    }
    uint64_t value = 0;
    for (size_t i = 0; i < 6; ++i) {
        value = (value << 8) | buffer[offset + i];
    }
    offset += 6;
    return value;
    }

    void parse_stock_directory(const std::vector<uint8_t>& buffer, size_t& offset) {
    uint16_t stock_locate = extract_field<uint16_t>(buffer, offset);
    uint16_t tracking_number = extract_field<uint16_t>(buffer, offset);
    uint64_t timestamp = extract_field_48bit(buffer, offset); // Use 6-byte timestamp
    std::string stock = extract_string(buffer, 8, offset);
    char market_category = extract_field<char>(buffer, offset);
    char financial_status = extract_field<char>(buffer, offset);
    uint32_t round_lot_size = extract_field<uint32_t>(buffer, offset);
    char round_lots_only = extract_field<char>(buffer, offset);

    market_data_file << timestamp << ","
                     << stock << ","
                     << market_category << ","
                     << financial_status << ","
                     << round_lot_size << ","
                     << round_lots_only << "\n";

    parser_stats.message_type_counts[STOCK_DIRECTORY]++;
}



    void parse_add_order(const std::vector<uint8_t>& buffer, size_t& offset, bool with_MPID = false) {
        uint64_t timestamp = extract_field<uint64_t>(buffer, offset);
        uint64_t order_id = extract_field<uint64_t>(buffer, offset);
        char side = extract_field<char>(buffer, offset);
        uint32_t shares = extract_field<uint32_t>(buffer, offset);
        std::string stock = extract_string(buffer, 8, offset);
        uint32_t price = extract_field<uint32_t>(buffer, offset);
        
        std::string mpid = with_MPID ? extract_string(buffer, 4, offset) : "N/A";

        orders_file << timestamp << "," 
                    << order_id << "," 
                    << side << "," 
                    << shares << "," 
                    << stock << "," 
                    << price << "," 
                    << mpid << "\n";
        
        parser_stats.orders_count++;
        parser_stats.message_type_counts[with_MPID ? ADD_ORDER_MPID : ADD_ORDER]++;
    }

    void parse_trade(const std::vector<uint8_t>& buffer, size_t& offset) {
        uint64_t timestamp = extract_field<uint64_t>(buffer, offset);
        uint64_t order_id = extract_field<uint64_t>(buffer, offset);
        char side = extract_field<char>(buffer, offset);
        uint32_t shares = extract_field<uint32_t>(buffer, offset);
        std::string stock = extract_string(buffer, 8, offset);
        uint32_t price = extract_field<uint32_t>(buffer, offset);
        uint64_t match_number = extract_field<uint64_t>(buffer, offset);

        trades_file << timestamp << "," 
                    << order_id << "," 
                    << side << "," 
                    << shares << "," 
                    << stock << "," 
                    << price << "," 
                    << match_number << "\n";
        
        parser_stats.trades_count++;
        parser_stats.message_type_counts[TRADE]++;
    }

    void parse_message(const std::vector<uint8_t>& buffer) {
    size_t offset = 0;

    while (offset < buffer.size()) {
        uint16_t message_length = extract_field<uint16_t>(buffer, offset);
        char message_type = extract_field<char>(buffer, offset);

        parser_stats.total_messages++;

        size_t message_end = offset + message_length - 1; // Remaining message length

        try {
            switch (message_type) {
                case SYSTEM_EVENT:
                    parse_system_event(buffer, offset);
                    break;
                case STOCK_DIRECTORY:
                    parse_stock_directory(buffer, offset);
                    break;
                case ADD_ORDER:
                    parse_add_order(buffer, offset);
                    break;
                case ADD_ORDER_MPID:
                    parse_add_order(buffer, offset, true);
                    break;
                case TRADE:
                    parse_trade(buffer, offset);
                    break;
                default:
                    offset = message_end; // Skip unknown message type
                    break;
            }
        } catch (const std::exception& e) {
            std::cerr << "Error parsing message: " << e.what() << std::endl;
            offset = message_end; // Skip to next message
        }
    }
}


    void print_parser_stats() {
        std::cout << "Parsing Statistics:\n"
                  << "Total Messages: " << parser_stats.total_messages << "\n"
                  << "Trades: " << parser_stats.trades_count << "\n"
                  << "Orders: " << parser_stats.orders_count << "\n"
                  << "Message Type Counts:\n";
        
        for (const auto& [type, count] : parser_stats.message_type_counts) {
            std::cout << static_cast<char>(type) << ": " << count << "\n";
        }
    }

public:
    ITCHParser(const std::string& input_filename, const std::string& output_prefix) {
        input_file.open(input_filename, std::ios::binary);
        
        trades_file.open(output_prefix + "_trades.csv");
        orders_file.open(output_prefix + "_orders.csv");
        system_events_file.open(output_prefix + "_system_events.csv");
        market_data_file.open(output_prefix + "_market_data.csv");

        // Write CSV headers
        trades_file << "Timestamp,OrderID,Side,Shares,Stock,Price,MatchNumber\n";
        orders_file << "Timestamp,OrderID,Side,Shares,Stock,Price,MPID\n";
        system_events_file << "Timestamp,EventCode\n";
        market_data_file << "Timestamp,Stock,MarketCategory,FinancialStatus,RoundLotSize,RoundLotsOnly\n";

        if (!input_file.is_open() || !trades_file.is_open() || 
            !orders_file.is_open() || !system_events_file.is_open() || 
            !market_data_file.is_open()) {
            throw std::runtime_error("Failed to open input or output files");
        }
    }

    ~ITCHParser() {
        print_parser_stats();
        
        if (input_file.is_open()) input_file.close();
        if (trades_file.is_open()) trades_file.close();
        if (orders_file.is_open()) orders_file.close();
        if (system_events_file.is_open()) system_events_file.close();
        if (market_data_file.is_open()) market_data_file.close();
    }

    void parse() {
        input_file.ignore(24); // Skip global PCAP header

        std::vector<uint8_t> packet_buffer(65536); // Increased buffer size
        while (input_file.read(reinterpret_cast<char*>(packet_buffer.data()), packet_buffer.size())) {
            parse_message(packet_buffer);
        }
    }
};

#endif // NASDAQ_ITCH_PARSER_H

// Main function
int main(int argc, char* argv[]) {
    if (argc != 3) {
        std::cerr << "Usage: " << argv[0] << " <input_pcap_file> <output_prefix>\n";
        return 1;
    }

    try {
        ITCHParser parser(argv[1], argv[2]);
        parser.parse();
        std::cout << "Parsing completed successfully!\n";
    } catch (const std::exception& e) {
        std::cerr << "Error: " << e.what() << "\n";
        return 1;
    }

    return 0;
}