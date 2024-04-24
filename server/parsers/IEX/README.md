This directory contains a variety of bash, Python, and C++ files designed for processing and loading raw IEX data.

## Parsed data

We parse two types of ticks 

### Trades

Trades Will be saved into `<date>_trd.csv`. The output looks like

```
Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition
1696248274476274944,1696248274476249406,60091,1696248274475865577,T,MSFT,10,316.350000,2275739,EXTENDED_HOURS|ODD_LOT
1696248522899780096,1696248522899762796,70817,1696248522899669709,T,AAPL,20,171.410000,2683260,EXTENDED_HOURS|ODD_LOT
```

### Price Level Updates

Price level updates are saved as `<date>_prl.csv`. The output looks like

```
Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK
1696248000327041024,1696248000326948634,45631,1696248000184809932,PRL,MSFT,348.000000,20,R,1,1
1696249295813316096,1696249295813302703,104927,1696249295813269151,PRL,AAPL,171.130000,243,R,1,1
```


## Bash file

- **download_parse_load.sh**: Use this script to download, parse, and load data to OneTick. Edit the database name, start date, and end date within the script.
  
## Source Directory

The `src` directory houses the Python and C++ files utilized by the bash scripts. For a brief overview, refer to [src_Readme](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/parsers/IEX/src/README.md).

## Data Directory

The `data` directory contains two subdirectories: [iex_downloads](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/parsers/IEX/data/iex_downloads) and [one_tick_parsed](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/parsers/IEX/data/one_tick_parsed). `iex_downloads` serves as the default location for raw IEX data, while `one_tick_parsed` is the default directory for parsed data.







