
# IEX downloader and parser for IEX

To download IEX data use the `download.sh`. Edit the start and end date in the file and run it. This will download the data to `data/iex_downloads`

To parse the files to OneTick format, run the `parse_all.sh`. Edit the file to include the symbols of interest. The outputs will be stored in `data/one_tick_parsed`

IEX Parser was downloaded from [this project](https://gitlab.engr.illinois.edu/shared_code/iexdownloaderparser). The OneTick converter was written by the team.
