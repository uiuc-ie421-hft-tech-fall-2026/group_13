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
```
# OneTick Query Common Library

## Overview
The `onetick_library_queries_common.py` script, authored by Tom Finke at OneMarketData, provides a collection of functions to build queries for the OneTick database. These functions allow users to create complex queries for historical data analysis, real-time data streaming, and data exportation, leveraging the powerful data processing capabilities of OneTick.

## Prerequisites
- OneTick system with access to the desired database
- Python environment setup with access to `onetick.query` Python API
- Familiarity with the OneTick query language and concepts

## Setup
Ensure that your OneTick and Python environments are correctly configured. This script assumes you have the OneTick Python API installed and accessible within your Python environment.

## Usage

### Building Passthrough Queries
```python
from onetick_library_queries_common import build_query_passthrough

query = build_query_passthrough(tick_type='TRD')
```
This function builds a simple passthrough query for trade ticks (TRD). It demonstrates how to select and manipulate fields within the query.

### Building Filtered Queries
```python
from onetick_library_queries_common import build_query_passthrough_with_filter

query = build_query_passthrough_with_filter(tick_type='TRD', tick_filter='PRICE > 0 and SIZE > 1')

```
This example shows how to add a filter to the passthrough query, filtering ticks based on price and size.

### Building Bars with Filters
```python
from onetick_library_queries_common import build_query_bars_with_filter

query = build_query_bars_with_filter(tick_type='TRD', tick_filter='PRICE > 0 and SIZE > 1', bucket_interval=60, bucket_interval_units='SECONDS')

```
This function generates bars from trade ticks, applying a filter and specifying the interval for the bars.

