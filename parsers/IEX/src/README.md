

## 1. `download_iex_pcaps.py`

Download of historical market data (in pcap format) from the Investors Exchange (IEX). It supports downloading data for specific dates, filtering by data feed types (e.g., TOPS, DEEP), and handling the data parsing process.

### Usage

The script requires specifying the start date, end date, and download directory through command-line arguments in the following format:

```bash
python download_iex_pcaps.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory
```


## 2. `download_and_parse.py`

The `download_and_parse.py` script automates the downloading of IEX DEEPs (Depth of Book) data for a specified range of dates and symbols, parses the downloaded pcap files, and cleans the data for further analysis. This tool is particularly useful for financial analysts and data scientists working with market depth data from the Investors Exchange (IEX).

### Usage Instructions

```bash
python download_and_parse.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory
```

# Download and Parse IEX Data 

## Overview
The `download_and_parse.py` script automates the downloading of IEX DEEPs (Depth of Book) data for a specified range of dates and symbols, parses the downloaded pcap files, and cleans the data for further analysis. This tool is particularly useful for financial analysts and data scientists working with market depth data from the Investors Exchange (IEX).

## Features
- **Date Range Downloads**: Automatically downloads data for a specified date range.
- **Symbol Filtering**: Processes data for a predefined set of symbols.
- **Data Parsing**: Utilizes a parser to convert pcap files into CSV format.
- **Automated Cleaning**: Removes the original downloaded files after parsing.

## Prerequisites
- Python 3.x
- Access to IEX data feeds
- `tcpdump` utility for pcap processing
- Custom parser executable (`a.out` mentioned in the script)
- Additional Python libraries: `sys`, `datetime`, `glob`, `subprocess`
- `logger.py` for logging (part of a `utils` package in the specified `package_path`)

## Setup
Ensure all prerequisites are met, including the installation of Python 3 and necessary libraries. The custom parser executable should be compiled and ready for use. The script expects the `logger.py` module to be available in the specified `package_path`.

## Usage Instructions

1. **Command-Line Arguments**
   ```bash
   python download_and_parse.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory

- --start-date: The start date for the data download range.
- --end-date: The end date for the data download range.
- --download-dir: Directory where the downloaded pcap files will be stored.

2. **Running the Script**

- Open a terminal and navigate to the directory containing the script. Run the script with the required arguments
    ```bash
    python download_and_parse.py --start-date 2021-01-01 --end-date 2021-01-07 --download-dir /path/to/download

- **Logs**: The script logs its progress and any important messages to a log file using the `logger.py` utility. Ensure the log file's directory is writable.

- **Output**: The parsed and cleaned data will be output to CSV files within the specified download directory, organized by date.

## Functionality Details
- The script **starts** by validating command-line arguments.
- It **logs** every action, from downloading data for each day in the specified range to parsing the downloaded pcap files. This ensures transparency and ease of troubleshooting.
- The `download_dates` function from `download_iex_pcaps` is **used to download pcap files**. This function is critical for fetching the required data from IEX.
- Downloaded pcap files are **parsed to CSV** using a custom parsing command involving `tcpdump` and a parser executable. This transformation is key to making the data usable for analysis.
- **After parsing**, original pcap files are **removed** to conserve space. This step is crucial for managing disk usage, especially when dealing with large datasets.

### Note on Logging
Ensure the specified log directory exists and is accessible. The logging utility (`logger.py`) should be correctly configured to write logs to this directory. This setup is essential for monitoring the script's execution and debugging potential issues.

### Output File Naming Convention
Output CSV files are named according to the date of the data they contain, facilitating easy identification and organization of the data for further processing or analysis.


# IEX Market Data Download

## Overview
`download_iex_pcaps.py` is a Python file for automating the download of historical market data (in pcap format) from the Investors Exchange (IEX). It supports downloading data for specific dates, filtering by data feed types (e.g., TOPS, DEEP), and handling the data parsing process.

## Features
- **Custom Date Range**: Downloads data for a specified date range.
- **Feed Type Selection**: Allows selection between different IEX data feeds, such as TOPS and DEEP.
- **Automated Parsing**: Can parse downloaded pcap files and clean up after processing.
- **Progress Tracking**: Utilizes progress bars for file downloads.

## Prerequisites
- Python 3.x installed on your machine.
- `requests` library for making HTTP requests.
- `tqdm` library for displaying download progress bars.
- Internet access to reach IEX's data endpoints.
- Sufficient disk space for the downloaded and processed files.

## Installation
1. Ensure Python 3.x is installed.
2. Install required Python libraries:

    ```bash
    pip install requests tqdm
    ```

3. Download the `download_iex_pcaps.py` script to your preferred directory.

## Usage
The script requires specifying the start date, end date, and download directory through command-line arguments in the following format:

```bash
python download_iex_pcaps.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory
```
- --start-date YYYY-MM-DD: The start date for the data download range.
- --end-date YYYY-MM-DD: The end date for the data download range.
- --download-dir: The directory path where the downloaded data files should be stored.

## Additional Information
- The script currently supports "TOPS" and "DEEP" as valid feed types for target_data_feed.
- Downloaded files are named according to their feed type and date for easier organization.
- Ensure the specified download directory exists and is writable before running the script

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
