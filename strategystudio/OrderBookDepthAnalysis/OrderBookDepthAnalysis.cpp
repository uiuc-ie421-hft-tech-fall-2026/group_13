#ifdef _WIN32
    #include "stdafx.h"
#endif

#include "OrderBookDepthAnalysis.h"

using namespace RCM::StrategyStudio;
using namespace RCM::StrategyStudio::MarketModels;

// how to make use of imbalance in order book? : involves identifying moments when buy or sell orders dominate
// using this information to predict near future price movements; inform entry and exit points

OrderBookDepthAnalysis::OrderBookDepthAnalysis(StrategyID strategyID, const string& strategyName, const string& groupName) :
    Strategy(strategyID, strategyName, groupName),
    depth_map_(),
    strategy_active_(true),
    imbalance_threshold_(0.7),
    max_inventory_(100) {}

OrderBookDepthAnalysis::~OrderBookDepthAnalysis() {}

void OrderBookDepthAnalysis::DefineStrategyParams() {
    params().CreateParam(CreateStrategyParamArgs("strategy_active", STRATEGY_PARAM_TYPE_STARTUP, VALUE_TYPE_BOOL, strategy_active_));
    params().CreateParam(CreateStrategyParamArgs("imbalance_threshold", STRATEGY_PARAM_TYPE_STARTUP, VALUE_TYPE_DOUBLE, imbalance_threshold_));
    params().CreateParam(CreateStrategyParamArgs("max_inventory", STRATEGY_PARAM_TYPE_STARTUP, VALUE_TYPE_INT, max_inventory_));
}

void OrderBookDepthAnalysis::DefineStrategyCommands() {}

void OrderBookDepthAnalysis::OnDepth(const DepthEventMsg& msg) {
    const Instrument* instrument = &msg.instrument();

    //  depth levels.
    DepthMap::iterator it = depth_map_.find(instrument);
    if (it == depth_map_.end()) {
        depth_map_[instrument] = std::vector<double>(msg.depth_levels().size());
    }

    for (size_t i = 0; i < msg.depth_levels().size(); ++i) {
        depth_map_[instrument][i] = msg.depth_levels()[i].aggregated_volume();
    }

    if (strategy_active_) {
        AnalyzeOrderBook(instrument);
    }
}

void OrderBookDepthAnalysis::OnQuote(const QuoteEventMsg& msg) {
}

void OrderBookDepthAnalysis::OnTrade(const TradeDataEventMsg& msg) {
}

void OrderBookDepthAnalysis::AnalyzeOrderBook(const Instrument* instrument) {
    const auto& depths = depth_map_[instrument];

    if (depths.empty()) {
        return;
    }

    // calculate total bid and ask volumes
    double total_bid_volume = 0.0;
    double total_ask_volume = 0.0;

    for (size_t i = 0; i < depths.size(); ++i) {
        if (i < depths.size() / 2) {
            total_bid_volume += depths[i]; // if first half is bid side
        } else {
            total_ask_volume += depths[i]; // if second half is ask side
        }
    }

    //  imbalance
    double imbalance = (total_bid_volume - total_ask_volume) / (total_bid_volume + total_ask_volume);

    if (params().GetParam("strategy_active")->Equals(true) && abs(imbalance) > imbalance_threshold_) {
        if (params().GetParam("strategy_active")->Equals(true)) {
            std::cout << "Imbalance detected: " << imbalance << std::endl;
        }
        SendTradeSignal(instrument, imbalance);
    }
}

void OrderBookDepthAnalysis::SendTradeSignal(const Instrument* instrument, double imbalance) {
    // determine trade action based on imbalance
    OrderSide side = (imbalance > 0) ? ORDER_SIDE_BUY : ORDER_SIDE_SELL;

    double price = (side == ORDER_SIDE_BUY) ? instrument->top_quote().ask() : instrument->top_quote().bid();
    int trade_size = std::min(max_inventory_, static_cast<int>(abs(imbalance * max_inventory_)));

    if (trade_size == 0) {
        return;
    }

    OrderParams params_(*instrument, trade_size, price, MARKET_CENTER_ID_NASDAQ, side, ORDER_TIF_DAY, ORDER_TYPE_LIMIT);

    trade_actions()->SendNewOrder(params_);

    if (params().GetParam("strategy_active")->Equals(true)) {
        std::cout << "Placed " << ((side == ORDER_SIDE_BUY) ? "Buy" : "Sell") << " order of size " << trade_size << " at price " << price << std::endl;
    }
}