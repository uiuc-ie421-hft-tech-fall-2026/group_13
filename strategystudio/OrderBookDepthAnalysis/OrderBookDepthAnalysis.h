#pragma once

#ifndef _STRATEGY_STUDIO_LIB_ORDER_BOOK_DEPTH_ANALYSIS_H_
#define _STRATEGY_STUDIO_LIB_ORDER_BOOK_DEPTH_ANALYSIS_H_

#ifdef _WIN32
    #define _STRATEGY_EXPORTS __declspec(dllexport)
#else
    #ifndef _STRATEGY_EXPORTS
    #define _STRATEGY_EXPORTS
    #endif
#endif

// need to figure out how to connect to ss and utilize group3 structure
// basic ob strat - obviously not functional yet
// run ss using vm 

#include <Strategy.h>
#include <MarketModels/Instrument.h>
#include <MarketModels/IAggrOrderBook.h>
#include <unordered_map>
#include <iostream>
#include <vector>

using namespace RCM::StrategyStudio;
using namespace std;

class OrderBookDepthAnalysis : public Strategy {
public:
    typedef std::unordered_map<const Instrument*, std::vector<double>> DepthMap;

    OrderBookDepthAnalysis(StrategyID strategyID, const string& strategyName, const string& groupName);
    ~OrderBookDepthAnalysis();

public:
    virtual void OnDepth(const DepthEventMsg& msg) override;
    virtual void OnQuote(const QuoteEventMsg& msg) override;
    virtual void OnTrade(const TradeDataEventMsg& msg) override;
    virtual void DefineStrategyParams() override;
    virtual void DefineStrategyCommands() override;

private:
    DepthMap depth_map_;
    bool strategy_active_;
    double imbalance_threshold_;
    int max_inventory_;

    void AnalyzeOrderBook(const Instrument* instrument);
    void SendTradeSignal(const Instrument* instrument, double imbalance);
};

#endif