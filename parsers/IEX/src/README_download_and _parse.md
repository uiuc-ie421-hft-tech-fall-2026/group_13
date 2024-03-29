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
