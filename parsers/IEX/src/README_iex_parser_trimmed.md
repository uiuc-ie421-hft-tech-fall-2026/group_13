# IEX Pcap Parser

## Overview
The `iex_parser_trimmed_v2.cpp` program is designed to parse pcap files containing market data from the Investors Exchange (IEX). It extracts and processes specific message types, such as trade reports and price level updates, from the pcap file and outputs the processed data to a CSV file.

## How It Works
- Parses pcap files to extract IEX packets.
- Processes trade report messages and price level updates.
- Outputs parsed data to a specified CSV file.

## Compilation
- To compile the program, ensure you have a C++ compiler installed (e.g., g++ or clang). Navigate to the directory containing the `.cpp` file and run the following command

```bash
g++ -o iex_parser iex_parser_trimmed_v2.cpp -std=c++11
```
## How to use
- To use the parser, you need to provide the input pcap file and the output CSV file as command-line arguments: 
```bash
    ./iex_parser input.pcap output.csv
```
- input.pcap: The path to the pcap file containing IEX market data.
- output.csv: The path to the CSV file where parsed data will be saved.

## Output
- The output CSV file contains parsed data with fields such as collection time, message ID, message type, symbol, size, price, and trade ID, formatted as follows-
```csv
COLLECTION_TIME,MESSAGE_ID,MESSAGE_TYPE,SYMBOL,SIZE,PRICE,TRADE_ID,TRADE_FLAGS
```
- COLLECTION_TIME: The timestamp when the data was collected.
- MESSAGE_ID: A unique identifier for each message.
- MESSAGE_TYPE: Indicates the type of message (e.g., trade report, price level update).
- SYMBOL: The stock symbol associated with the message.
- SIZE: The size of the trade or price level update.
- PRICE: The price of the trade or price level update.
- TRADE_ID: A unique identifier for each trade (applicable for trade report messages).
- TRADE_FLAGS: Additional information about the trade conditions (applicable for trade report messages).