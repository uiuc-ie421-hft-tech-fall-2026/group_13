## OneTick Database in Lab
Copyright 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license

This project helps deploy OneTick software on a VM.
In particular, completely automates the deployment and logging of a OneTick server on a Vagrant VM.
Currently, we support the integration of the historical IEX data.

## Setup

To set up this project, follow these steps:

1) Clone the repository by running the following command in your terminal:
```git clone git@gitlab.engr.illinois.edu:ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project.git```

2) Ensure that you have Vagrant and VirtualBox installed. Refer to the [instructions](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/docs/vagrant_setup.pptx?ref_type=heads) for installation details.

3) Navigate to the directory `group_03_project/server/` in your terminal and run the following command:
```vagrant up```

4) Now ssh into the VM
```vagrant ssh```

5) Download the server file `one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz` from OneTick website and copy it to the `group_03_project/server/` folder.

6) Download the license file `onetickdb.zip` and copy it to the `group_03_project/server/` folder. Refer to OneTick docs on how to obtain a license.

6) Run the following command to setup the OneTick Database:
```./setup.sh```

## Server configuration

1) Click enter to keep all the default options

2) Site id: Use your university name (UIUC)

3) Host: Use default (onetickdb)

4) Server port: Recommended to use default, else make sure the port is forwarded in the Vagrantfile. Default 40001

5) Component name: Recommended to use default (tick_server_1)

6) You can add a database now by following option 1 or look at the next section

7) To start the server run (change `tick_server_1` to the component name from step 5)
```
/vagrant/OMD/client_data/scripts/start_onetick_daemon.pl /vagrant/OMD/client_data/start_tick_server_1.pl
```

## Database configuration

Use this as a template to setup a historical database. Copy the following snippet to `/vagrant/OMD/client_data/config/locator.server` to add a database. This adds a database named *IEX* which uses GZIP with NATIVE compression. Refer to OneTick docs for other compression methods.

```
<db ID="IEX" SYMBOLOGY="IEX" 
ARCHIVE_COMPRESSION_TYPE=NATIVE_PLUS_GZIP
TICK_TIMESTAMP_TYPE="NANOS" >
<LOCATIONS>
<location access_method="file" location="/vagrant/OMD/data/iex" start_time="19930101000000" end_time="20501231000000" />
</LOCATIONS>
</db>
```

## Downloading and loading data

### IEX data

Downloading, parsing and loading instructions for IEX data is stored in `parser/IEX`

### Text files

Use `/vagrant/OMD/one_market_data/one_tick/bin/ascii_loader_daily.exe` to load daily data. Refer `/vagrant/dataloaders/` for examples of format file required and for example text data

Note that this script can load multiple symbols, tick types from a single or multiple files. It has feature for multi threaded workloads. Refer to the OneTick docs for further information.