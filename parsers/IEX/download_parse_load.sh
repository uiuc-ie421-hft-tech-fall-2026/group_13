#!/vagrant/.env BASH_PATH

# Load the .env file
source /vagrant/.env

# It loads these environment variables:
# - BASH_LOGGER is the path to the logger.sh script
# - DOWNLOAD_AND_PARSE is the path to the download_and_parse.py script
# - IEX_DOWNLOADS is the path to the directory where the downloaded files will be saved
# - ONE_TICK_PARSED is the path to the directory where the parsed files will be saved
# - INSTALL_DIR is the path to the OneTick installation directory
# - ONE_TICK_CONFIG is the path to the OneTick configuration file
# - ASCII_LOADER is the path to the ascii_loader.exe file
# - FORMAT_FILE is the path to the OneTick format file that will be used to load the data


# Set start and end dates
start_date="2023-10-02"
end_date="2023-10-03"

$BASH_LOGGER "Starting download and parsing"
python3 $DOWNLOAD_AND_PARSE --start-date "$start_date" --end-date "$end_date" --download-dir $IEX_DOWNLOADS --symbol sym.txt --split False
$BASH_LOGGER "Finished download and parsing" 

# Export necessary environment variables
export INSTALL_DIR=$INSTALL_DIR
export ONE_TICK_CONFIG=$ONE_TICK_CONFIG

# Set database name and format file
dbname="IEX"
format_file=$FORMAT_FILE

$BASH_LOGGER "Loading data into OneTick" 
$BASH_LOGGER "Using database: $dbname" 
$BASH_LOGGER "Using format file: $format_file" 


python3 $LOAD --start-date "$start_date" --end-date "$end_date" --parsed-dir $ONE_TICK_PARSED --dbname "$dbname" --format-file "$format_file" --threading-model queued:2



$BASH_LOGGER "Finished loading data into OneTick" 
$BASH_LOGGER "Done"
