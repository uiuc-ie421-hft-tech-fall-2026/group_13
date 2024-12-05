#include "NASDAQParser.h"

NASDAQParser::NASDAQParser(const std::string& input_file,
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
    setBigEndian(true);
}

std::vector<std::string> NASDAQParser::parse_payload(const std::vector<uint8_t>& packet_data,
        size_t packet_number,
        const PcapPacketHeader& pcap_header) {

    std::vector<std::string> row;

    // Check for minimum packet size (46 bytes for payload)
    // @TODO; UPDATE WITH NASDAQ UDP SIZE (LOOK AT WIRESHARK, NEED TO SKIP BYTES BEFORE YOU GET TO ACTUAL DATA)
    const size_t UDP_HEADER_SIZE = 46;

    if (packet_data.size() < UDP_HEADER_SIZE) {
        std::cerr << "Packet too small, skipping.\n";
        row.push_back(std::to_string(packet_number)); // Packet number
        // row.push_back(format_timestamp(pcap_header.ts_sec, pcap_header.ts_usec)); // Timestamp
        row.insert(row.end(), 12, ""); // Fill the rest with blanks
        return row;
    }

    // Parse the packet (we have reached the UDP payload -- at byte 46)
    const std::vector<uint8_t>& payload_data = packet_data;


    size_t offset = UDP_HEADER_SIZE; // Start after Ethernet header

    // Parse general NASDAQ packet header
    NASDAQPacketHeader nasdaq_packet_header;
    nasdaq_packet_header.msgType = extract_field<uint8_t>(payload_data, offset, "msgType");
    nasdaq_packet_header.stockLocate = extract_field<uint16_t>(payload_data, offset, "stockLocate");
    nasdaq_packet_header.trackingNumber = extract_field<uint16_t>(payload_data, offset, "trackingNumber");
    nasdaq_packet_header.timestamp = extract_field_with_length<uint64_t>(payload_data, offset, "timestamp", 6); 

    // Parse common message specific header
    NASDAQMessageHeader nasdaq_message_header;
    nasdaq_message_header.msgSize = extract_field<uint16_t>(payload_data, offset, "msgSize");

    const uint16_t& message_type = nasdaq_message_header.msgType;

    // Count occurrences of templateID / messageID
    message_count_[message_type]++;

    // Filter non-allowed template == message IDs
    if (!allowed_message_ids_.empty() && allowed_message_ids_.find(message_type) == allowed_message_ids_.end()) {
        logger_.debug("Skipping messageID: " + std::to_string(message_type));
        return {}; // Skip this template
    }

    // Build row with core fields
    row = {
        to_string(nasdaq_packet_header.msgType),
        to_string(nasdaq_packet_header.stockLocate),
        to_string(nasdaq_packet_header.trackingNumber),
        to_string(nasdaq_packet_header.timestamp),
        to_string(nasdaq_message_header.msgSize)
    };

    // Parse template-specific fields and append to row
    std::vector<std::string> additional_fields = parse_by_message_type(message_type, payload_data, offset);
    row.insert(row.end(), additional_fields.begin(), additional_fields.end());

    return row;
}

std::vector<std::vector<std::string>> NASDAQParser::parse_multimessage_payload(const std::vector<uint8_t>& packet_data,
        size_t packet_number,
        const PcapPacketHeader& pcap_header) {

    std::vector<std::vector<std::string>> rows;

    // Adjust the UDP header size if necessary
    const size_t UDP_HEADER_SIZE = 42; // Ethernet (14) + IP (20) + UDP (8)

    if (packet_data.size() < UDP_HEADER_SIZE) {
        std::cerr << "Packet too small, skipping.\n";
        return rows; // Return empty vector
    }

    size_t offset = UDP_HEADER_SIZE; // Start after headers

    while (offset < packet_data.size()) {

        size_t message_start_offset = offset;

        // Extract message type
        uint8_t message_type = extract_field<uint8_t>(packet_data, offset, "msgType");

        // Parse common fields
        uint16_t stockLocate = extract_field<uint16_t>(packet_data, offset, "stockLocate");
        uint16_t trackingNumber = extract_field<uint16_t>(packet_data, offset, "trackingNumber");
        uint64_t timestamp = extract_field_with_length<uint64_t>(packet_data, offset, "timestamp", 6);

        // Count occurrences of message type
        message_count_[message_type]++;

        // Filter non-allowed message types
        if (!allowed_message_ids_.empty() && allowed_message_ids_.find(message_type) == allowed_message_ids_.end()) {
            logger_.debug("Skipping messageID: " + std::to_string(message_type));
            continue; // Skip this message
        }

        // Build row with core fields
        std::vector<std::string> row = {
            std::to_string(packet_number),
            ParserBase::format_timestamp(pcap_header.ts_sec, pcap_header.ts_usec),
            std::to_string(message_type),
            std::to_string(stockLocate),
            std::to_string(trackingNumber),
            std::to_string(timestamp)
        };

        // Parse message-specific fields
        std::vector<std::string> additional_fields = parse_by_message_type(message_type, packet_data, offset);

        row.insert(row.end(), additional_fields.begin(), additional_fields.end());

        // Append row to rows
        rows.push_back(row);

        // Ensure that the offset has advanced to prevent infinite loops
        if (offset <= message_start_offset) {
            logger_.error("Offset did not advance for message type " + std::to_string(message_type));
            break;
        }
    }

    return rows;
}


