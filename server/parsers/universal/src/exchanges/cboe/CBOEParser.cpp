//
// Created by Anton Charov on 11/29/2024.
//

#include "CBOEParser.h"

CBOEParser::CBOEParser(
    const std::string& input_file,
    const std::string& output_file,
    bool enable_full_writer,
    const std::string& prl_output_file,
    bool enable_prl_writer,
    const std::string& trd_output_file,
    bool enable_trd_writer,
    const std::set<uint16_t>& allowed_messages,
    const std::vector<std::string>& custom_header)
: ParserBase(input_file,
    output_file,
    enable_full_writer,
    prl_output_file,
    enable_prl_writer,
    trd_output_file,
    enable_trd_writer,
    allowed_messages,
    {        "PacketNumber", "Timestamp", "pktSize", "deliveryFlag",
    "numberMsgs", "seqNum", "sendTime", "sendTimeNS", "msgSize",
    "msgType", "sourceTimeNS", "symbolIndex", "symbolSeqNum",
    "orderID", "price", "volume","side","firmID","reserved"}
    ) {
    setBigEndian(false);
}

// helper function to format price values
std::string CBOEParser::format_price(uint64_t raw_price, int decimals) {
    double divisor = std::pow(10, decimals);
    double price = raw_price / divisor;
    std::ostringstream oss;
    oss << std::fixed << std::setprecision(decimals) << price;
    return oss.str();
}

std::vector<std::string> CBOEParser::parse_payload(const std::vector<uint8_t>& packet_data,
        size_t packet_number,
        const PcapPacketHeader& pcap_header) {

    std::vector<std::string> row;

    // Check for minimum packet size (46 bytes for payload)
    // @TODO; UPDATE WITH CBOE UDP SIZE (LOOK AT WIRESHARK, NEED TO SKIP BYTES BEFORE YOU GET TO ACTUAL DATA)
    const size_t UDP_HEADER_SIZE = 46; // figure out min packet size ################

    if (packet_data.size() < UDP_HEADER_SIZE) {
        std::cerr << "Packet too small, skipping.\n";
        row.push_back(std::to_string(packet_number)); // Packet number
        // row.push_back(format_timestamp(pcap_header.ts_sec, pcap_header.ts_usec)); // Timestamp
        row.insert(row.end(), 12, ""); // Fill the rest with blanks // does this need to be changed? ################
        return row;
    }

    // Parse the packet (we have reached the UDP payload -- at byte 46)
    const std::vector<uint8_t>& payload_data = packet_data;


    size_t offset = UDP_HEADER_SIZE; // Start after Ethernet header

    // Parse general CBOE packet header
    CBOEPacketHeader cboe_packet_header;
    cboe_packet_header.unit = extract_field<uint8_t>(payload_data, offset, "unit");
    cboe_packet_header.sequence = extract_field<uint32_t>(payload_data, offset, "sequence");
    cboe_packet_header.length = extract_field<uint16_t>(payload_data, offset, "length");
    cboe_packet_header.messageCount = extract_field<uint8_t>(payload_data, offset, "messageCount");
    
    // Parse common message specific header
    CBOEMessageHeader cboe_message_header;
    cboe_message_header.msgSize = extract_field<uint16_t>(payload_data, offset, "msgSize");
    cboe_message_header.msgType = extract_field<uint16_t>(payload_data, offset, "msgType");

    const uint16_t& message_type = cboe_message_header.msgType;

    // Count occurrences of templateID / messageID
    message_count_[message_type]++;

    // Filter non-allowed template == message IDs
    if (!allowed_message_ids_.empty() && allowed_message_ids_.find(message_type) == allowed_message_ids_.end()) {
        logger_.debug("Skipping messageID: " + std::to_string(message_type));
        return {}; // Skip this template
    }

    // Build row with core fields
    row = {
        to_string(cboe_packet_header.length),
        to_string(cboe_packet_header.messageCount),
        to_string(cboe_packet_header.unit),
        to_string(cboe_packet_header.sequence),
        to_string(cboe_message_header.msgSize),
        to_string(message_type)
    };

    // Parse template-specific fields and append to row
    std::vector<std::string> additional_fields = parse_by_message_type(message_type, payload_data, offset);
    row.insert(row.end(), additional_fields.begin(), additional_fields.end());

    return row;
}

std::vector<std::string> CBOEParser::parse_by_message_type(uint16_t messageType, const std::vector<uint8_t>& data, size_t& offset) {
    switch (messageType) {
        // Control messages...
        case CLEAR_QUOTE:
            return parse_clear_quote(data, offset);
        case MARKET_STATUS:
            return parse_market_status(data, offset);
        case ADAP_MESSAGE:
            return parse_adap_message(data, offset);
        case RPI_MESSAGE: 
            return parse_rpi_message(data, offset);
        case TRADE_MESSAGE: 
            return parse_trade_message(data, offset);
        case TRADE_BREAK: 
            return parse_trade_break(data, offset);
        case TRADING_STATUS:
            return parse_trading_status(data, offset);
        default:
        logger_.debug("Unknown message type: " + std::to_string(messageType));
            return {}; // Unknown message ID
    }
}

