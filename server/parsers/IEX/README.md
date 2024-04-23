This directory contains a variety of bash, Python, and C++ files designed for processing and loading raw IEX data.

### Bash files

- **download.sh**: Use this script to download IEX data. Modify the start and end dates within the file, then run it to download the data to the `data/iex_downloads` directory.
  
- **load.sh**: Use this script to load parsed IEX data. Modify the database name (as specified in the `server.locator` file), start date, and end date, then execute the script to load the data to the location indicated in the `server.locator` file.
  
- **download_parse_load.sh**: Use this script to download, parse, and load data to OneTick. Edit the database name, start date, and end date within the script.
  
- **download_parse_load_parallel.sh**: For improved efficiency, there is a parallel version of `download_parse_load.sh` named `download_parse_load_parallel.sh`. Edit the database name, start date, and end date as needed.


### Source Directory

The `src` directory houses the Python and C++ files utilized by the bash scripts. For a brief overview, refer to [src_Readme](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/parsers/IEX/src/README.md).

### Data Directory

The `data` directory contains two subdirectories: [iex_downloads](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/parsers/IEX/data/iex_downloads) and [one_tick_parsed](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/parsers/IEX/data/one_tick_parsed). `iex_downloads` serves as the default location for raw IEX data, while `one_tick_parsed` is the default directory for parsed data.







