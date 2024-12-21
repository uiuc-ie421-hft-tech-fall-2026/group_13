## OneTick Database in Lab

© 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license.

This project facilitates the deployment of OneTick software on a virtual machine (VM). It automates the deployment and logging of a OneTick server on a Vagrant VM. Currently, it supports the integration of historical IEX and CME data.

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

### Server Configuration

1. Press Enter to keep all the default options.

2. For Site ID, use your university name (UIUC).

3. Use the default Host (onetickdb).

4. For Server Port, it is recommended to use the default. If you choose a different port, make sure it is forwarded in the Vagrantfile. The default port is 40001.

5. For Component Name, it is recommended to use the default (tick_server_1).

6. You can add a database now by selecting option 1 or refer to the next section.

7. To start the server, run the following command (replace `tick_server_1` with the component name from step 5):

   ```bash
   /vagrant/OMD/client_data/scripts/start_onetick_daemon.pl /vagrant/OMD/client_data/start_tick_server_1.pl
   ```

### Database Configuration

Use the following template to set up a historical database. Copy the snippet below to `/vagrant/OMD/client_data/config/locator.server` to add a database. This example adds a database named *IEX* which uses GZIP with NATIVE compression. The example below adds a database named *CME*. Refer to the OneTick documentation for other compression methods and more details regarding database setup.

```xml
   <db ID="IEX" SYMBOLOGY="IEX" 
       ARCHIVE_COMPRESSION_TYPE="NATIVE_PLUS_GZIP"
       TICK_TIMESTAMP_TYPE="NANOS" >
       <LOCATIONS>
           <location access_method="file" location="/vagrant/OMD/data/iex" start_time="19930101000000" end_time="20501231000000" />
       </LOCATIONS>
   </db>
```

```xml
   <db ID="CME" SYMBOLOGY="TICKER_CME" ARCHIVE_COMPRESSION_TYPE="NATIVE_PLUS_GZIP" TICK_TIMESTAMP_TYPE="NANOS">
      <locations>
         <location access_method="file" location="/vagrant/parsers/CME/Data" start_time="19930101000000" end_time="20151025000000" DAY_BOUNDARY_TZ="CST6CDT" DAY_BOUNDARY_OFFSET_HHMMSS="-73000" />
         <location access_method="file" location="/vagrant/parsers/CME/Data" start_time="20151025000000" end_time="20301231000000" DAY_BOUNDARY_TZ="CST6CDT" DAY_BOUNDARY_OFFSET_HHMMSS="-071500" TICK_TIMESTAMP_TYPE="NANOS" />
      </locations>
   </db>
```
### Downloading and Loading Data

#### IEX Data

Downloading, parsing, and loading instructions for IEX data are stored in `parser/IEX`.

#### CME Data

Download the data from Databento to get example data. Parsing and loading instructions are in `parsers/CME`.

#### NYSE Data

Download the data from Databento to get example data. Parser located in `parsers/NYSE`.

#### NASDAQ Data

Download the data from Databento to get example data. Parser located in `parsers/universal/src/exchanges/nasdaq`.

#### Universal Parser - For Supported Exchanges

Download the data from Databento to get example data. Look at the parser located in `parsers/universal/src/exchanges` and run `main.cpp`. Example usage in `main.cpp` itself.

#### Text Files

Use `/vagrant/OMD/one_market_data/one_tick/bin/ascii_loader_daily.exe` to load daily data. Refer to `/vagrant/dataloaders/` for examples of the format file required and for example text data.

Note that this script can load multiple symbols, tick types from a single or multiple files. It has features for multi-threaded workloads. Refer to the OneTick documentation for further information.

