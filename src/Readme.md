# OneTick Query Runner

## Overview
`example.py` is a Python script designed for querying financial data from the OneTick database. Authored by Tom Finke at OneMarketData, this script provides an interface for running complex queries, including historical data analysis and real-time streaming, leveraging the OneTick system's powerful data processing capabilities.

## Prerequisites
- Python 3.8 or higher
- Pandas library
- pytz library
- Access to a OneTick database with configured data

## Setup
1. **Environment Setup**: Ensure your OneTick and Python environments are correctly configured. This includes setting up the OneTick database and having Python 3.8 or higher installed on your machine.
2. **Script Configuration**:
   - Modify the `dir_home`, `dir_python_lib`, `dir_onetick`, `dir_onetick_bin`, `dir_onetick_lib`, and `dir_onetick_bin_python` paths in the script to match your local setup.
   - Ensure the `ONE_TICK_CONFIG` environment variable within the script points to your OneTick configuration file.

## Usage
This script can execute predefined queries stored in .otq files or dynamically generated queries specified within the script itself. It supports various query types, including historical data fetches and real-time data streaming.

### Basic Execution
Run the script directly from your command line:
```bash
python example.py
