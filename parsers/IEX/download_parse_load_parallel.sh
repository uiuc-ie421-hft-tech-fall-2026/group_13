#!/vagrant/.env BASH_PATH
source /vagrant/.env

# BASH_LOGGER is the path to the logger.sh script


$BASH_LOGGER "Starting download and parsing"
python3 $DOWNLOAD_AND_PARSE --start-date 2023-09-14 --end-date 2023-09-14 --download-dir $IEX_DOWNLOADS &
python3 $DOWNLOAD_AND_PARSE --start-date 2023-09-15 --end-date 2023-09-15 --download-dir $IEX_DOWNLOADS &
wait
$BASH_LOGGER "Finished download and parsing" 


export INSTALL_DIR=$INSTALL_DIR
export ONE_TICK_CONFIG=$ONE_TICK_CONFIG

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
