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
    setBigEndian(true); // CBOE uses big-endian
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
        case HEARTBEAT:
            return parse_heartbeat_message(data, offset);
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

std::vector<std::string> parse_clear_quote(const std::vector<uint8_t>& data, size_t& offset) {
    return std::vector<std::string>();
}

std::vector<std::string> parse_market_status(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
std::vector<std::string> parse_adap_message(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
std::vector<std::string> parse_rpi_message(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
std::vector<std::string> parse_trade_message(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
std::vector<std::string> parse_trade_break(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
std::vector<std::string> parse_trading_status(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
std::vector<std::string> parse_heartbeat_message(const std::vector<uint8_t>& data, size_t& offset){
    return std::vector<std::string>();
}
    