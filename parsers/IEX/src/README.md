This contains the various C++ and Python files need to donwload and parse the IEX data.

## 2. `download_and_parse.py`

The `download_and_parse.py` script automates the downloading of IEX DEEPs (Depth of Book) data for a specified range of dates and symbols, parses the downloaded pcap files, and cleans the data for further analysis. This tool is particularly useful for financial analysts and data scientists working with market depth data from the Investors Exchange (IEX). The download portion relies on `download_dates` function which is part of the `download_iex_pcaps.py` file.

### Usage Instructions

```bash
python download_and_parse.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory
```
- --start-date: The start date for the data download range.
- --end-date: The end date for the data download range.
- --download-dir: Directory where the downloaded pcap files will be stored.

## Dependencies
- The `download_dates` function from `download_iex_pcaps` is **used to download pcap files**. 
```python
download_dates(download_dir, current_date_str, current_date_str, 'DEEP')
```
**After parsing**, original pcap files are **removed** to conserve space. 

# IEX Pcap Parser

## Overview
The `iex_parser.cpp` program is designed to parse pcap files containing market data from the Investors Exchange (IEX). Currently it supports the message types trade reports and price level updates.


## Compilation
- To compile the program, ensure you have a C++ compiler installed (e.g., g++ or clang). Navigate to the directory containing the `.cpp` file and run the following command

```bash
g++ /vagrant/utils/logger.cpp /vagrant/parsers/IEX/src/iex_parser.cpp -o /vagrant/parsers/IEX/src/iex_parser.out
```
## How to use
- To use the parser, you need to provide the input pcap file and the output CSV file as command-line arguments: 
```bash
    ./iex_parser,out input.pcap output.csv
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