// Control Message Types
std::vector<std::string> CBOEParser::parse_message_1_sequenceNumberReset(const std::vector<uint8_t> &data,
    size_t &offset) {
    // Establish message 1 struct
    struct Message_1 {
        uint32_t sourceTime;
        uint32_t sourceTimeNS;
        uint8_t productID;
        uint8_t channelID;
    };

    // Instantiate struct
    Message_1 message_1;

    // Extract fields with extract_field, specify bytes of the field, pass in the data, offset, and name you would
    // like it to display in the debug
    message_1.sourceTime = extract_field<uint32_t>(data, offset,"sourceTime");
    message_1.sourceTimeNS = extract_field<uint32_t>(data, offset,"sourceTimeNS");
    message_1.productID = extract_field<uint32_t>(data, offset,"productID");
    message_1.channelID = extract_field<uint32_t>(data, offset,"channelID");

    // Maybe after extracing field clean up the struct, e.g. nulls, formatting, mantissa applications

    // Return row (this will be put into the CSV)
    return {
        to_string(message_1.sourceTime),
        to_string(message_1.sourceTimeNS),
        to_string(message_1.productID),
        to_string(message_1.channelID )
    };

}

std::vector<std::string> CBOEParser::parse_clear_quote(const std::vector<uint8_t>& data, size_t& offset) {
    struct ClearQuoteMessage {
        uint64_t lastUpdateTimestamp;
        std::string symbol;
        uint8_t reserved;
    };

    ClearQuoteMessage msg;
    msg.lastUpdateTimestamp = extract_field<uint64_t>(data, offset, "lastUpdateTimestamp");
    msg.symbol = extract_fixed_length_string(8, data, offset, "symbol");
    msg.reserved = extract_field<uint8_t>(data, offset, "reserved");

    // return to csv
    return {
        to_string(msg.lastUpdateTimestamp),
        msg.symbol,
        to_string(msg.reserved)
    };  
}
std::vector<std::string> CBOEParser::parse_market_status(const std::vector<uint8_t>& data, size_t& offset){
    struct MarketStatusMessage {
            uint64_t timestamp;
            uint8_t reserved;
            char marketStatus;
            char sessionIndicator;
        };

    MarketStatusMessage msg;
    msg.timestamp = extract_field<uint64_t>(data, offset, "timestamp");
    msg.reserved = extract_field<uint8_t>(data, offset, "reserved");
    msg.marketStatus = extract_field<char>(data, offset, "marketStatus");
    msg.sessionIndicator = extract_field<char>(data, offset, "sessionIndicator");

    // return to csv
    return {
        to_string(msg.timestamp),
        to_string(msg.reserved),
        std::string(1, msg.marketStatus),
        std::string(1, msg.sessionIndicator)
    };
}
std::vector<std::string> CBOEParser::parse_adap_message(const std::vector<uint8_t>& data, size_t& offset){
    struct ADAPMessageHeader {
        uint64_t lastUpdateTimestamp;
        std::string symbol;
        uint8_t flags;
        uint8_t adapBlocks;
        uint8_t blockSize;
    };

    ADAPMessageHeader msg;
    msg.lastUpdateTimestamp = extract_field<uint64_t>(data, offset, "lastUpdateTimestamp");
    msg.symbol = extract_fixed_length_string(8, data, offset, "symbol");
    msg.flags = extract_field<uint8_t>(data, offset, "flags");
    msg.adapBlocks = extract_field<uint8_t>(data, offset, "adapBlocks");
    msg.blockSize = extract_field<uint8_t>(data, offset, "blockSize");

    // return to csv
    std::vector<std::string> rows = {
        to_string(msg.lastUpdateTimestamp),
        msg.symbol,
        to_string(msg.flags),
        to_string(msg.adapBlocks),
        to_string(msg.blockSize)
    };

    // Parse ADAP Blocks
    for (size_t i = 0; i < msg.adapBlocks; ++i) {
        if (msg.blockSize == sizeof(uint32_t) + sizeof(uint32_t) + 2) {
            auto block_row = parse_short_update_adap_block(data, offset);
            rows.insert(rows.end(), block_row.begin(), block_row.end());
        } else {
            auto block_row = parse_long_update_adap_block(data, offset);
            rows.insert(rows.end(), block_row.begin(), block_row.end());
        }
    }

    return rows;
}
std::vector<std::string> CBOEParser::parse_rpi_message(const std::vector<uint8_t>& data, size_t& offset){
    struct RPIMessage {
        uint64_t timestamp;
        std::string symbol;
        uint8_t reserved;
        char retailPriceImprovement;
    };

    RPIMessage msg;
    msg.timestamp = extract_field<uint64_t>(data, offset, "timestamp");
    msg.symbol = extract_fixed_length_string(8, data, offset, "symbol");
    msg.reserved = extract_field<uint8_t>(data, offset, "reserved");
    msg.retailPriceImprovement = extract_field<char>(data, offset, "retailPriceImprovement");

    // return to csv
    return {
        to_string(msg.timestamp),
        msg.symbol,
        to_string(msg.reserved),
        std::string(1, msg.retailPriceImprovement)
    };
    }
