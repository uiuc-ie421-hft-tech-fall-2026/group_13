#include "itch_common.hpp"

namespace ITCH
{
    MessageType_t Parser::getDataMessageType(char const * data)
    {
        return data[2];
    }

    Timestamp_t Parser::getDataTimestamp(char const * data)
    {
        const uint64_t raw = be64toh(*(uint64_t*)(data + 5));
        return (raw >> 16);
    }

   // 1) SystemEvent
    SystemEventMessage Parser::createSystemEventMessage(const char* data)
    {
        data += 2; 
        SystemEventMessage msg;
        msg.messageType = data[0];  // 'S'
        msg.stockLocate = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp   = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.eventCode   = data[13];
        return msg;
    }

    // 2) StockDirectory (R)
    StockDirectoryMessage Parser::createStockDirectoryMessage(const char* data)
    {
        data += 2;
        StockDirectoryMessage msg;
        msg.messageType                = data[0];  // 'R'
        msg.stockLocate                = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp                  = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.marketCategory             = *(uint8_t*)(data + 19);
        msg.financialStatusIndicator   = *(uint8_t*)(data + 20);
        msg.roundLotSize               = be32toh(*(uint32_t*)(data + 21));
        msg.roundLotsOnly              = *(uint8_t*)(data + 25);
        return msg;
    }

    // 3) StockTradingAction (H)
    StockTradingActionMessage Parser::createStockTradingActionMessage(const char* data)
    {
        data += 2;
        StockTradingActionMessage msg;
        msg.messageType     = data[0];  // 'H'
        msg.stockLocate     = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp       = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.tradingState    = data[19];
        msg.reserved        = data[20];
        std::memcpy(msg.reason, data + 21, 4);
        return msg;
    }

    // 4) RegSHORestriction (Y)
    RegSHORestrictionMessage Parser::createRegSHORestrictionMessage(const char* data)
    {
        data += 2;
        RegSHORestrictionMessage msg;
        msg.messageType  = data[0];  // 'Y'
        msg.stockLocate  = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp    = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.regSHOAction = *(uint8_t*)(data + 19);
        return msg;
    }

