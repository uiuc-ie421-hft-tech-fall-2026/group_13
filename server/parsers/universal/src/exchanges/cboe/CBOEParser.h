#ifndef CBOEPARSER_H
#define CBOEPARSER_H



#include "../../base/ParserBase.h"
#include "../../../src/base/CSVBuilder.h"
#include "CBOEMessages.h"
#include <vector>
#include <string>


class CBOEParser : public ParserBase {
private:

    struct CBOEPacketHeader {
        uint16_t length;      
        uint8_t messageCount;  
        uint8_t unit;          
        uint32_t sequence;  
    };

    struct CBOEMessageHeader {
        uint16_t msgSize;
        uint16_t msgType;
    };
        
    enum MessageType : uint16_t {
        CLEAR_QUOTE = 0xA2,
        MARKET_STATUS = 0xA6,
        ADAP_MESSAGE = 0xA7,
        RPI_MESSAGE = 0xA8,
        TRADE_MESSAGE = 0xA9,
        TRADE_BREAK = 0xAA,
        TRADING_STATUS = 0xAB,
        HEARTBEAT = 0x00
    };


public:
    CBOEParser(
        const std::string& input_file,
        const std::string& output_file,
        bool enable_full_writer = true,
        const std::string& prl_output_file = "results_PRL.csv",
        bool enable_prl_writer = true,
        const std::string& trd_output_file = "results_TRD.csv",
        bool enable_trd_writer = true,
        const std::set<uint16_t>& allowed_messages = {},
        const std::vector<std::string>& custom_header = {});

    ~CBOEParser() override = default;

protected:
    // Overrides from ParserBase
    std::vector<std::string> parse_payload(const std::vector<uint8_t>& packet_data,
        size_t packet_number,
        const PcapPacketHeader& pcap_header) override;
    std::vector<std::string> parse_by_message_type(uint16_t messageType, const std::vector<uint8_t>& data, size_t& offset);

    // CBOE-specific template parsers
    // Control Message Types
    std::vector<std::string> parse_message_1_sequenceNumberReset(const std::vector<uint8_t>& data, size_t& offset);

    // CBOE parsers
    std::vector<std::string> parse_clear_quote(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_market_status(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_adap_message(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_rpi_message(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_trade_message(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_trade_break(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_trading_status(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_short_update_adap_block(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_long_update_adap_block(const std::vector<uint8_t>& data, size_t& offset);
    // Add any additional MESSAGES here
    std::string format_price(uint64_t raw_price, int decimals);

};  



#endif //CBOEPARSER_H