std::vector<std::string> CBOEParser::parse_trade_message(const std::vector<uint8_t>& data, size_t& offset){
    struct TradeMessage {
        uint64_t transactionTime;
        std::string symbol;
        uint64_t executionId;
        uint64_t lastPrice;
        uint64_t lastQuantity;
        uint64_t cumulativeVolume;
        uint8_t flags;
    };

    TradeMessage msg;
    msg.transactionTime = extract_field<uint64_t>(data, offset, "transactionTime");
    msg.symbol = extract_fixed_length_string(8, data, offset, "symbol");
    msg.executionId = extract_field<uint64_t>(data, offset, "executionId");
    msg.lastPrice = extract_field<uint64_t>(data, offset, "lastPrice");
    msg.lastQuantity = extract_field<uint64_t>(data, offset, "lastQuantity");
    msg.cumulativeVolume = extract_field<uint64_t>(data, offset, "cumulativeVolume");
    msg.flags = extract_field<uint8_t>(data, offset, "flags");

    //return to csv
    return {
        to_string(msg.transactionTime),
        msg.symbol,
        to_string(msg.executionId),
        to_string(msg.lastPrice),
        to_string(msg.lastQuantity),
        to_string(msg.cumulativeVolume),
        to_string(msg.flags)
    };
}
std::vector<std::string> CBOEParser::parse_trade_break(const std::vector<uint8_t>& data, size_t& offset){
    struct TradeBreakMessage {
        uint64_t transactionTime;
        std::string symbol;
        uint64_t executionId;
        uint64_t cumulativeVolume;
        uint8_t flags;
    };

    TradeBreakMessage msg;
    msg.transactionTime = extract_field<uint64_t>(data, offset, "transactionTime");
    msg.symbol = extract_fixed_length_string(8, data, offset, "symbol");
    msg.executionId = extract_field<uint64_t>(data, offset, "executionId");
    msg.cumulativeVolume = extract_field<uint64_t>(data, offset, "cumulativeVolume");
    msg.flags = extract_field<uint8_t>(data, offset, "flags");

    // return to csv
    return {
        to_string(msg.transactionTime),
        msg.symbol,
        to_string(msg.executionId),
        to_string(msg.cumulativeVolume),
        to_string(msg.flags)
    };
}
std::vector<std::string> CBOEParser::parse_trading_status(const std::vector<uint8_t>& data, size_t& offset){
    struct TradingStatusMessage {
        uint64_t timestamp;
        std::string symbol;
        char haltStatus;
        char regSHOAction;
    };

    TradingStatusMessage msg;
    msg.timestamp = extract_field<uint64_t>(data, offset, "timestamp");
    msg.symbol = extract_fixed_length_string(8, data, offset, "symbol");
    msg.haltStatus = extract_field<char>(data, offset, "haltStatus");
    msg.regSHOAction = extract_field<char>(data, offset, "regSHOAction");

    // return to csv
    return {
        to_string(msg.timestamp),
        msg.symbol,
        std::string(1, msg.haltStatus),
        std::string(1, msg.regSHOAction)
    };
}    
std::vector<std::string> CBOEParser::parse_short_update_adap_block(const std::vector<uint8_t>& data, size_t& offset) {
    struct ShortADAPBlock {
        uint8_t reserved;
        char side;
        uint32_t price; // 4.4 Price
        uint32_t quantity;
    };

    ShortADAPBlock block;
    block.reserved = extract_field<uint8_t>(data, offset, "reserved");
    block.side = extract_field<char>(data, offset, "side");
    block.price = extract_field<uint32_t>(data, offset, "price");
    block.quantity = extract_field<uint32_t>(data, offset, "quantity");

    return {
        to_string(block.reserved),
        std::string(1, block.side),
        format_price(block.price, 4),
        to_string(block.quantity)
    };
}

std::vector<std::string> CBOEParser::parse_long_update_adap_block(const std::vector<uint8_t>& data, size_t& offset) {
    struct LongADAPBlock {
        uint8_t reserved;
        char side;
        uint64_t price; // 8.4 Price
        uint64_t quantity;
    };

    LongADAPBlock block;
    block.reserved = extract_field<uint8_t>(data, offset, "reserved");
    block.side = extract_field<char>(data, offset, "side");
    block.price = extract_field<uint64_t>(data, offset, "price");
    block.quantity = extract_field<uint64_t>(data, offset, "quantity");

    return {
        to_string(block.reserved),
        std::string(1, block.side),
        format_price(block.price, 4),
        to_string(block.quantity)
    };
}
