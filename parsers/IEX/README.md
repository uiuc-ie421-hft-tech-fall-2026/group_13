This directory contains a variety of bash, Python, and C++ files designed for processing and loading raw IEX data.

### Bash files

- **download.sh**: Use this script to download IEX data. Modify the start and end dates within the file, then run it to download the data to the `data/iex_downloads` directory.
  
- **load.sh**: Use this script to load parsed IEX data. Modify the database name (as specified in the `server.locator` file), start date, and end date, then execute the script to load the data to the location indicated in the `server.locator` file.
  
- **download_parse_load.sh**: Use this script to download, parse, and load data to OneTick. Edit the database name, start date, and end date within the script.
  
- **download_parse_load_parallel.sh**: For improved efficiency, there is a parallel version of `download_parse_load.sh` named `download_parse_load_parallel.sh`. Edit the database name, start date, and end date as needed.



# Source folder

The src folder contains the python and C++ files the bash files use.
For a quick summary see [src_Readme](\group_03_project\parsers\IEX\src\README.md).





