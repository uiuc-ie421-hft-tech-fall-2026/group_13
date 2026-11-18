#include "CMEParser.h"
#include "../../utils/Utils.h"
#include "../../../../CME/CME_parser_with_headers/mktdata/MDIncrementalRefreshBook46.h"

CMEParser::CMEParser(
    const std::string& input_file,
    const std::string& output_file,
    bool enable_full_writer,
    const std::string& prl_output_file,
    bool enable_prl_writer,
    const std::string& trd_output_file,
    bool enable_trd_writer,
    const std::set<uint16_t>& allowed_messages,
    const std::vector<std::string>& custom_header,
    std::map<int32_t, std::string> symbols)
    : ParserBase(input_file,
    output_file,
    enable_full_writer,
    prl_output_file,
    enable_prl_writer,
    trd_output_file,
    enable_trd_writer,
    allowed_messages,
        custom_header),
    symbols_(std::move(symbols)) {
    for (const auto& [id, symbol] : symbols_) {
        if (symbol.empty() || symbol.find_first_of(",\"\r\n") != std::string::npos ||
            symbol.find('\0') != std::string::npos) {
            throw std::invalid_argument("Invalid CME symbol for security ID " + std::to_string(id));
        }
    }
}

std::vector<std::string> CMEParser::parse_payload(const std::vector<uint8_t>& packet_data,
    size_t packet_number, const PcapPacketHeader& pcap_header) {
    auto rows = parse_multimessage_payload(packet_data, packet_number, pcap_header);
    return rows.empty() ? std::vector<std::string>{} : std::move(rows.front());
}

std::vector<std::vector<std::string>> CMEParser::parse_multimessage_payload(
    const std::vector<uint8_t>& packet_data, size_t packet_number,
    const PcapPacketHeader& pcap_header) {
    const auto payload = Utils::udp_payload(packet_data);
    if (payload.empty()) {
        return {};
    }

    constexpr size_t technical_header_size = 12;
    constexpr size_t size_prefix = 2;
    constexpr size_t sbe_header_size = mktdata::MessageHeader::encodedLength();
    if (payload.size() < technical_header_size) {
        throw std::runtime_error("Truncated CME technical header");
    }

    const auto little_endian = [&payload](size_t offset, size_t width) {
        uint64_t value = 0;
        for (size_t byte = 0; byte < width; ++byte) {
            value |= uint64_t{static_cast<uint8_t>(payload[offset + byte])} << (8 * byte);
        }
        return value;
    };
    const TechnicalHeader packet{static_cast<uint32_t>(little_endian(0, 4)), little_endian(4, 8)};
    std::vector<std::vector<std::string>> rows;

    // Group 01 streamParse.cpp and cme_parser.cpp use a size prefix followed by the SBE header.
    for (size_t offset = technical_header_size; offset < payload.size();) {
        const size_t remaining = payload.size() - offset;
        if (remaining < size_prefix) {
            throw std::runtime_error("Truncated CME message length");
        }
        const auto size = static_cast<uint16_t>(little_endian(offset, size_prefix));
        if (size < size_prefix + sbe_header_size || size > remaining) {
            throw std::runtime_error("Invalid or truncated CME message length");
        }

        const auto body = payload.substr(offset + size_prefix, size - size_prefix);
        offset += size;
        std::vector<uint8_t> message(body.begin(), body.end());
        auto* buffer = reinterpret_cast<char*>(message.data());
        mktdata::MessageHeader sbe_header(buffer, 0, message.size(), 0);
        const CMEMessageHeader header{size, sbe_header.blockLength(), sbe_header.templateId(),
            sbe_header.schemaId(), sbe_header.version()};

        ++message_count_[header.templateID];
        if (!allowed_message_ids_.empty() && !allowed_message_ids_.count(header.templateID)) {
            continue;
        }
        if (header.templateID != 46 && header.templateID != 50 && header.templateID != 55) {
            logger_.warning("Unsupported CME template " + std::to_string(header.templateID));
            continue;
        }

        try {
            if (header.blockLength > message.size() - sbe_header_size) {
                throw std::runtime_error("Truncated CME fixed block");
            }
            std::vector<std::string> row = {
                std::to_string(packet.msgSeqNum), std::to_string(packet.sendingTime),
                std::to_string(header.msgSize), std::to_string(header.blockLength),
                std::to_string(header.templateID), std::to_string(header.schemaID),
                std::to_string(header.version)
            };

            if (header.templateID == 46) {
                emit_template_46(message, header, packet, pcap_header);
            } else {
                size_t body_offset = sbe_header_size;
                const auto fields = parse_by_template_id(header.templateID, message, body_offset);
                row.insert(row.end(), fields.begin(), fields.end());
            }
            rows.push_back(std::move(row));
        } catch (const std::exception& error) {
            logger_.warning("Skipping CME template " + std::to_string(header.templateID) +
                " in packet " + std::to_string(packet_number) + ": " + error.what());
        }
    }
    return rows;
}

