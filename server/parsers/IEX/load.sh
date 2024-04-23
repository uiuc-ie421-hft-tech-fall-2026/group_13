#!/vagrant/.env BASH_PATH

# Load the .env file
source /vagrant/.env
# This loads the following environment variables:
# - LOAD is the path to the load.py script
# - ONE_TICK_PARSED is the path to the directory where the parsed files are saved
# - INSTALL_DIR is the path to the OneTick installation directory
# - ONE_TICK_CONFIG is the path to the OneTick configuration file
# Export environment variables
export INSTALL_DIR=$INSTALL_DIR
export ONE_TICK_CONFIG=$ONE_TICK_CONFIG

# Set database name and format file
dbname="IEX_TRADES"
format_file=$FORMAT_FILE

# Set start and end dates
start_date="2023-10-02"
end_date="2023-10-03"

# Run the python script
python3 $LOAD --start-date "$start_date" --end-date "$end_date" --parsed-dir $ONE_TICK_PARSED --dbname "$dbname" --format-file "$format_file" --threading-model queued:2
