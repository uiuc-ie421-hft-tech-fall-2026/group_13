# OneTick Database in Lab

Copyright 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license.

This project facilitates the deployment of OneTick software on a server, automating the deployment and logging of a OneTick server on a Vagrant VM. Currently, the project supports the integration of historical IEX data.

## Project Members

* **Venkata Sai Narayana Bavisetty (Sai)**: Sai is a final year Ph.D. student at the University of Illinois. You can find Sai on [LinkedIn](https://www.linkedin.com/in/venkata-sai-narayana-bavisetty-62814476/) and [website](https://sai271828.github.io/sai/).

* **Karthik Vasu**: Karthik is a 5th year Ph.D. student at the University of Illinois Urbana Champaign. You can find Karthik on [LinkedIn](https://www.linkedin.com/in/karthikvasu/) and [website](https://www.karthikvasu.com).

* **Prathmesh Rathod**: Prathmesh is a 2nd year Master's student at the University of Illinois. You can find Prathmesh on [LinkedIn](https://www.linkedin.com/in/prathmesh-rathod/).

## Server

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

5. Download the server file `one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz` from the OneTick website and copy it to the `group_03_project/server/` folder.

6. Download the license file `onetickdb.zip` and copy it to the `group_03_project/server/` folder. Refer to the OneTick documentation on how to obtain a license.

7. Run the following command to set up the OneTick Database:

   ```bash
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

#### IEX Data

Downloading, parsing, and loading instructions for IEX data are stored in `parser/IEX`.

#### Text Files

Use `/vagrant/OMD/one_market_data/one_tick/bin/ascii_loader_daily.exe` to load daily data. Refer to `/vagrant/dataloaders/` for examples of the format file required and for example text data.

Note that this script can load multiple symbols, tick types from a single or multiple files. It has features for multi-threaded workloads. Refer to the OneTick documentation for further information.

## Client

# OneTick client Linux setup

Download the client .tar .gz file from OneTick website. Run 

`tar -zxvf <file.tar.gz> -C OMD`

# Strategy Studio connector

Copy the following test to the `backtester_config.txt` in strategy studio

```
BACKTEST_SOURCE=OneTick
ONE_TICK_CONFIG_DIR=/home/vagrant/oneTickClient/OMD/client_data/config/one_tick_config.txt
ONE_TICK_TABLE_NAME=IEX
ONE_TICK_TICK_TYPES=T,PRL
```

## Strategy Studio

# Strategy Studio with OneTick Connector

This folder sets up a Strategy Studio instance in a vagrant VM with OneTick connecter installed

## Install Instructions

1. Clone this Repository.
2. Download the Strategy Studio setup files into this folder, namely
```
strategy_studio_ubuntu20_gcc940_server_backtesting_upgrade.3.4.0.0.tar.gz
strategy_studio_ubuntu20_gcc940_sdk.3.4.0.0.tar.gz
license.txt
```
3. Download the OneTick linux client file to this folder, namely
```
one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz
```
4. Run `vagrant up`
5. Run `vagrant ssh` to get into the VM

## Installation Configuration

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

## Technologies and Tools

- **Software and Libraries**: OneTick, Python, C++, Bash, RCM-X Strategy Studio
- **Virtualization Tools**: Vagrant, VirtualBox
- **Hardware**: HFT lab Machine 08; Machine Specifications: 6TB of space spread across eight 900GB hard drives configured in RAID6 format
- **CI/CD Tools**: (Specific tools to be decided)
- **Data Sources**: IEX data, OneTick SIP data

# Team Contributions

## Venkata Sai Narayana Bavisetty (Sai) - Team Leader
- **Responsibilities**:
    - Contribute to coding efforts across the project.
    - Develop and execute queries for the OneTick database.
    - Lead the creation and maintenance of project documentation.
    - Engage in data collection (DC) and modeling to support project objectives.
    - Act as the primary maintainer, coding leader, and coordinator for the project, ensuring seamless communication and integration of work across the team.

## Karthik Vasu
- **Responsibilities**:
    - Contribute to coding efforts, with a focus on robustness and efficiency.
    - Develop and execute queries for the OneTick database, ensuring accurate and timely data retrieval.
    - Participate in the creation of project documentation, including technical guides and user manuals.
    - Engage in data collection and modeling to enhance the project's analytical capabilities.

## Prathmesh Rathod
- **Responsibilities**:
    - Specialize in managing and optimizing the OneTick database, ensuring its performance and reliability for the project's needs.
    - Contribute to coding efforts, particularly in database interaction and data processing scripts.
    - Assist in the development and maintenance of project documentation, focusing on database management and operation sections.
    - Play a key role in data collection and analysis, utilizing the OneTick database's capabilities to support project objectives.



