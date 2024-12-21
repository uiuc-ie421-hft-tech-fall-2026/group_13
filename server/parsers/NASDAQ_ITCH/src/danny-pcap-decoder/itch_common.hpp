#pragma once

#include <cstdint>     
#include <string>
#include <cstring> 
#include <stdexcept>

#include "endian_helper.h"  

namespace ITCH
{
    namespace Side {
        static constexpr char BUY  = 'B';
        static constexpr char SELL = 'S';
    }

    using MessageType_t = char;  
    using Timestamp_t    = uint64_t;  

    struct SystemEventMessage {
        MessageType_t messageType;  // 'S'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          eventCode;    // e.g. 'O', 'C', 'A', etc.
    };

    struct StockDirectoryMessage {
        MessageType_t messageType;  // 'R'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];     // e.g. "AAPL", padded with spaces
        uint8_t       marketCategory;
        uint8_t       financialStatusIndicator;
        uint32_t      roundLotSize;
        uint8_t       roundLotsOnly;
    };

    struct StockTradingActionMessage {
        MessageType_t messageType; // 'H'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];    // e.g. "AAPL"
        char          tradingState; // 'H' (halt), 'P' (paused), 'Q' (quote-only), 'T' (trading)
        char          reserved;     // 1 byte reserved
        char          reason[4];    // 4-byte reason code
    };

    struct RegSHORestrictionMessage {
        MessageType_t messageType;  // 'Y'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];
        uint8_t       regSHOAction; // 0 = no price test, 1 = RegSHO in effect
    };

    struct MarketParticipantPositionMessage {
        MessageType_t messageType;         // 'L'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          mpid[4];            // Market Participant ID
        char          stock[8];
        char          primaryMarketMaker;  // 'Y' or 'N'
        char          marketMakerMode;     // 'N', 'R', 'P', 'L', etc.
        char          marketParticipantState; // 'A' (active), 'E' (excused), etc.
    };

    struct MWCBDeclineLevelMessage {
        MessageType_t messageType; // 'V'
        uint16_t      stockLocate; // (often 0 for this message)
        Timestamp_t   timestamp;
        uint64_t      level1;
        uint64_t      level2;
        uint64_t      level3;
    };

    struct MWCBStatusMessage {
        MessageType_t messageType; // 'W'
        uint16_t      stockLocate; // (often 0)
        Timestamp_t   timestamp;
        char          breachedLevel; // '1', '2', '3', or '0' = no breach
    };

    struct IPOQuotingPeriodUpdateMessage {
        MessageType_t messageType; // 'K'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];
        uint32_t      ipoQuotationReleaseTime;
        uint32_t      ipoPrice;
        uint32_t      ipoVolume;  // optional in some specs
        char          priceType;  // reserved or not used in all specs
    };

    struct LULDAuctionCollarMessage {
        MessageType_t messageType; // 'J'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];
        uint32_t      auctionCollarReferencePrice;
        uint32_t      upperAuctionCollarPrice;
        uint32_t      lowerAuctionCollarPrice;
        uint32_t      auctionCollarExtension;
    };

    struct OperationalHaltMessage {
        MessageType_t messageType; // 'h'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];
        char          marketCode; // 'O' or 'S' or etc.
    };

    struct AddOrderMessage {
        MessageType_t messageType;       // 'A'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
        char          buySellIndicator;  // 'B' or 'S'
        uint32_t      shares;
        uint32_t      price;
    };

    struct AddOrderMPIDAttributionMessage {
        MessageType_t messageType;       // 'F'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
        char          buySellIndicator;  // 'B' or 'S'
        uint32_t      shares;
        uint32_t      price;
        char          attribution[4];    // MPID
    };

    struct OrderExecutedMessage {
        MessageType_t messageType;       // 'E'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
        uint32_t      executedShares;
        uint64_t      matchNumber;       // often 8 bytes
    };

