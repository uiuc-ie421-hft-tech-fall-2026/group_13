This directory contains a variety of bash, Python, and C++ files designed for processing and loading raw IEX data.

### Bash files

- **download.sh**: Use this script to download IEX data. Modify the start and end dates within the file, then run it to download the data to the `data/iex_downloads` directory.
  
- **load.sh**: Use this script to load parsed IEX data. Modify the database name (as specified in the `server.locator` file), start date, and end date, then execute the script to load the data to the location indicated in the `server.locator` file.
  
- **download_parse_load.sh**: Use this script to download, parse, and load data to OneTick. Edit the database name, start date, and end date within the script.
  
- **download_parse_load_parallel.sh**: For improved efficiency, there is a parallel version of `download_parse_load.sh` named `download_parse_load_parallel.sh`. Edit the database name, start date, and end date as needed.



# SRC

The src folder contains the python and C++ files the bash files use.
Here is a basic summary and use case for the following finctions:





The Python IEX Parser was downloaded from [this project](https://gitlab.engr.illinois.edu/shared_code/iexdownloaderparser). However, the faster CPP parser was written by this team.
