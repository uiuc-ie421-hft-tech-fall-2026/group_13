# OneTick Dataloader Instructions

## Creating an Empty Database
1. Set the installation directory by running: `export INSTALL_DIR=/vagrant/OMD` (Replace with the actual directory where OneTick is installed).
2. Execute: `$INSTALL_DIR/one_market_data/one_tick/setup/setup.pl`.
3. Follow the instructions to add a new database.

Note: this creates a DB which only uses NATIVE compression. Add the following snippet to `/vagrant/OMD/client_data/config/locator.server` to get GZIP compression additionally

```
<db ID="IEX" SYMBOLOGY="IEX" 
ARCHIVE_COMPRESSION_TYPE=NATIVE_PLUS_GZIP
TICK_TIMESTAMP_TYPE="NANOS" >
<LOCATIONS>
<location access_method="file" location="/vagrant/OMD/data/iex" start_time="19930101000000" end_time="20501231000000" />
</LOCATIONS>
</db>
```



## Loading Data from a CSV File
1. Set the OneTick configuration file location: `export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt` (Default location).
2. Run: `$INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe -dbname <your_db_name> -datadate <date> -format <path_to_format_file> -files <path_to_csv_file>`.
3. For instructions on how to write the format file see [OneTick_dataloader_tutorial](https://academy.onetick.com/loading-data-from-text-csv-files/1348864).

## Using Example Data
If you don't have your own data and want to explore how OneTick works, follow these steps to load the example file:

1. Copy the code within `<db>` tags from `example_locator.server` to `client_data/config/locator.server` in your OneTick installation. This specifies where to load the database and its name.
2. Set the OneTick configuration: `export ONE_TICK_CONFIG=/vagrant/OMD/client_data/config/one_tick_config.txt`.
3. Run: `/vagrant/OMD/one_market_data/one_tick/bin/ascii_loader_daily.exe -dbname IEX -datadate 20231002 -format /vagrant/dataloaders/format.cfg -files /vagrant/dataloaders/example_data/IEX_20231002_trd.csv`.
4. This should load the file into the OneTick DB (you might need to navigate to the correct folder first). Happy data loading! 🚀📊
5. To retrieve this data, simply run example.py contained in the [`src`](\group_03_project\server\src) folder.
