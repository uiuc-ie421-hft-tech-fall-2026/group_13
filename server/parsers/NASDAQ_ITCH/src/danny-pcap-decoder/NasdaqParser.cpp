#include "NasdaqParser.hpp"
#include "itch_common.hpp" 
#include <vector>
#include <string>
#include <iostream> 

NasdaqParser::NasdaqParser(const std::string& pcapFile, size_t bufferSize)
    : reader_(pcapFile.c_str(), bufferSize)
{
    std::cout << "[NasdaqParser] Initialized with PCAP file: " << pcapFile << " and buffer size: " << bufferSize << " bytes.\n";
}

std::vector<std::string> NasdaqParser::parse_next_message()
{
    const char* msgPtr = reader_.nextMessage();
    if (!msgPtr) {
        return {};
    }

    char msgType = ITCH::Parser::getDataMessageType(msgPtr);
    std::cout << "[NasdaqParser] Detected message type: '" << msgType << "'\n";

    std::vector<std::string> row;

    switch (msgType)
    {
    // 1) System Event (S)
    case 'S':
    {
        auto m = ITCH::Parser::createSystemEventMessage(msgPtr);
        row.push_back(std::string(1, m.messageType));   // "S"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(1, m.eventCode));
        std::cout << "[NasdaqParser] Parsed SystemEventMessage.\n";
        break;
    }
    // 2) Stock Directory (R)
    case 'R':
    {
        auto m = ITCH::Parser::createStockDirectoryMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "R"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::to_string(m.marketCategory));
        row.push_back(std::to_string(m.financialStatusIndicator));
        row.push_back(std::to_string(m.roundLotSize));
        row.push_back(std::to_string(m.roundLotsOnly));
        std::cout << "[NasdaqParser] Parsed StockDirectoryMessage.\n";
        break;
    }
    // 3) Stock Trading Action (H)
    case 'H':
    {
        auto m = ITCH::Parser::createStockTradingActionMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "H"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::string(1, m.tradingState));
        row.push_back(std::string(1, m.reserved));
        row.push_back(std::string(m.reason, 4));
        std::cout << "[NasdaqParser] Parsed StockTradingActionMessage.\n";
        break;
    }
    // 4) Reg SHO Restriction (Y)
    case 'Y':
    {
        auto m = ITCH::Parser::createRegSHORestrictionMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "Y"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::to_string(m.regSHOAction));
        std::cout << "[NasdaqParser] Parsed RegSHORestrictionMessage.\n";
        break;
    }
    // 5) Market Participant Position (L)
    case 'L':
    {
        auto m = ITCH::Parser::createMarketParticipantPositionMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "L"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.mpid, 4));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::string(1, m.primaryMarketMaker));
        row.push_back(std::string(1, m.marketMakerMode));
        row.push_back(std::string(1, m.marketParticipantState));
        std::cout << "[NasdaqParser] Parsed MarketParticipantPositionMessage.\n";
        break;
    }
    // 6) MWCB Decline Level (V)
    case 'V':
    {
        auto m = ITCH::Parser::createMWCBDeclineLevelMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "V"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.level1));
        row.push_back(std::to_string(m.level2));
        row.push_back(std::to_string(m.level3));
        std::cout << "[NasdaqParser] Parsed MWCBDeclineLevelMessage.\n";
        break;
    }
    // 7) MWCB Status (W)
    case 'W':
    {
        auto m = ITCH::Parser::createMWCBStatusMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "W"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(1, m.breachedLevel));
        std::cout << "[NasdaqParser] Parsed MWCBStatusMessage.\n";
        break;
    }
    // 8) IPO Quoting Period Update (K)
    case 'K':
    {
        auto m = ITCH::Parser::createIPOQuotingPeriodUpdateMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "K"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::to_string(m.ipoQuotationReleaseTime));
        row.push_back(std::to_string(m.ipoPrice));
        row.push_back(std::to_string(m.ipoVolume));
        row.push_back(std::string(1, m.priceType));
        std::cout << "[NasdaqParser] Parsed IPOQuotingPeriodUpdateMessage.\n";
        break;
    }
    // 9) LULD Auction Collar (J)
    case 'J':
    {
        auto m = ITCH::Parser::createLULDAuctionCollarMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "J"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::to_string(m.auctionCollarReferencePrice));
        row.push_back(std::to_string(m.upperAuctionCollarPrice));
        row.push_back(std::to_string(m.lowerAuctionCollarPrice));
        row.push_back(std::to_string(m.auctionCollarExtension));
        std::cout << "[NasdaqParser] Parsed LULDAuctionCollarMessage.\n";
        break;
    }
    // 10) Operational Halt (h)
    case 'h':
    {
        auto m = ITCH::Parser::createOperationalHaltMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // 'h'
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::string(1, m.marketCode));
        std::cout << "[NasdaqParser] Parsed OperationalHaltMessage.\n";
        break;
    }
    // 11) Add Order (A)
    case 'A':
    {
        auto m = ITCH::Parser::createAddOrderMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "A"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        row.push_back(std::string(1, m.buySellIndicator));
        row.push_back(std::to_string(m.shares));
        row.push_back(std::to_string(m.price));
        std::cout << "[NasdaqParser] Parsed AddOrderMessage.\n";
        break;
    }
    // 12) Add Order MPID (F)
    case 'F':
    {
        auto m = ITCH::Parser::createAddOrderMPIDAttributionMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "F"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        row.push_back(std::string(1, m.buySellIndicator));
        row.push_back(std::to_string(m.shares));
        row.push_back(std::to_string(m.price));
        row.push_back(std::string(m.attribution, 4));
        std::cout << "[NasdaqParser] Parsed AddOrderMPIDAttributionMessage.\n";
        break;
    }
    // 13) Order Executed (E)
    case 'E':
    {
        auto m = ITCH::Parser::createOrderExecutedMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "E"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        row.push_back(std::to_string(m.executedShares));
        row.push_back(std::to_string(m.matchNumber));
        std::cout << "[NasdaqParser] Parsed OrderExecutedMessage.\n";
        break;
    }
    // 14) Order Executed with Price (C)
    case 'C':
    {
        auto m = ITCH::Parser::createOrderExecutedWithPriceMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "C"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        row.push_back(std::to_string(m.executedShares));
        row.push_back(std::to_string(m.matchNumber));
        row.push_back(std::string(1, m.printable));
        row.push_back(std::to_string(m.executionPrice));
        std::cout << "[NasdaqParser] Parsed OrderExecutedWithPriceMessage.\n";
        break;
    }
    // 15) Order Cancel (X)
    case 'X':
    {
        auto m = ITCH::Parser::createOrderCancelMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "X"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        row.push_back(std::to_string(m.cancelledShares));
        std::cout << "[NasdaqParser] Parsed OrderCancelMessage.\n";
        break;
    }
    // 16) Order Delete (D)
    case 'D':
    {
        auto m = ITCH::Parser::createOrderDeleteMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "D"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        std::cout << "[NasdaqParser] Parsed OrderDeleteMessage.\n";
        break;
    }
    // 17) Order Replace (U)
    case 'U':
    {
        auto m = ITCH::Parser::createOrderReplaceMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "U"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.originalOrderReferenceNumber));
        row.push_back(std::to_string(m.newOrderReferenceNumber));
        row.push_back(std::to_string(m.shares));
        row.push_back(std::to_string(m.price));
        std::cout << "[NasdaqParser] Parsed OrderReplaceMessage.\n";
        break;
    }
    // 18) Trade (Non-Cross) (P)
    case 'P':
    {
        auto m = ITCH::Parser::createTradeMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "P"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.orderReferenceNumber));
        row.push_back(std::string(1, m.buySellIndicator));
        row.push_back(std::to_string(m.shares));
        row.push_back(std::to_string(m.price));
        row.push_back(std::to_string(m.matchNumber));
        std::cout << "[NasdaqParser] Parsed TradeMessage.\n";
        break;
    }
    // 19) Cross Trade (Q)
    case 'Q':
    {
        auto m = ITCH::Parser::createCrossTradeMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "Q"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.shares));
        row.push_back(std::to_string(m.matchNumber));
        row.push_back(std::to_string(m.crossPrice));
        row.push_back(std::string(1, m.crossType));
        std::cout << "[NasdaqParser] Parsed CrossTradeMessage.\n";
        break;
    }
    // 20) Broken Trade (B)
    case 'B':
    {
        auto m = ITCH::Parser::createBrokenTradeMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "B"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.matchNumber));
        std::cout << "[NasdaqParser] Parsed BrokenTradeMessage.\n";
        break;
    }
    // 21) Net Order Imbalance Indicator (I)
    case 'I':
    {
        auto m = ITCH::Parser::createNOIIMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "I"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::to_string(m.pairedShares));
        row.push_back(std::to_string(m.imbalanceShares));
        row.push_back(std::string(1, m.imbalanceDirection));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::to_string(m.farPrice));
        row.push_back(std::to_string(m.nearPrice));
        row.push_back(std::to_string(m.currentReferencePrice));
        row.push_back(std::string(1, m.crossType));
        row.push_back(std::string(1, m.priceVariationIndicator));
        std::cout << "[NasdaqParser] Parsed NOIIMessage.\n";
        break;
    }
    // 22) Retail Price Improvement Indicator (O)
    case 'O':
    {
        auto m = ITCH::Parser::createRetailPriceImprovementMessage(msgPtr);
        row.push_back(std::string(1, m.messageType)); // "O"
        row.push_back(std::to_string(m.stockLocate));
        row.push_back(std::to_string(m.timestamp));
        row.push_back(std::string(m.stock, 8));
        row.push_back(std::string(1, m.interestFlag));
        std::cout << "[NasdaqParser] Parsed RetailPriceImprovementMessage.\n";
        break;
    }

    default:
        std::cerr << "[NasdaqParser] [Warning] Unrecognized message type: '" << msgType << "'. Skipping.\n";
        break;
    }

    return row;
}

std::vector<std::vector<std::string>> NasdaqParser::parse_all_messages()
{
    std::vector<std::vector<std::string>> allRows;
    size_t messageCount = 0;

    while (true) {
        auto row = parse_next_message();
        if (row.empty()) {
            break;
        }
        allRows.push_back(row);
        messageCount++;

        if (messageCount % 1000 == 0) {
            std::cout << "[NasdaqParser] Parsed " << messageCount << " messages so far...\n";
        }
    }

    std::cout << "[NasdaqParser] Finished parsing. Total messages parsed: " << messageCount << "\n";
    return allRows;
}
