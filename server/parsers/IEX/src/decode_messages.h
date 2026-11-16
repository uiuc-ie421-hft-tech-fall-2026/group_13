#ifndef PARSER_H
#define PARSER_H

#include <vector>
#include <string>
#include <utility> // For std::pair
#include <cstddef>

using namespace std;

pair<string, string> parse_trade_report_message(const vector<char>& payload);
string convert_trade_sale_condition_to_string(char sale_condition_flags);
pair<string, string> parse_price_level_update(const vector<char>& payload) ;

// Pointer overloads (same output). payload points at the message type byte; len is the
// message length. Used by iex_parser_mt.cpp to avoid a vector copy per message.
pair<string, string> parse_trade_report_message(const char* payload, size_t len);
pair<string, string> parse_price_level_update(const char* payload, size_t len);
#endif // PARSER_H