    // 5) MarketParticipantPosition (L)
    MarketParticipantPositionMessage Parser::createMarketParticipantPositionMessage(const char* data)
    {
        data += 2;
        MarketParticipantPositionMessage msg;
        msg.messageType             = data[0]; // 'L'
        msg.stockLocate             = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp               = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.mpid, data + 11, 4);
        std::memcpy(msg.stock, data + 15, 8);
        msg.primaryMarketMaker      = data[23];
        msg.marketMakerMode         = data[24];
        msg.marketParticipantState  = data[25];
        return msg;
    }

    // 6) MWCBDeclineLevel (V)
    MWCBDeclineLevelMessage Parser::createMWCBDeclineLevelMessage(const char* data)
    {
        data += 2;
        MWCBDeclineLevelMessage msg;
        msg.messageType = data[0]; // 'V'
        msg.stockLocate = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp   = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.level1      = be64toh(*(uint64_t*)(data + 11));
        msg.level2      = be64toh(*(uint64_t*)(data + 19));
        msg.level3      = be64toh(*(uint64_t*)(data + 27));
        return msg;
    }

    // 7) MWCBStatus (W)
    MWCBStatusMessage Parser::createMWCBStatusMessage(const char* data)
    {
        data += 2;
        MWCBStatusMessage msg;
        msg.messageType   = data[0]; // 'W'
        msg.stockLocate   = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp     = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.breachedLevel = data[13];
        return msg;
    }

    // 8) IPOQuotingPeriodUpdate (K)
    IPOQuotingPeriodUpdateMessage Parser::createIPOQuotingPeriodUpdateMessage(const char* data)
    {
        data += 2;
        IPOQuotingPeriodUpdateMessage msg;
        msg.messageType          = data[0]; // 'K'
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.ipoQuotationReleaseTime = be32toh(*(uint32_t*)(data + 19));
        msg.ipoPrice               = be32toh(*(uint32_t*)(data + 23));
        msg.ipoVolume              = be32toh(*(uint32_t*)(data + 27)); 
        msg.priceType              = data[31]; 
        return msg;
    }

    // 9) LULDAuctionCollar (J)
    LULDAuctionCollarMessage Parser::createLULDAuctionCollarMessage(const char* data)
    {
        data += 2;
        LULDAuctionCollarMessage msg;
        msg.messageType                = data[0];  // 'J'
        msg.stockLocate                = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp                  = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.auctionCollarReferencePrice = be32toh(*(uint32_t*)(data + 19));
        msg.upperAuctionCollarPrice     = be32toh(*(uint32_t*)(data + 23));
        msg.lowerAuctionCollarPrice     = be32toh(*(uint32_t*)(data + 27));
        msg.auctionCollarExtension      = be32toh(*(uint32_t*)(data + 31));
        return msg;
    }

    // 10) OperationalHalt (h)
    OperationalHaltMessage Parser::createOperationalHaltMessage(const char* data)
    {
        data += 2;
        OperationalHaltMessage msg;
        msg.messageType = data[0]; // 'h'
        msg.stockLocate = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp   = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.marketCode  = data[19];
        return msg;
    }

    // 11) AddOrder (A)
    AddOrderMessage Parser::createAddOrderMessage(const char* data)
    {
        data += 2;
        AddOrderMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.buySellIndicator     = data[19];
        msg.shares               = be32toh(*(uint32_t*)(data + 20));
        msg.price                = be32toh(*(uint32_t*)(data + 32));
        return msg;
    }

    // 12) AddOrderMPIDAttribution (F)
    AddOrderMPIDAttributionMessage Parser::createAddOrderMPIDAttributionMessage(const char* data)
    {
        data += 2;
        AddOrderMPIDAttributionMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.buySellIndicator     = data[19];
        msg.shares               = be32toh(*(uint32_t*)(data + 20));
        msg.price                = be32toh(*(uint32_t*)(data + 32));
        std::memcpy(msg.attribution, data + 36, 4);
        return msg;
    }

    // 13) OrderExecuted (E)
    OrderExecutedMessage Parser::createOrderExecutedMessage(const char* data)
    {
        data += 2;
        OrderExecutedMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.executedShares       = be32toh(*(uint32_t*)(data + 19));
        msg.matchNumber          = be64toh(*(uint64_t*)(data + 23));
        return msg;
    }

    // 14) OrderExecutedWithPrice (C)
    OrderExecutedWithPriceMessage Parser::createOrderExecutedWithPriceMessage(const char* data)
    {
        data += 2;
        OrderExecutedWithPriceMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.executedShares       = be32toh(*(uint32_t*)(data + 19));
        msg.matchNumber          = be64toh(*(uint64_t*)(data + 23));
        msg.printable            = data[31];
        msg.executionPrice       = be32toh(*(uint32_t*)(data + 32));
        return msg;
    }

    // 15) OrderCancel (X)
    OrderCancelMessage Parser::createOrderCancelMessage(const char* data)
    {
        data += 2;
        OrderCancelMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.cancelledShares      = be32toh(*(uint32_t*)(data + 19));
        return msg;
    }

    // 16) OrderDelete (D)
    OrderDeleteMessage Parser::createOrderDeleteMessage(const char* data)
    {
        data += 2;
        OrderDeleteMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        return msg;
    }

    // 17) OrderReplace (U)
    OrderReplaceMessage Parser::createOrderReplaceMessage(const char* data)
    {
        data += 2;
        OrderReplaceMessage msg;
        msg.messageType                  = data[0];
        msg.stockLocate                  = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp                    = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.originalOrderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.newOrderReferenceNumber      = be64toh(*(uint64_t*)(data + 19));
        msg.shares                       = be32toh(*(uint32_t*)(data + 27));
        msg.price                        = be32toh(*(uint32_t*)(data + 31));
        return msg;
    }

    // 18) Trade (Non-Cross) (P)
    TradeMessage Parser::createTradeMessage(const char* data)
    {
        data += 2;
        TradeMessage msg;
        msg.messageType          = data[0];
        msg.stockLocate          = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp            = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.orderReferenceNumber = be64toh(*(uint64_t*)(data + 11));
        msg.buySellIndicator     = data[19];
        msg.shares               = be32toh(*(uint32_t*)(data + 20));
        msg.price                = be32toh(*(uint32_t*)(data + 32));
        msg.matchNumber          = be64toh(*(uint64_t*)(data + 36));
        return msg;
    }

    // 19) CrossTrade (Q)
    CrossTradeMessage Parser::createCrossTradeMessage(const char* data)
    {
        data += 2;
        CrossTradeMessage msg;
        msg.messageType = data[0]; // 'Q'
        msg.stockLocate = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp   = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.shares      = be64toh(*(uint64_t*)(data + 11));
        msg.matchNumber = be64toh(*(uint64_t*)(data + 19));
        msg.crossPrice  = be32toh(*(uint32_t*)(data + 27));
        msg.crossType   = data[31];
        return msg;
    }

    // 20) BrokenTrade (B)
    BrokenTradeMessage Parser::createBrokenTradeMessage(const char* data)
    {
        data += 2;
        BrokenTradeMessage msg;
        msg.messageType = data[0];
        msg.stockLocate = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp   = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.matchNumber = be64toh(*(uint64_t*)(data + 11));
        return msg;
    }

    // 21) Net Order Imbalance Indicator (I)
    NOIIMessage Parser::createNOIIMessage(const char* data)
    {
        data += 2;
        NOIIMessage msg;
        msg.messageType        = data[0]; // 'I'
        msg.stockLocate        = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp          = be64toh(*(uint64_t*)(data + 5)) >> 16;
        msg.pairedShares       = be64toh(*(uint64_t*)(data + 11));
        msg.imbalanceShares    = be64toh(*(uint64_t*)(data + 19));
        msg.imbalanceDirection = data[27];
        std::memcpy(msg.stock, data + 28, 8);
        msg.farPrice           = be32toh(*(uint32_t*)(data + 36));
        msg.nearPrice          = be32toh(*(uint32_t*)(data + 40));
        msg.currentReferencePrice = be32toh(*(uint32_t*)(data + 44));
        msg.crossType             = data[48];
        msg.priceVariationIndicator = data[49];
        return msg;
    }

    // 22) RetailPriceImprovementIndicator (O)
    RetailPriceImprovementMessage Parser::createRetailPriceImprovementMessage(const char* data)
    {
        data += 2;
        RetailPriceImprovementMessage msg;
        msg.messageType = data[0]; 
        msg.stockLocate = be16toh(*(uint16_t*)(data + 1));
        msg.timestamp   = be64toh(*(uint64_t*)(data + 5)) >> 16;
        std::memcpy(msg.stock, data + 11, 8);
        msg.interestFlag = data[19]; 
        return msg;
    }
}
