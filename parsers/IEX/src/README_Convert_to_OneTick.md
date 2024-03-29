# Convert to OneTick Program

## Overview
The `convert_to_oneTick.cpp` program is designed to process and convert datetime information from a given CSV file into a format compatible with OneTick databases. This tool reads an input CSV file, validates and converts datetime formats, and outputs the processed data into a new CSV file. It's useful for preparing data for analysis or migration into OneTick systems.

## Features
- **Datetime Conversion**: Converts datetime strings from various formats to a standard OneTick-compatible format.
- **Format Validation**: Checks the format of datetime strings to ensure compatibility.
- **File Processing**: Reads from an input CSV file, processes each line for datetime format, and writes the output to a new CSV file.

## Dependencies
- C++ Compiler (C++11 or later recommended)
- Standard Template Library (STL)
- `<iostream>`, `<fstream>`, `<sstream>`, `<vector>`, `<string>`, `<cassert>`, `<chrono>` libraries

## Setup
To compile the program, you will need a C++ compiler that supports C++11 or later. Most modern compilers such as GCC, Clang, or MSVC will suffice. Compile the program using your compiler. For example, using GCC:

```bash
g++ -std=c++11 -o convert_to_oneTick convert_to_oneTick.cpp

```
This will generate an executable named convert_to_oneTick that you can run on your machine.

## How to Use
To run the utility, you need to specify the input and output file paths as command-line arguments -

```bash
./convert_to_oneTick <input_file.csv> <output_file.csv>
```
<input_file.csv> - Path to the CSV file containing original data with datetime strings.
<output_file.csv> - Path where the processed data will be saved.

## Input File Format
The input CSV should have datetime strings that possibly require formatting adjustments. The utility checks the first non-header line to validate the datetime format before proceeding with the entire file.

## Output File Format
The output CSV file mirrors the structure of the input file, but with datetime strings converted to the specified OneTick-compatible format.

## Functionality Details

- **`convert_time_format`**: Splits datetime strings and reformats them to match OneTick requirements.
- **`convert_datetime_drop`**: Removes unnecessary characters from datetime strings to clean and standardize the format.
- **`check_date_format`**: Validates if the datetime strings in the input file match the expected format.
- **`run_convert_to_OneTick`**: Orchestrates the reading, validation, conversion, and writing process for the input CSV file.
