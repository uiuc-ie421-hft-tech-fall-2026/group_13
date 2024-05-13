# OneTick Database in Lab

Copyright 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license.

This project facilitates the deployment of OneTick software on a server, automating the deployment and logging of a OneTick server on a Vagrant VM. We also support backtesting integration with Strategy studio for both Trades and Quotes.

## Project Members

* **Venkata Sai Narayana Bavisetty (Sai)**: Sai is a final year Ph.D. student at the University of Illinois. You can find Sai on [LinkedIn](https://www.linkedin.com/in/venkata-sai-narayana-bavisetty-62814476/) and [website](https://sai271828.github.io/sai/).

* **Karthik Vasu**: Karthik is a 5th year Ph.D. student at the University of Illinois Urbana Champaign. You can find Karthik on [LinkedIn](https://www.linkedin.com/in/karthikvasu/) and [website](https://www.karthikvasu.com).

* **Prathmesh Rathod**: Prathmesh is a 2nd year Master's student at the University of Illinois. You can find Prathmesh on [LinkedIn](https://www.linkedin.com/in/prathmesh-rathod/).

## Server

OneTick provides a powerful tick database for efficiently storing and accessing time series data. This section outlines how to configure the OneTick database server for market data storage and retrieval for clients. To get started, you'll need:

1. Vagrant and Virtual Box (see instructions [here](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/docs/vagrant_setup.pptx?ref_type=heads))
2. Access to the OneTick server files, available at [OneTick Software](https://ftp.onetick.com/). Note that these files require a password.
3. A license file from OneTick support.

Before diving into the setup, we briefly explain the directories and files:

- **Directories**:
  1. `dataloaders`: Contains config files for data loading into OneTick.
  2. `OMD`: Installation directory for OneTick software.
  3. `parsers`: Code for market data parsers.
  4. `data`: Stores data, with subdirectories `iex_downloads` (for raw IEX data) and `one_tick_parsed` (for parsed data).
  5. `src`: Location for OneTick queries and example queries.
  6. `tests`: Contains various tests for system functionality.
  7. `utils`: Includes the logging module source.

- **Files**:
  1. [OneTick_Server_performance.csv](\group_03_project\server\OneTick_Server_performance.csv): Details server performance across different compression types.
  2. [setup.sh](\group_03_project\server\setup.sh): Sets up the OneTick server.
  3. [.env](\group_03_project\server\.env): Contains environmental variables.
  4. [Vagrantfile](\group_03_project\server\Vagrantfile): Sets up the Linux environment required for OneTick.

### Setup

To set up this project, follow these steps:

1. Clone the repository by running the following command in your terminal:

   ```bash
   git clone git@gitlab.engr.illinois.edu:ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project.git
   ```

2. Ensure that you have Vagrant and VirtualBox installed. Refer to the [instructions](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/docs/vagrant_setup.pptx?ref_type=heads) for installation details.

3. Navigate to the directory `group_03_project/server/` in your terminal and run the following command:

   ```bash
   vagrant up
   ```

4. SSH into the VM:

   ```bash
   vagrant ssh
   ```

5. Download the server file [`one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz`](https://davidl.web.illinois.edu/dropbox/one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz) from the OneTick website and copy it to the `group_03_project/server/` folder.

6. Download the license file [`onetickdb.zip`](https://davidl.web.illinois.edu/dropbox/onetickdb.zip) and copy it to the `group_03_project/server/` folder. Refer to the OneTick documentation on how to obtain a license.

7. Run the following command to set up the OneTick Database:

   ```bash
   cd /vagrant
   ./setup.sh
   ```

This should prompt a input to configure the server as shown below:
![Alt text](image.png)

   
### Server Configuration

1. Press Enter to keep all the default options.
![Alt text](image-1.png)

2. For Site ID, use your university name (UIUC).

3. Use the default Host (onetickdb).

4. For Server Port, it is recommended to use the default. If you choose a different port, make sure it is forwarded in the Vagrantfile. The default port is 40001.

5. For Component Name, it is recommended to use the default (tick_server_1).
![Alt text](image-2.png)

6. You can add a database now by selecting option 1 or refer to the next section.
![Alt text](image-3.png)

7. To start the server, run the following command (replace `tick_server_1` with the component name from step 5):

   ```bash
   /vagrant/OMD/client_data/scripts/start_onetick_daemon.pl /vagrant/OMD/client_data/start_tick_server_1.pl
   ```

### Database Configuration

Use the following template to set up a historical database. Copy the snippet below to `/vagrant/OMD/client_data/config/locator.server` to add a database. This example adds a database named *IEX* which uses GZIP with NATIVE compression. Refer to the OneTick documentation for other compression methods.

```xml
   <db ID="IEX" SYMBOLOGY="IEX" 
       ARCHIVE_COMPRESSION_TYPE="NATIVE_PLUS_GZIP"
       TICK_TIMESTAMP_TYPE="NANOS" >
       <LOCATIONS>
           <location access_method="file" location="/vagrant/OMD/data/iex" start_time="19930101000000" end_time="20501231000000" />
       </LOCATIONS>
   </db>
```

### Downloading and Loading Data

OneTick supports automatic loading of various historical stock market data such as NASDAQ, CME, NYSE etc. However, these are not freely available. So, we use historical IEX data that is freely available at [IEX Market Data](https://iextrading.com/trading/market-data/). Currently, we support the parsing of the IEX DEEP data.


#### IEX Parser and Loader

Our [IEX Parser](server\parsers\IEX\src\iex_parser.cpp) offers several key benefits:

* **High-performance parsing**: Significantly faster than Python parsers
* **Multi-timestamp support**: Provides three timestamps for each event:
	+ **Event timestamp** (from the matching engine)
	+ **Packet send timestamp**
	+ **Packet capture timestamp**

Below we give a quick start guide and in a later section we give a detailed explanation of the source files underlying the IEX Parser.

#### Usage

- **download_parse_load.sh**: Use this script to download, parse, and load data to OneTick. Edit the database name, start date, and end date within the script. Here is a sample output:
![Alt text](image-5.png)

#### Filtering Symbols

The script can filter for only interested symbols by changing `sym.txt` and adding the interested symbols per line (leave a blank line at the end).

To parse all symbols, change to `--symbols ALL` in [`download_parse_load.sh`](/server/parsers/IEX/download_parse_load.sh).

#### Split Files

To split the parsed files by the symbol letter, change the `--split` flag in [`download_parse_load.sh`](/server/parsers/IEX/download_parse_load.sh) to `True`. This will produce 52 files, 26 for each alphabet for trades and 26 for price level updates.

#### Parsed output format

We parse two types of messages:
Certainly! Here's the Markdown block aligned:


* #### Trade Report Messages

    Trades are saved into `<date>_trd.csv`. The output looks like this:

    ```
    Packet Capture Time,Packet Send Time,Message ID,IEX Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition
    1696248274476274944,1696248274476249406,60091,1696248274475865577,T,MSFT,10,316.350000,2275739,EXTENDED_HOURS|ODD_LOT
    1696248522899780096,1696248522899762796,70817,1696248522899669709,T,AAPL,20,171.410000,2683260,EXTENDED_HOURS|ODD_LOT
    ```

* #### Price Level Updates

    Price level updates are saved as `<date>_prl.csv`. The output looks like this:

    ```
    Packet Capture Time,Packet Send Time,Message ID,IEX Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK
    1696248000327041024,1696248000326948634,45631,1696248000184809932,PRL,MSFT,348.000000,20,R,1,1
    1696249295813316096,1696249295813302703,104927,1696249295813269151,PRL,AAPL,171.130000,243,R,1,1
    ```

Before, we move the IEX parser source code, we explain the IEX-PCAP file format.
### IEX-PCAP file format

Every PCAP file begins with a global PCAP header. 
For IEX, the magic number is `d4 c3 b2 a1` and the link type is ethernet `01 00 00 00` (see [PCAP FILE SPECIFICATIONS][3]).

Following the global header, each PCAP packet has a packet header.

- **PCAP Packet Header** :
  - **Timestamp Seconds** (4 bytes): Seconds from the UNIX epoch.
  - **Timestamp Microseconds** (4 bytes): Additional microseconds.
  - **Captured Length** (4 bytes): Packet length captured.
  - **Original Length** (4 bytes): Packet length sent, usually the same as Captured length.

The packet payload structure is as follows:

- Starts with an **Ethernet frame** (14 bytes), followed by an **IPv4 frame** (20 bytes), and ends with a **UDP frame** (8 bytes).
- The payload then includes an **IEX packet header** (40 bytes) followed by the **message length** (2 bytes), and ends with the actual **IEX message**.

Below we summarize the above in a diagram.

> **Global PCAP header (24 bytes)**

> **PCAP packet header (16 bytes)**

> **Packet payload**
>
> - Ethernet frame (14 bytes)
>
> - IPv4 frame (20 bytes)
>
> - UDP frame (8 bytes)
>
> - IEX packet
>   - IEX Header (40 bytes)
>   - IEX message 1 len (2 bytes)
>   - IEX message 1
>   - IEX message 2 len (2 bytes)
>   - IEX message 2


#### Reading the First 500 Bytes from IEX DEEP File for 14 Sep 2023

1. **Global PCAP Header (24 bytes)**:
   - `d4 c3 b2 a1 | 02 00 | 04 00 | 00 00 00 00 | 00 00 00 00`
   - `ff ff 00 00 | 01 00 00 00`

2. **PCAP Packet Header**:
   - `8d ed 02 65 | 70 e5 03 00`
   - `52 00 00 00 | 52 00 00 00`
     - Indicates packet length is 82 bytes (52 in Hex).

3. **PCAP Packet payload**:

    -**Ethernet Frame**:
      - `01 00 5e 57 15 04 b8 59`
      - `9f f9 2d 53 08 00`

    -**IPv4 Frame**:
      - `45 00 00 44 00 00 00 00 40 11`
      - `c8 67 17 e2 9b 84 e9 d7 15 04`

    -**UDP Frame**:
      - `28 8a 28 8a 00 30 d4 ee`

    -**IEX Packet**:

      - **IEX Header (40 bytes)**:
        - `01 00 04 80 01 00 00 00 00 00 9e 4c 00 00`
        - `00 00 00 00 00 00 00 00 00 00 01 00 00 00 00 00`
        - `00 00 54 e0 71 c4 36 c0 84 17`
      - **No IEX Message** (Length is 0 for this packet).

7. **Second PCAP Packet**:
   - `8e ed 02 65 1f 08 04 00 52 00 00 00 52 00 00 00`
   - ... (Details similar to above, with no IEX message).

8. **Third PCAP Packet**:
   - (Details similar to above, IEX message is non trivial so we skip to that part).
   - **IEX Header (40 bytes)**:
      - `01 00 04 80 01 00 00 00 00 00 9e 4c 85 05 43 00 00 00 00 00 00 00`
      - `00 00 01 00 00 00 00 00 00 00 ae 85 ec 09 37 c0 84 17`
      - Number of messages (2 bytes) is at offset 14 (see [IEX TP SPECIFICATIONS][1]).
   - **IEX Message len (2 bytes)**:
      - `0a 00` - So message is only 10 bytes
  
   - **IEX message 1**:
      - `53 4f 1e 46 ec 09 37 c0 84 17`
      - This is the system event message (see [IEX DEEP SPECIFICATIONS][2]).
   and so on.


### IEX Parser source code

In this section, we explain the inner details of our IEX parser. Currently, we only parse Trade report messages and Price level updates. However, it is very straightforward to add other message types. Simply add the message type in [`decode_messages.cpp`](\group_03_project\server\parsers\IEX\src\decode_messages.cpp) (see [IEX DEEP SPECIFICATIONS][2])and then call the parsing function in [`iex_parser.cpp`](\group_03_project\server\parsers\IEX\src\iex_parser.cpp).



The file [`iex_parser.cpp`](\group_03_project\server\parsers\IEX\src\iex_parser.cpp) is a  C++ parser designed to efficiently extract data from DEEP pcap files provided by the Investors Exchange (IEX). Currently, it supports the parsing of:

* **Trade report messages**
* **Price level updates**

#### Compilation
To compile the program, ensure you have a C++ compiler installed (e.g., g++). Execute the following command:

```bash
g++ /vagrant/utils/logger.cpp /vagrant/parsers/IEX/src/decode_messages.cpp /vagrant/parsers/IEX/src/iex_parser.cpp -o /vagrant/parsers/IEX/src/iex_parser.out
```
This is dependent on the [`logger.cpp`](\group_03_project\server\utils\logger.cpp) file. If you do not wish to use logger, simply remove all the logging line and compile just the parser. The file [`decode_messages.cpp`](\group_03_project\server\parsers\IEX\src\decode_messages.cpp) contains the parsing schema for the trade report messages and price level updates. If you would like to parse other messages from IEX, simply add the parsing code in [`decode_messages.cpp`](\group_03_project\server\parsers\IEX\src\decode_messages.cpp) and call the function in [`iex_parser.cpp`](\group_03_project\server\parsers\IEX\src\iex_parser.cpp).

#### How to Use
To utilize the parser, furnish the input pcap file and the output CSV file as command-line arguments:

```bash
gunzip -d -c input.pcap.gz | tcpdump -r - -w - -s 0 | /vagrant/parsers/IEX/src/iex_parser.out /dev/stdin output_folder symbol
```

- input.pcap.gz: The path to the pcap.gz file containing IEX market data.
- output_folder: The path to the folder to save parsed csv files
- symbol:
            `ALL` for parsing all symbols or
            For select symbols, a path to a .txt file with each line a new symbol

#### Output

The resulting CSV file includes parsed trade reports and price level updates (see [Parser README](/group_03_project/server/parsers/IEX/README.md)). If these files become too large to manage, you can utilize iex_parser_split.cpp to divide the files based on the initial letter of the symbol.

#### Download and Parse

The `download_and_parse.py` script automates the downloading of IEX DEEPs (Depth of Book) data for a specified range of dates and symbols, parses the downloaded pcap files, and cleans the data for further analysis. The download portion relies on the `download_dates` function, which is part of the `download_iex_pcaps.py` file (see src folder).

To use this simply run:

```bash
python3 download_and_parse.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --download-dir /path/to/download/directory --symbol {symbol}
```

- --start-date: The start date for the data download range.
- --end-date: The end date for the data download range.
- --download-dir: Directory where the downloaded pcap files will be stored.
- --symbol: `ALL` for all symbols or a path to a .txt file with each line a new symbol

The `download_dates` function from `download_iex_pcaps` is **used to download pcap files**. 
To simply use this function run the following line in your python file:
```python
download_dates(download_dir, current_date_str, current_date_str, 'DEEP')
```
**After parsing**, original pcap files are **removed** to conserve space. 

## Client Setup Instructions

OneTick offers client software for connecting to the OneTick server along with tools for querying the database. This section delineates the process of configuring the OneTick client.

### Setting up the OneTick client on Linux

1. Begin by downloading the [`one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz`](https://davidl.web.illinois.edu/dropbox/one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz) file from [OneTick Software](https://ftp.onetick.com/) into the Client directory. Please note that access to this website requires a password.
2. Extract the downloaded file using the following command:
   ```bash
   tar -zxvf <file.tar.gz> -C OMD
   ```

### Verifying the Installation

1. Before proceeding, ensure that the tick server is running.
2. Set up port forwarding to the IP address hosting the Tick server using the following SSH command:
   ```bash
   ssh -p <tickserverport> -L 40001:localhost:40001 <tickserverIP>
   ```
3. To confirm the setup, execute the sample queries located in [`queries`](\group_03_project\client\OMD\queries). Adjust the database name, symbol, and dates as needed.

### Directory Structure

The Client directory comprises the following key components:

- **OMD**: This directory is where the OneTick client is installed. It contains two subdirectories:
  1. **Client_data**: Holds information related to the OneTick client, including subdirectories such as config, otqs, and scripts. The `config` directory is particularly important as it stores the locations of the tick server and the `one_tick_config.txt` file, vital for OneTick's functionality.
  2. **queries**: Contains a Python script `test.py` that can be used to verify the correct functioning of the client.



## Strategy Studio

### Strategy Studio with OneTick Connector

Strategy Studio is a platform that allows users to design, test, and implement trading strategies in financial markets. This section delineates the set up of a Strategy Studio instance in a vagrant VM with OneTick connecter installed

### Install Instructions

1. Clone this Repository.
2. Download the Strategy Studio setup files into this folder, namely

 [`Strategy_studio_ubuntu20_gcc940_server_backtesting_upgrade.3.4.0.0.tar.gz`](https://davidl.web.illinois.edu/dropbox/downloads/strategystudio/strategy_studio_ubuntu20_gcc940_server_backtesting_upgrade.3.4.0.0.tar.gz)

 [`Strategy_studio_ubuntu20_gcc940_sdk.3.4.0.0.tar.gz`](https://davidl.web.illinois.edu/dropbox/downloads/strategystudio/strategy_studio_ubuntu20_gcc940_sdk.3.4.0.0.tar.gz) 

 [`License.txt`](https://uofi.box.com/s/44g6w2naprbhr3w7k6qf2h4hy12z1fiz) 


3. Download the OneTick linux client file to this folder, namely

[`one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz`](https://davidl.web.illinois.edu/dropbox/one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz)

![Alt text](image-6.png)


4. Run `vagrant up`
5. Run `vagrant ssh` to get into the VM


### OneTick DB Connection

To configure the connection to the OneTick Server, update the IP address and port number in `OMD/client_data/config/one_tick_config.txt`. By default, we use `localhost` for the IP address and `40001` for the port. Ensure that port forwarding is set up to the IP address hosting the Tick server:

```bash
ssh -p <tickserverport> -L 40001:localhost:40001 <tickserverIP>
```

To test the connection to the DB, edit `OMD/queries/test.py` with the correct date and symbol, then run:

```bash
python3 OMD/queries/test.py
```

### SS and OneTick Connector

Edit the OneTick part of `backup_files/backtester_config.txt` for your OneTick installation. If you wish to use the default install, leave this unchanged.

To check the connection between SS and OneTick, follow these steps:

1. Clone the [OneTickSSTest](https://gitlab.engr.illinois.edu/ie497_ie597_independent_study_spring_2024/ie497_ie597_spring_2024_group_03/group_03_project) repository to `/home/vagrant/ss/sdk/RCM/StrategyStudio/examples/strategies`.

2. Edit the makefile in the test directory inside the project with the correct symbols and dates.

3. Edit `Test.cpp` as required.

4. Run the following commands:

   ```bash
   make start_server
   make create_instance
   make run_backtest
   ```

   If the connection to the DB is successful, you will see the ticks printed in the terminal.

Here's your formatted information:

## Technologies and Tools

- **Software and Libraries**: OneTick, Python, C++, Bash, RCM-X Strategy Studio
- **Virtualization Tools**: Vagrant, VirtualBox
- **Data Sources**: [IEX Market Data](https://iextrading.com/trading/market-data/)
- **Hardware Specifications**:
  - **Processor Name**: Intel(R) Xeon(R) CPU E5-2620 0 @ 2.00GHz
  - **Execution Technology**: 6 cores and 12 threads
  - **Memory Technology**: 64-bit
  - **Processor Cache**:
    - Internal L1 cache: 192 KB
    - Internal L2 cache: 1536 KB
    - Internal L3 cache: 15360 KB
  - **Memory**: 8 x 900GB WD9001BKHG-02D22 drives in RAID 5


## Team Contributions

### Venkata Sai Narayana Bavisetty - Team Leader
  - Optimized the IEX parser code for efficient performance.
  - Contributed to cleaning the codebase and added comments for readability.
  - Authored comprehensive Readme files to explain repository modules.
  - Developed a logger module for convenient logging and debugging.
  - Played a role in testing, debugging, and integrating SS for codebase stability.

### Karthik Vasu 
  - Spearheaded the development of a C++ parser for IEX data.
  - Automated downloading, parsing, and loading of IEX data with versatile scripts.
  - Debugged loading issues for seamless system functionality.
  - Optimized system performance and scalability with best practices.


### Prathmesh Rathod 
  - Automated setup of the OneTick Server to streamline processes.
  - Enhanced project clarity and navigability with detailed README files.
  - Conducted thorough code reviews and testing to identify and resolve bugs.
  - Created demo videos showcasing software capabilities and project functionality.

## References

[1]: https://assets-global.website-files.com/635ad1b3d188c10deb1ebcba/63bd4d3604199d7af121cfd3_IEX_Transport_Specification.pdf
[2]: https://assets-global.website-files.com/635ad1b3d188c10deb1ebcba/63bd4a1cb0d2bef3cbf36bcc_IEX%20DEEP%20Specification%20v1.08.pdf
[3]: https://datatracker.ietf.org/doc/html/draft-ietf-opsawg-pcap

1. [IEX-TP specifications](https://assets-global.website-files.com/635ad1b3d188c10deb1ebcba/63bd4d3604199d7af121cfd3_IEX_Transport_Specification.pdf)
2. [IEX DEEP specifications](https://assets-global.website-files.com/635ad1b3d188c10deb1ebcba/63bd4a1cb0d2bef3cbf36bcc_IEX%20DEEP%20Specification%20v1.08.pdf)
3. [PCAP file specifications](https://datatracker.ietf.org/doc/html/draft-ietf-opsawg-pcap)
4. [OneTick Academy](https://academy.onetick.com/)

## Acknowledgements

We recognize and acknowledge that the U of I System carries out its mission in its namesake state, Illinois, which includes ancestral lands of the Peoria, Kaskaskia, Piankashaw, Wea, Miami, Mascoutin, Odawa, Sauk, Mesquaki, Kickapoo, Potawatomi, Ojibwe, and Chickasaw Nations. ​We have a responsibility to acknowledge these Native Nations and to work with them as we move forward as a vibrant, inclusive institution.

We extend our gratitude to OneMarketData for granting us access to and supporting their OneTick software, and we appreciate RCM for providing access to Strategy Studio.