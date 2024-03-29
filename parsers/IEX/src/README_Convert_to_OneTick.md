# Convert to OneTick Program

## Overview
The `Convert to OneTick.cpp` program is designed to process and convert datetime information from a given CSV file into a format compatible with OneTick databases. This tool reads an input CSV file, validates and converts datetime formats, and outputs the processed data into a new CSV file. It's useful for preparing data for analysis or migration into OneTick systems.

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
g++ -std=c++11 -o ConvertToOneTick ConvertToOneTick.cpp