void CMEParser::emit_template_46(std::vector<uint8_t>& message, const CMEMessageHeader& header,
    const TechnicalHeader& packet, const PcapPacketHeader& capture) {
    using Book = mktdata::MDIncrementalRefreshBook46;
    using EntryType = mktdata::MDEntryTypeBook;
    using UpdateAction = mktdata::MDUpdateAction;
    constexpr auto body_offset = mktdata::MessageHeader::encodedLength();
    if (header.schemaID != Book::sbeSchemaId() || (header.version != 12 && header.version != 13)) {
        throw std::runtime_error("Unsupported template-46 schema or version");
    }
    if (header.blockLength < Book::sbeBlockLength()) {
        throw std::runtime_error("Invalid template-46 fixed block length");
    }
    if (message.size() - body_offset - header.blockLength < Book::NoMDEntries::sbeHeaderSize()) {
        throw std::runtime_error("Truncated CME price-level group header");
    }

    // Adapt the repeating-group traversal in Group 01's streamParse.cpp::template46.
    Book book;
    book.wrapForDecode(reinterpret_cast<char*>(message.data()), body_offset,
        header.blockLength, header.version, message.size());
    auto& entries = book.noMDEntries();
    const auto entry_block_length = entries.sbeActingBlockLength();
    if ((entries.count() && entry_block_length < Book::NoMDEntries::sbeBlockLength()) ||
        entries.count() * entry_block_length > message.size() - book.sbePosition()) {
        throw std::runtime_error("Invalid or truncated CME price-level entries");
    }

    // Check the following group's length before emitting any rows from this message.
    const auto entries_start = book.sbePosition();
    book.sbePosition(entries_start + entries.count() * entry_block_length);
    if (message.size() - book.sbePosition() < Book::NoOrderIDEntries::sbeHeaderSize()) {
        throw std::runtime_error("Truncated CME order-ID group header");
    }
    auto& orders = book.noOrderIDEntries();
    const auto order_block_length = orders.sbeActingBlockLength();
    if ((orders.count() && order_block_length < Book::NoOrderIDEntries::sbeBlockLength()) ||
        orders.count() * order_block_length > message.size() - book.sbePosition()) {
        throw std::runtime_error("Invalid or truncated CME order-ID entries");
    }
    book.sbePosition(entries_start);

    if (!enable_prl_writer_ || symbols_.empty()) {
        return;
    }
    const auto collection_time = std::to_string(capture_time_ns(capture));
    const auto send_time = std::to_string(packet.sendingTime);
    const auto source_time = std::to_string(book.transactTime());
    while (entries.hasNext()) {
        entries.next();
        const auto symbol = symbols_.find(entries.securityID());
        if (symbol == symbols_.end()) {
            continue;
        }

        const auto type = entries.mDEntryTypeRaw();
        const bool implied = type == EntryType::ImpliedBid || type == EntryType::ImpliedOffer;
        if (type != EntryType::Bid && type != EntryType::Offer && !implied) {
            continue;
        }
        const bool ask = type == EntryType::Offer || type == EntryType::ImpliedOffer;
        const auto action = entries.mDUpdateAction();
        if (action != UpdateAction::New && action != UpdateAction::Change && action != UpdateAction::Delete) {
            logger_.warning("Unsupported CME template-46 price-level update action");
            continue;
        }

        const auto mantissa = entries.mDEntryPx().mantissa();
        const bool deleted = action == UpdateAction::Delete;
        const auto size = deleted ? 0 : entries.mDEntrySize();
        if (size < 0 || mantissa == mktdata::PRICENULL9::mantissaNullValue()) {
            logger_.warning("Invalid CME template-46 price or size");
            continue;
        }
        add_to_prl(collection_time, send_time, packet.msgSeqNum, source_time, "PRL",
            symbol->second, mantissa * 1e-9, static_cast<uint32_t>(size),
            deleted ? "Z" : "R", implied, ask, 9);
    }
}