std::vector<std::string> NASDAQParser::parse_by_message_type(uint8_t messageType, const std::vector<uint8_t>& data, size_t& offset) {
    switch (messageType) {
        case SYSTEM_EVENT:
            return parse_system_event(data, offset);
        case STOCK_DIRECTORY:
            return parse_stock_directory(data, offset);
        case STOCK_TRADING_ACTION:
            return parse_stock_trading_action(data, offset);
        case REG_SHO_RESTRICTION:
            return parse_reg_sho_restriction(data, offset);
        case MARKET_PARTICIPANT_POSITION:
            return parse_market_participant_position(data, offset);
        case MWCB_DECLINE_LEVEL:
            return parse_mwcb_decline_level(data, offset);
        case MWCB_STATUS:
            return parse_mwcb_status(data, offset);
        case IPO_QUOTING_PERIOD_UPDATE:
            return parse_ipo_quoting_period_update(data, offset);
        case LULD_AUCTION_COLLAR:
            return parse_luld_auction_collar(data, offset);
        case OPERATIONAL_HALT:
            return parse_operational_halt(data, offset);
        case ADD_ORDER:
            return parse_add_order(data, offset);
        case ADD_ORDER_MPID:
            return parse_add_order_mpid(data, offset);
        case ORDER_EXECUTED:
            return parse_order_executed(data, offset);
        case ORDER_EXECUTED_WITH_PRICE:
            return parse_order_executed_with_price(data, offset);
        case ORDER_CANCEL:
            return parse_order_cancel(data, offset);
        case ORDER_DELETE:
            return parse_order_delete(data, offset);
        case ORDER_REPLACE:
            return parse_order_replace(data, offset);
        case TRADE_NON_CROSS:
            return parse_trade_non_cross(data, offset);
        case TRADE_CROSS:
            return parse_trade_cross(data, offset);
        case BROKEN_TRADE:
            return parse_broken_trade(data, offset);
        case NET_ORDER_IMBALANCE_INDICATOR:
            return parse_net_order_imbalance_indicator(data, offset);
        case RETAIL_PRICE_IMPROVEMENT_INDICATOR:
            return parse_retail_price_improvement_indicator(data, offset);
        default:
        logger_.debug("Unknown message type: " + std::to_string(messageType));
            return {}; // Unknown message ID
    }
}
// Control Message Types
std::vector<std::string> NASDAQParser::parse_message_1_sequenceNumberReset(const std::vector<uint8_t> &data,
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

std::vector<std::string> NASDAQParser::parse_system_event(const std::vector<uint8_t>& data, size_t& offset) {
    uint8_t eventCode = extract_field<uint8_t>(data, offset, "eventCode");
    return { std::to_string(eventCode) };
}

std::vector<std::string> NASDAQParser::parse_stock_directory(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint8_t marketCategory = extract_field<uint8_t>(data, offset, "marketCategory");
    uint8_t financialStatus = extract_field<uint8_t>(data, offset, "financialStatus");
    uint32_t roundLotSize = extract_field<uint32_t>(data, offset, "roundLotSize");
    uint8_t roundLotsOnly = extract_field<uint8_t>(data, offset, "roundLotsOnly");

    return {stock, std::to_string(marketCategory), std::to_string(financialStatus),
            std::to_string(roundLotSize), std::to_string(roundLotsOnly)};
}

std::vector<std::string> NASDAQParser::parse_stock_trading_action(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    char tradingState = extract_field<char>(data, offset, "tradingState");
    std::string reason = extract_fixed_length_string(4, data, offset, "reason");

    return {stock, std::string(1, tradingState), reason};
}

std::vector<std::string> NASDAQParser::parse_reg_sho_restriction(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint8_t regSHOAction = extract_field<uint8_t>(data, offset, "regSHOAction");

    return {stock, std::to_string(regSHOAction)};
}

std::vector<std::string> NASDAQParser::parse_market_participant_position(const std::vector<uint8_t>& data, size_t& offset) {
    std::string mpid = extract_fixed_length_string(4, data, offset, "mpid");
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    char primaryMarketMaker = extract_field<char>(data, offset, "primaryMarketMaker");
    char marketMakerMode = extract_field<char>(data, offset, "marketMakerMode");
    char marketParticipantState = extract_field<char>(data, offset, "marketParticipantState");

    return {mpid, stock, std::string(1, primaryMarketMaker), std::string(1, marketMakerMode),
            std::string(1, marketParticipantState)};
}

std::vector<std::string> NASDAQParser::parse_mwcb_decline_level(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t level1 = extract_field<uint64_t>(data, offset, "level1");
    uint64_t level2 = extract_field<uint64_t>(data, offset, "level2");
    uint64_t level3 = extract_field<uint64_t>(data, offset, "level3");

    return {std::to_string(level1), std::to_string(level2), std::to_string(level3)};
}

std::vector<std::string> NASDAQParser::parse_mwcb_status(const std::vector<uint8_t>& data, size_t& offset) {
    char status = extract_field<char>(data, offset, "status");
    return {std::string(1, status)};
}

std::vector<std::string> NASDAQParser::parse_ipo_quoting_period_update(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint32_t ipoQuotationReleaseTime = extract_field<uint32_t>(data, offset, "ipoQuotationReleaseTime");
    uint32_t ipoPrice = extract_field<uint32_t>(data, offset, "ipoPrice");

    return {stock, std::to_string(ipoQuotationReleaseTime), std::to_string(ipoPrice)};
}

std::vector<std::string> NASDAQParser::parse_luld_auction_collar(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint32_t auctionCollarReferencePrice = extract_field<uint32_t>(data, offset, "auctionCollarReferencePrice");
    uint32_t upperAuctionCollarPrice = extract_field<uint32_t>(data, offset, "upperAuctionCollarPrice");
    uint32_t lowerAuctionCollarPrice = extract_field<uint32_t>(data, offset, "lowerAuctionCollarPrice");
    uint32_t auctionCollarExtension = extract_field<uint32_t>(data, offset, "auctionCollarExtension");

    return {stock, std::to_string(auctionCollarReferencePrice), std::to_string(upperAuctionCollarPrice),
            std::to_string(lowerAuctionCollarPrice), std::to_string(auctionCollarExtension)};
}

std::vector<std::string> NASDAQParser::parse_operational_halt(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    char haltStatus = extract_field<char>(data, offset, "haltStatus");

    return {stock, std::string(1, haltStatus)};
}

std::vector<std::string> NASDAQParser::parse_add_order(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");
    char side = extract_field<char>(data, offset, "side");
    uint32_t shares = extract_field<uint32_t>(data, offset, "shares");
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint32_t price = extract_field<uint32_t>(data, offset, "price");

    return {std::to_string(orderID), std::string(1, side), std::to_string(shares), stock, std::to_string(price)};
}

std::vector<std::string> NASDAQParser::parse_add_order_mpid(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");
    char side = extract_field<char>(data, offset, "side");
    uint32_t shares = extract_field<uint32_t>(data, offset, "shares");
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint32_t price = extract_field<uint32_t>(data, offset, "price");
    std::string attribution = extract_fixed_length_string(4, data, offset, "attribution");

    return {std::to_string(orderID), std::string(1, side), std::to_string(shares), stock, std::to_string(price),
            attribution};
}

std::vector<std::string> NASDAQParser::parse_order_executed(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");
    uint32_t executedShares = extract_field<uint32_t>(data, offset, "executedShares");
    uint64_t matchNumber = extract_field<uint64_t>(data, offset, "matchNumber");

    return {std::to_string(orderID), std::to_string(executedShares), std::to_string(matchNumber)};
}

std::vector<std::string> NASDAQParser::parse_order_executed_with_price(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");
    uint32_t executedShares = extract_field<uint32_t>(data, offset, "executedShares");
    uint64_t matchNumber = extract_field<uint64_t>(data, offset, "matchNumber");
    char printable = extract_field<char>(data, offset, "printable");
    uint32_t executionPrice = extract_field<uint32_t>(data, offset, "executionPrice");

    return {std::to_string(orderID), std::to_string(executedShares), std::to_string(matchNumber),
            std::string(1, printable), std::to_string(executionPrice)};
}

std::vector<std::string> NASDAQParser::parse_order_cancel(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");
    uint32_t canceledShares = extract_field<uint32_t>(data, offset, "canceledShares");

    return {std::to_string(orderID), std::to_string(canceledShares)};
}

std::vector<std::string> NASDAQParser::parse_order_delete(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");

    return {std::to_string(orderID)};
}

std::vector<std::string> NASDAQParser::parse_order_replace(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t originalOrderID = extract_field<uint64_t>(data, offset, "originalOrderID");
    uint64_t newOrderID = extract_field<uint64_t>(data, offset, "newOrderID");
    uint32_t shares = extract_field<uint32_t>(data, offset, "shares");
    uint32_t price = extract_field<uint32_t>(data, offset, "price");

    return {std::to_string(originalOrderID), std::to_string(newOrderID), std::to_string(shares), std::to_string(price)};
}

std::vector<std::string> NASDAQParser::parse_trade_non_cross(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t orderID = extract_field<uint64_t>(data, offset, "orderID");
    char side = extract_field<char>(data, offset, "side");
    uint32_t shares = extract_field<uint32_t>(data, offset, "shares");
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint32_t price = extract_field<uint32_t>(data, offset, "price");
    uint64_t matchNumber = extract_field<uint64_t>(data, offset, "matchNumber");

    return {std::to_string(orderID), std::string(1, side), std::to_string(shares), stock, std::to_string(price),
            std::to_string(matchNumber)};
}

std::vector<std::string> NASDAQParser::parse_trade_cross(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t matchNumber = extract_field<uint64_t>(data, offset, "matchNumber");
    uint32_t shares = extract_field<uint32_t>(data, offset, "shares");
    uint32_t price = extract_field<uint32_t>(data, offset, "price");
    std::string crossType = extract_fixed_length_string(1, data, offset, "crossType");

    return {std::to_string(matchNumber), std::to_string(shares), std::to_string(price), crossType};
}

std::vector<std::string> NASDAQParser::parse_broken_trade(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t matchNumber = extract_field<uint64_t>(data, offset, "matchNumber");

    return {std::to_string(matchNumber)};
}

std::vector<std::string> NASDAQParser::parse_net_order_imbalance_indicator(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t pairedShares = extract_field<uint64_t>(data, offset, "pairedShares");
    uint64_t imbalanceShares = extract_field<uint64_t>(data, offset, "imbalanceShares");
    char imbalanceDirection = extract_field<char>(data, offset, "imbalanceDirection");
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    uint32_t farPrice = extract_field<uint32_t>(data, offset, "farPrice");
    uint32_t nearPrice = extract_field<uint32_t>(data, offset, "nearPrice");
    uint32_t currentReferencePrice = extract_field<uint32_t>(data, offset, "currentReferencePrice");
    char crossType = extract_field<char>(data, offset, "crossType");
    char priceVariationIndicator = extract_field<char>(data, offset, "priceVariationIndicator");

    return {std::to_string(pairedShares), std::to_string(imbalanceShares), std::string(1, imbalanceDirection), stock,
            std::to_string(farPrice), std::to_string(nearPrice), std::to_string(currentReferencePrice),
            std::string(1, crossType), std::string(1, priceVariationIndicator)};
}

std::vector<std::string> NASDAQParser::parse_retail_price_improvement_indicator(const std::vector<uint8_t>& data, size_t& offset) {
    std::string stock = extract_fixed_length_string(8, data, offset, "stock");
    char interestFlag = extract_field<char>(data, offset, "interestFlag");

    return {stock, std::string(1, interestFlag)};
}



