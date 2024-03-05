#!/vagrant/.env BASH_PATH

python3 src/download_and_parse.py --start-date 2023-09-01 --end-date 2023-09-30 --download-dir data/iex_downloads
python3 src/convert_to_OneTick.py data/book_snapshots data/one_tick_parsed

export INSTALL_DIR=/vagrant/OMD
export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt

dbname="IEX_TRADES"
format_file="/vagrant/dataloaders/format.cfg"

# Loop through each CSV file in the directory
for file in "data/one_tick_parsed"/*.csv; do
    # Check if the file exists
    if [ -f "$file" ]; then
        # Run the ascii_loader.exe on the file
        echo "Loading: data/one_tick_parsed/$file"
        $INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe -dbname "$dbname" -format "$format_file" -files "$file"

        # Remove the file
        echo "Removing: $file"
        rm "$file"
        
    fi
done