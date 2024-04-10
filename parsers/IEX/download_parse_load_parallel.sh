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

$BASH_LOGGER "Starting download and parsing"
python3 $DOWNLOAD_AND_PARSE --start-date 2023-09-14 --end-date 2023-09-14 --download-dir $IEX_DOWNLOADS &
python3 $DOWNLOAD_AND_PARSE --start-date 2023-09-15 --end-date 2023-09-15 --download-dir $IEX_DOWNLOADS &
wait
$BASH_LOGGER "Finished download and parsing"

# Exports needed to run ASCII_LOADER
export INSTALL_DIR=$INSTALL_DIR
export ONE_TICK_CONFIG=$ONE_TICK_CONFIG

# Database name as defined in the server.locator file
dbname="IEX_TRADES"
format_file=$FORMAT_FILE

$BASH_LOGGER "Loading data into OneTick"
$BASH_LOGGER "Using database: $dbname"
$BASH_LOGGER "Using format file: $format_file"
# Loop through each CSV file in the directory
for file in $ONE_TICK_PARSED/*.csv; do
    # Check if the file exists
    if [ -f "$file" ]; then
        # Run the ascii_loader.exe on the file
        $BASH_LOGGER "Loading: $file"
        $ASCII_LOADER -dbname "$dbname" -format "$format_file" -files "$file" -threading_model queued:2
    fi
done

$BASH_LOGGER "Finished loading data into OneTick"
$BASH_LOGGER "Done"
