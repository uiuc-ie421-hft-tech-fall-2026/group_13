# IEX Market Data Download Utility

## Overview
`download_iex_pcaps.py` is a Python utility for automating the download of historical market data (in pcap format) from the Investors Exchange (IEX). It supports downloading data for specific dates, filtering by data feed types (e.g., TOPS, DEEP), and handling the data parsing process.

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
