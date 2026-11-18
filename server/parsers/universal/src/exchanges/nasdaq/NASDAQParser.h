#ifndef NASDAQPARSER_H
#define NASDAQPARSER_H



#include "../../base/ParserBase.h"
#include "../../../src/base/CSVBuilder.h"
#include "NASDAQMessages.h"
#include <optional>
#include <vector>
#include <string>


class NASDAQParser : public ParserBase {
private:
    std::optional<uint64_t> session_midnight_ns_;

    void emit_non_cross_trade(const std::vector<std::string>& trade,
        uint64_t sequence, uint64_t timestamp, const PcapPacketHeader& pcap_header);

    struct NASDAQPacketHeader {
        uint8_t msgType;           
        uint16_t stockLocate;  
        uint16_t trackingNumber;  
        uint64_t timestamp;   
    };

    struct NASDAQMessageHeader {
        // UPDATE WITH NASDAQ SETTINGS
        uint16_t msgSize;
        uint16_t msgType;
    };

    enum MessageType : uint8_t {
        SYSTEM_EVENT = 'S',
        STOCK_DIRECTORY = 'R',
        STOCK_TRADING_ACTION = 'H',
        REG_SHO_RESTRICTION = 'Y',
        MARKET_PARTICIPANT_POSITION = 'L',
        MWCB_DECLINE_LEVEL = 'V',
        MWCB_STATUS = 'W',
        IPO_QUOTING_PERIOD_UPDATE = 'K',
        LULD_AUCTION_COLLAR = 'J',
        OPERATIONAL_HALT = 'h',
        ADD_ORDER = 'A',
        ADD_ORDER_MPID = 'F',
        ORDER_EXECUTED = 'E',
        ORDER_EXECUTED_WITH_PRICE = 'C',
        ORDER_CANCEL = 'X',
        ORDER_DELETE = 'D',
        ORDER_REPLACE = 'U',
        TRADE_NON_CROSS = 'P',
        TRADE_CROSS = 'Q',
        BROKEN_TRADE = 'B',
        NET_ORDER_IMBALANCE_INDICATOR = 'I',
        RETAIL_PRICE_IMPROVEMENT_INDICATOR = 'O'
    };



public:
    NASDAQParser(const std::string& input_file,
        const std::string& output_file,
        bool enable_full_writer = true,
        const std::string& prl_output_file = "results_PRL.csv",
        bool enable_prl_writer = true,
        const std::string& trd_output_file = "results_TRD.csv",
        bool enable_trd_writer = true,
        const std::set<uint16_t>& allowed_messages = {},
        const std::vector<std::string>& custom_header = {},
        std::optional<uint64_t> session_midnight_ns = std::nullopt);

    ~NASDAQParser() override = default;

protected:
    // Overrides from ParserBase
    std::vector<std::vector<std::string>> parse_multimessage_payload(const std::vector<uint8_t>& packet_data,
        size_t packet_number,
        const PcapPacketHeader& pcap_header) override;
        std::vector<std::string> parse_payload(const std::vector<uint8_t>& packet_data,
        size_t packet_number,
        const PcapPacketHeader& pcap_header) override;
    std::vector<std::string> parse_by_message_type(uint8_t messageType, const std::vector<uint8_t>& data, size_t& offset);

    // NASDAQ-specific template parsers
    // Control Message Types
    std::vector<std::string> parse_message_1_sequenceNumberReset(const std::vector<uint8_t>& data, size_t& offset);

    // NASDAQ ITCH parsers
    std::vector<std::string> parse_system_event(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_stock_directory(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_stock_trading_action(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_reg_sho_restriction(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_market_participant_position(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_mwcb_decline_level(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_mwcb_status(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_ipo_quoting_period_update(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_luld_auction_collar(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_operational_halt(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_add_order(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_add_order_mpid(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_order_executed(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_order_executed_with_price(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_order_cancel(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_order_delete(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_order_replace(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_trade_non_cross(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_trade_cross(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_broken_trade(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_net_order_imbalance_indicator(const std::vector<uint8_t>& data, size_t& offset);
    std::vector<std::string> parse_retail_price_improvement_indicator(const std::vector<uint8_t>& data, size_t& offset);

    // Add any additional MESSAGES here
};



#endif //NASDAQPARSER_H