    struct OrderExecutedWithPriceMessage {
        MessageType_t messageType;       // 'C'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
        uint32_t      executedShares;
        uint64_t      matchNumber;
        char          printable;         // 'N' = non-printable, 'Y' = printable
        uint32_t      executionPrice;
    };

    struct OrderCancelMessage {
        MessageType_t messageType;  // 'X'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
        uint32_t      cancelledShares;
    };

    struct OrderDeleteMessage {
        MessageType_t messageType; // 'D'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
    };

    struct OrderReplaceMessage {
        MessageType_t messageType; // 'U'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      originalOrderReferenceNumber;
        uint64_t      newOrderReferenceNumber;
        uint32_t      shares;
        uint32_t      price;
    };

    struct TradeMessage {
        MessageType_t messageType; // 'P'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      orderReferenceNumber;
        char          buySellIndicator;  // 'B' or 'S'
        uint32_t      shares;
        uint32_t      price;
        uint64_t      matchNumber;
    };

    struct CrossTradeMessage {
        MessageType_t messageType; // 'Q'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      shares;
        uint64_t      matchNumber;
        uint32_t      crossPrice;
        char          crossType; 
    };

    struct BrokenTradeMessage {
        MessageType_t messageType; // 'B'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      matchNumber;
    };

    struct NOIIMessage {
        MessageType_t messageType; // 'I'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        uint64_t      pairedShares;
        uint64_t      imbalanceShares;
        char          imbalanceDirection; 
        char          stock[8];
        uint32_t      farPrice;
        uint32_t      nearPrice;
        uint32_t      currentReferencePrice;
        char          crossType;
        char          priceVariationIndicator;
    };

    struct RetailPriceImprovementMessage {
        MessageType_t messageType; // 'O'
        uint16_t      stockLocate;
        Timestamp_t   timestamp;
        char          stock[8];
        char          interestFlag; 
    };   
    
    
    class Parser
    {
    public:
        // Usually, data[0..1] => big-endian messageLength
        // data[2] => messageType
        // data[3..] => body
        static MessageType_t getDataMessageType(const char* data);

        // Often we do: be64toh(*(uint64_t*)(data+5)) >> 16 from the snippet
        static Timestamp_t   getDataTimestamp(const char* data);

        static SystemEventMessage                createSystemEventMessage(const char* data);
        static StockDirectoryMessage            createStockDirectoryMessage(const char* data);
        static StockTradingActionMessage        createStockTradingActionMessage(const char* data);
        static RegSHORestrictionMessage         createRegSHORestrictionMessage(const char* data);
        static MarketParticipantPositionMessage createMarketParticipantPositionMessage(const char* data);
        static MWCBDeclineLevelMessage          createMWCBDeclineLevelMessage(const char* data);
        static MWCBStatusMessage               createMWCBStatusMessage(const char* data);
        static IPOQuotingPeriodUpdateMessage    createIPOQuotingPeriodUpdateMessage(const char* data);
        static LULDAuctionCollarMessage         createLULDAuctionCollarMessage(const char* data);
        static OperationalHaltMessage           createOperationalHaltMessage(const char* data);

        static AddOrderMessage                  createAddOrderMessage(const char* data);
        static AddOrderMPIDAttributionMessage   createAddOrderMPIDAttributionMessage(const char* data);
        static OrderExecutedMessage             createOrderExecutedMessage(const char* data);
        static OrderExecutedWithPriceMessage    createOrderExecutedWithPriceMessage(const char* data);
        static OrderCancelMessage               createOrderCancelMessage(const char* data);
        static OrderDeleteMessage               createOrderDeleteMessage(const char* data);
        static OrderReplaceMessage              createOrderReplaceMessage(const char* data);
        static TradeMessage                     createTradeMessage(const char* data);
        static CrossTradeMessage                createCrossTradeMessage(const char* data);
        static BrokenTradeMessage               createBrokenTradeMessage(const char* data);
        static NOIIMessage                      createNOIIMessage(const char* data);
        static RetailPriceImprovementMessage    createRetailPriceImprovementMessage(const char* data);
    };
}

