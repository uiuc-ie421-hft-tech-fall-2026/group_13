

## `download_iex_pcaps.py`

download of historical market data (in pcap format) from the Investors Exchange (IEX). It supports downloading data for specific dates, filtering by data feed types (e.g., TOPS, DEEP), and handling the data parsing process.

### Usage

The script requires specifying the start date, end date, and download directory through command-line arguments in the following format:

    ```bash
    python download_iex_pcaps.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory
    ```


## `download_and_parse.py`

The `download_and_parse.py` script automates the downloading of IEX DEEPs (Depth of Book) data for a specified range of dates and symbols, parses the downloaded pcap files, and cleans the data for further analysis. This tool is particularly useful for financial analysts and data scientists working with market depth data from the Investors Exchange (IEX).

### Usage Instructions

    ```bash
    python download_and_parse.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory
    ```
