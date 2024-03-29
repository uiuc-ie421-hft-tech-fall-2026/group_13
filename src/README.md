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

## Custom Queries
To perform custom queries, modify the `run_query_examples` function or directly invoke the `run_query` function with your desired parameters. Parameters include the context, query details, symbols to query, time range, and other options specific to your query needs.

## Features
- **Historical Data Queries**: Fetch historical data within a specified date and time range.
- **Real-Time Data Streaming**: Stream data in real-time with specified symbols.
- **Flexible Query Parameters**: Customize queries with various parameters to meet diverse data analysis requirements.
- **Data Export**: Easily export query results to CSV files for further analysis.

## Contribution
Feel free to fork this project and submit pull requests for any enhancements or bug fixes. For major changes, please open an issue first to discuss what you would like to change.

## License
This project is licensed under the MIT License - see the LICENSE.md file for details.

## Contact
For support or any queries related to this script, please reach out to Tom Finke at OneMarketData.

## Acknowledgments
- Special thanks to OneMarketData for the OneTick system and their support in creating this script.
"""

# Writing the updated README.md content to a file
updated_file_path = '/mnt/data/README_Updated.md'
with open(updated_file_path, 'w') as file:
    file.write(readme_content_updated)

updated_file_path


# Add usage instructions