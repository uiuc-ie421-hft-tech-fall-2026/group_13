# OneTick Query Common Library

For the November 3, 2026 AAPL dataset, see the [IEX trades, price levels, and VWAP examples](../../docs/ONETICK_QUERY_EXAMPLES.md).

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