std::vector<std::string> CMEParser::parse_by_template_id(uint16_t templateID, const std::vector<uint8_t>& data, size_t& offset) {
    switch (templateID) {
        case 50:
            return parse_template_50(data, offset);
        case 55:
            return parse_template_55(data, offset);
        default:
            return {}; // Unknown template ID
    }
}

std::vector<std::string> CMEParser::parse_template_50(const std::vector<uint8_t>& data, size_t& offset) {
    uint64_t transactTime = extract_field<uint64_t>(data, offset, "transactTime");
    uint8_t matchEventIndicator = extract_field<uint8_t>(data, offset, "matchEventIndicator");

    return {
        std::to_string(transactTime),
        std::to_string(matchEventIndicator)
    };
}

std::vector<std::string> CMEParser::parse_template_55(const std::vector<uint8_t>& data, size_t& offset) {

    struct SBE_O_55 {
            uint8_t matchEventIndicator;    // Offset 0: Bitmap field reflecting updates for a Globex event.
            uint32_t totNumReports;         // Offset 1: Total instruments in Replay loop.
            int8_t securityUpdateAction;    // Offset 5: Last Security update action ('A', 'D', 'M').
            uint64_t lastUpdateTime;        // Offset 6: Timestamp of last addition/modification/deletion.
            int8_t mDSecurityTradingStatus; // Offset 14: Current state of the instrument.
            int16_t appID;                 // Offset 15: Channel ID from configuration file.
            uint8_t marketSegmentID;        // Offset 17: Market segment identifier.
            uint8_t underlyingProduct;      // Offset 18: Product complex identifier.

            // Fixed-length strings for alphanumeric fields
            string securityExchange;       // Offset 19: Exchange identifier (e.g., "XCME").
            string securityGroup;          // Offset 23: Security group code.
            string asset;                  // Offset 29: Underlying asset code.
            string symbol;                // Offset 35: Instrument name or symbol.

            int32_t securityID;             // Offset 55: Unique instrument ID.
            int8_t securityIDSource;          // Offset 59: Source of security ID (always '8').
            string securityType;           // Offset 60: Security type (e.g., "FUT").
            string cFICode;                // Offset 66: ISO categorization code.
            int8_t putOrCall;               // Offset 72: Option type (0=Put, 1=Call).
            string maturityMonthYear;      // Offset 73: Contract maturity date (YYYYMM format).
            string currency;               // Offset 78: ISO currency code.

            int64_t strikePrice;            // Offset 80: Strike price (null for non-options).
            string strikeCurrency;         // Offset 88: Currency of strike price.
            string settlCurrency;          // Offset 91: Settlement currency.
            int64_t minCabPrice;            // Offset 94: Minimum cabinet price.

            char matchAlgorithm;            // Offset 102: Matching algorithm ('F', 'K', etc.).
            uint32_t minTradeVol;           // Offset 103: Minimum trade volume.
            uint32_t maxTradeVol;           // Offset 107: Maximum trade volume.

            int64_t minPriceIncrement;      // Offset 111: Minimum price tick.
            int64_t minPriceIncrementAmount;// Offset 119: Monetary value of price tick.
            float displayFactor;            // Offset 127: Multiplier for converting price.

            int8_t tickRule;                // Offset 135: Tick table reference.
            uint8_t mainFraction;           // Offset 136: Main price fraction denominator.
            uint8_t subFraction;            // Offset 137: Sub price fraction denominator.
            uint8_t priceDisplayFormat;     // Offset 138: Number of decimals in display price.

            string unitOfMeasure;         // Offset 139: Unit of measure (e.g., megawatts).
            float unitOfMeasureQty;         // Offset 169: Contract size per unit.
            int64_t tradingReferencePrice;  // Offset 177: Reference price (settlement price).

            uint8_t settlPriceType;         // Offset 185: Settlement price type (bitmap).
            int32_t clearedVolume;          // Offset 186: Cleared volume from prior session.
            int32_t openInterestQty;        // Offset 190: Open interest from prior session.

            int64_t lowLimitPrice;          // Offset 194: Lowest allowable price for the day.
            int64_t highLimitPrice;         // Offset 202: Highest allowable price for the day.

            uint8_t userDefinedInstrument;     // Offset 210: User-defined instrument flag ('Y' or 'N').
            uint16_t tradingReferenceDate;  // Offset 211: Session date for settlement price.

            uint64_t instrumentGUID;
    };

    SBE_O_55 sbe_55;

     // Extract fields
        sbe_55.matchEventIndicator = extract_field<uint8_t>(data, offset,"matchEventIndicator");
        sbe_55.totNumReports = extract_field<uint32_t>(data, offset,"totNumReports");
        if (sbe_55.totNumReports == 0xFFFFFFFF) {
            sbe_55.totNumReports = 0; // Handle null value
        }

        sbe_55.securityUpdateAction = extract_field<int8_t>(data, offset,"securityUpdateAction");
        std::string securityUpdateActionStr(1, static_cast<char>(sbe_55.securityUpdateAction));
        if (sbe_55.securityUpdateAction != 'A' && sbe_55.securityUpdateAction != 'D' && sbe_55.securityUpdateAction != 'M') {
            std::cerr << "\n[WARN] Invalid securityUpdateAction: " << static_cast<int>(sbe_55.securityUpdateAction) << std::endl;
        }

        sbe_55.lastUpdateTime = extract_field<uint64_t>(data, offset,"lastUpdateTime");
        // if (sbe_55.lastUpdateTime > 1e18) { // Check for implausible timestamp
        //     std::cerr << "\n[WARN] Invalid lastUpdateTime: " << sbe_55.lastUpdateTime << std::endl;
        //     sbe_55.lastUpdateTime = 0;
        // }

        sbe_55.mDSecurityTradingStatus = extract_field<int8_t>(data, offset,"mDSecurityTradingStatus");
        // if (sbe_55.mDSecurityTradingStatus < 0 || sbe_55.mDSecurityTradingStatus > 103) {
        //     std::cerr << "\n[WARN] Invalid mDSecurityTradingStatus: " << static_cast<int>(sbe_55.mDSecurityTradingStatus) << std::endl;
        // }

        sbe_55.appID = extract_field<int16_t>(data, offset,"appID");
        sbe_55.marketSegmentID = extract_field<uint8_t>(data, offset,"marketSegmentID");
        sbe_55.underlyingProduct = extract_field<uint8_t>(data, offset,"underlyingProduct");
        if (sbe_55.underlyingProduct > 17) {
            std::cerr << "\n[WARN] Invalid underlyingProduct: " << static_cast<int>(sbe_55.underlyingProduct) << std::endl;
        }

        sbe_55.securityExchange = extract_fixed_length_string(4, data, offset,"securityExchange");
        sbe_55.securityGroup = extract_fixed_length_string(6, data, offset,"securityGroup");
        sbe_55.asset = extract_fixed_length_string(6, data, offset,"asset");
        sbe_55.symbol = extract_fixed_length_string(19, data, offset,"symbol");

        sbe_55.securityID = extract_field<int32_t>(data, offset,"securityID");
        sbe_55.securityIDSource = extract_field<int8_t>(data, offset,"securityIDSource");
        // if (sbe_55.securityIDSource != '8') { // '8' is the expected value for CME
        //     std::cerr << "\n[WARN] Invalid securityIDSource: " << static_cast<int>(sbe_55.securityIDSource) << std::endl;
        //     logger_.log(Logger::WARNING,"Invalid securityIDSource: " + static_cast<int>(sbe_55.securityIDSource));
        // }

        sbe_55.securityType = extract_fixed_length_string(6, data, offset,"securityType");
        sbe_55.cFICode = extract_fixed_length_string(6, data, offset,"cFICode");

        sbe_55.putOrCall = extract_field<int8_t>(data, offset,"putOrCall");
        if (sbe_55.putOrCall != 0 && sbe_55.putOrCall != 1) {
            std::cerr << "\n[WARN] Invalid putOrCall: " << static_cast<int>(sbe_55.putOrCall) << std::endl;
        }

        sbe_55.maturityMonthYear = extract_fixed_length_string(5, data, offset,"maturityMonthYear");
        // if (sbe_55.maturityMonthYear.length() < 4 || !std::isdigit(sbe_55.maturityMonthYear[0])) {
        //     std::cerr << "\n[WARN] Invalid maturityMonthYear: " << sbe_55.maturityMonthYear << std::endl;
        // }

        sbe_55.currency = extract_fixed_length_string(3, data, offset,"currency");

        sbe_55.strikePrice = extract_field<int64_t>(data, offset,"strikePrice");
        if (sbe_55.strikePrice == 0x7FFFFFFFFFFFFFFF) {
            sbe_55.strikePrice = 0; // Handle null value
        }
        sbe_55.strikeCurrency = extract_fixed_length_string(3, data, offset,"strikeCurrency");
        sbe_55.settlCurrency = extract_fixed_length_string(3, data, offset,"settlCurrency");

        sbe_55.minCabPrice = extract_field<int64_t>(data, offset,"minCabPrice");
        if (sbe_55.minCabPrice == 0x7FFFFFFFFFFFFFFF) {
            sbe_55.minCabPrice = 0; // Handle null value
        }

        sbe_55.matchAlgorithm = extract_field<char>(data, offset,"matchAlgorithm");
        sbe_55.minTradeVol = extract_field<uint32_t>(data, offset,"minTradeVol");
        sbe_55.maxTradeVol = extract_field<uint32_t>(data, offset,"maxTradeVol");
        sbe_55.minPriceIncrement = extract_field<int64_t>(data, offset,"minPriceIncrement"); // PRICENULL9
        sbe_55.minPriceIncrementAmount = extract_field<int64_t>(data, offset,"minPriceIncrementAmount"); // PRICENULL9
        sbe_55.displayFactor = extract_field<float>(data, offset,"displayFactor"); // Decimal9
        sbe_55.tickRule = extract_field<int8_t>(data, offset,"tickRule"); // Int8NULL
        sbe_55.mainFraction = extract_field<uint8_t>(data, offset,"mainFraction"); // uInt8NULL
        sbe_55.subFraction = extract_field<uint8_t>(data, offset,"subFraction"); // uInt8NULL
        sbe_55.priceDisplayFormat = extract_field<uint8_t>(data, offset,"priceDisplayFormat"); // uInt8NULL
        sbe_55.unitOfMeasure = extract_fixed_length_string(30, data, offset,"unitOfMeasure"); // String (max 30 bytes)
        sbe_55.unitOfMeasureQty = extract_field<float>(data, offset,"unitOfMeasureQty"); // Decimal9NULL
        sbe_55.tradingReferencePrice = extract_field<int64_t>(data, offset,"tradingReferencePrice"); // PRICENULL9
        sbe_55.settlPriceType = extract_field<uint8_t>(data, offset,"settlPriceType"); // MultipleCharValue
        sbe_55.clearedVolume = extract_field<int32_t>(data, offset,"clearedVolume"); // Int32NULL
        sbe_55.openInterestQty = extract_field<int32_t>(data, offset,"openInterestQty"); // Int32NULL
        sbe_55.lowLimitPrice = extract_field<int64_t>(data, offset,"lowLimitPrice"); // PRICENULL9
        sbe_55.highLimitPrice = extract_field<int64_t>(data, offset,"highLimitPrice"); // PRICENULL9
        sbe_55.userDefinedInstrument = extract_field<uint8_t>(data, offset,"userDefinedInstrument"); // char (Y/N)
        sbe_55.tradingReferenceDate = extract_field<uint16_t>(data, offset,"tradingReferenceDate"); // LocalMktDate
        sbe_55.instrumentGUID = extract_field<uint64_t>(data, offset,"instrumentGUID");

    return {
        std::to_string(sbe_55.matchEventIndicator),
        std::to_string(sbe_55.totNumReports),
        std::to_string(sbe_55.securityUpdateAction),
        std::to_string(sbe_55.lastUpdateTime)
    };
}
