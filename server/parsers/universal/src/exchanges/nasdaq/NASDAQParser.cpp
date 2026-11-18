#include "NASDAQParser.h"
#include "../../utils/Utils.h"

#include <limits>

NASDAQParser::NASDAQParser(const std::string& input_file,
    const std::string& output_file,
    bool enable_full_writer,
    const std::string& prl_output_file,
    bool enable_prl_writer,
    const std::string& trd_output_file,
    bool enable_trd_writer,
    const std::set<uint16_t>& allowed_messages,
    const std::vector<std::string>& custom_header,
    std::optional<uint64_t> session_midnight_ns)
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
    ),
    session_midnight_ns_(session_midnight_ns) {
    setBigEndian(true);
}

std::vector<std::string> NASDAQParser::parse_payload(const std::vector<uint8_t>& packet_data,
                                                     size_t packet_number,
                                                     const PcapPacketHeader& pcap_header) {
    std::vector<std::string> row;

    const size_t UDP_HEADER_SIZE = 46; 
    if (packet_data.size() < UDP_HEADER_SIZE) {
        std::cerr << "Packet too small, skipping.\n";
        return row;
    }

    size_t offset = UDP_HEADER_SIZE;
    uint8_t msgType = extract_field<uint8_t>(packet_data, offset, "msgType");

    std::cerr << "Packet #" << packet_number << ", Message Type: " << msgType << "\n";

    // Check if message type is allowed
    if (!allowed_message_ids_.empty() && allowed_message_ids_.find(msgType) == allowed_message_ids_.end()) {
        std::cerr << "Skipping message type not in allowed list: " << msgType << "\n";
        return row;
    }

    try {
        // Process message based on type
        auto parsed_row = parse_by_message_type(msgType, packet_data, offset);
        row.insert(row.end(), parsed_row.begin(), parsed_row.end());
    } catch (const std::exception& ex) {
        std::cerr << "Error parsing message type: " << msgType << ", error: " << ex.what() << "\n";
    }

    return row;
}


std::vector<std::vector<std::string>> NASDAQParser::parse_multimessage_payload(
    const std::vector<uint8_t>& packet_data,
    size_t packet_number,
    const PcapPacketHeader& pcap_header) {

    std::vector<std::vector<std::string>> rows;

    const auto payload = Utils::udp_payload(packet_data);
    if (payload.empty()) {
        return rows;
    }
    if (payload.size() < 20) {
        throw std::runtime_error("Truncated MoldUDP64 header");
    }

    auto read_u16 = [&payload](size_t offset) {
        return (uint16_t{static_cast<uint8_t>(payload[offset])} << 8) |
            static_cast<uint8_t>(payload[offset + 1]);
    };

    // Group 01 pcap_to_itch_converter.py, moldudp64_to_itch_frames().
    const size_t message_count = read_u16(18);
    if (message_count == 0 || message_count == 0xffff) {
        return rows;
    }
    uint64_t first_sequence = 0;
    for (size_t index = 10; index < 18; ++index) {
        first_sequence = (first_sequence << 8) | static_cast<uint8_t>(payload[index]);
    }
    if (first_sequence > std::numeric_limits<uint64_t>::max() - (message_count - 1)) {
        throw std::runtime_error("MoldUDP64 sequence overflow");
    }

    size_t frame_offset = 20;
    for (size_t index = 0; index < message_count; ++index) {
        if (payload.size() - frame_offset < 2) {
            logger_.warning("Truncated MoldUDP64 message length in packet " + std::to_string(packet_number));
            break;
        }
        const size_t length = read_u16(frame_offset);
        frame_offset += 2;
        if (length == 0 || length > payload.size() - frame_offset) {
            logger_.warning("Invalid or truncated MoldUDP64 message in packet " + std::to_string(packet_number));
            break;
        }
        const auto body = payload.substr(frame_offset, length);
        frame_offset += length;
        const auto message_type = static_cast<uint8_t>(body.front());
        ++message_count_[message_type];
        if (!allowed_message_ids_.empty() && !allowed_message_ids_.count(message_type)) {
            continue;
        }

        const std::vector<uint8_t> message(body.begin(), body.end());
        size_t offset = 1;
        try {
            const auto stock_locate = extract_field<uint16_t>(message, offset, "stockLocate");
            const auto tracking_number = extract_field<uint16_t>(message, offset, "trackingNumber");
            const auto timestamp = extract_field_with_length<uint64_t>(message, offset, "timestamp", 6);
            const auto fields = parse_by_message_type(message_type, message, offset);
            if (fields.empty()) {
                continue;
            }
            if (message_type == TRADE_NON_CROSS) {
                if (offset != message.size()) {
                    throw std::runtime_error("Incorrect ITCH non-cross trade length");
                }
                emit_non_cross_trade(fields, first_sequence + index, timestamp, pcap_header);
            }

            std::vector<std::string> row = {
                std::to_string(message_type),
                std::to_string(stock_locate),
                std::to_string(tracking_number),
                std::to_string(timestamp)
            };
            row.insert(row.end(), fields.begin(), fields.end());
            rows.push_back(std::move(row));
        } catch (const std::exception& ex) {
            logger_.warning("Skipping ITCH message in packet " + std::to_string(packet_number) +
                ": " + ex.what());
        }
    }

    return rows;
}

void NASDAQParser::emit_non_cross_trade(const std::vector<std::string>& trade,
    uint64_t sequence, uint64_t timestamp, const PcapPacketHeader& pcap_header) {
    if (!enable_trd_writer_ || !session_midnight_ns_) {
        return;
    }
    constexpr uint64_t day_ns = 86'400'000'000'000;
    if (timestamp >= day_ns || timestamp > std::numeric_limits<uint64_t>::max() - *session_midnight_ns_) {
        throw std::runtime_error("ITCH timestamp is outside the configured session");
    }

    // Adapt the NonCrossTradeMessage branch of Group 01's dump_trades().
    // The target handler returns order ID, side, shares, stock, price, and match number.
    const auto shares = static_cast<uint32_t>(std::stoul(trade[2]));
    const auto& padded_stock = trade[3];
    const auto last_character = padded_stock.find_last_not_of(' ');
    if (last_character == std::string::npos || !shares ||
        padded_stock.find_first_of(",\"\r\n") != std::string::npos ||
        padded_stock.find('\0') != std::string::npos) {
        throw std::runtime_error("Invalid ITCH trade symbol or size");
    }
    const auto source_time = std::to_string(*session_midnight_ns_ + timestamp);
    add_to_trd(std::to_string(capture_time_ns(pcap_header)), source_time, sequence,
        source_time, "T", padded_stock.substr(0, last_character + 1), shares,
        std::stoul(trade[4]) / 10'000.0, std::stoull(trade[5]), "REGULAR");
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



