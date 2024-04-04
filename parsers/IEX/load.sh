#!/vagrant/.env BASH_PATH

export INSTALL_DIR=/vagrant/OMD
export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt

dbname="IEX_TRADES_2"
format_file="/vagrant/dataloaders/format.cfg"

start_date="2023-10-02"
end_date="2023-10-03"

python3 /vagrant/parsers/IEX/src/load.py --start-date "$start_date" --end-date "$end_date" --parsed-dir /vagrant/parsers/IEX/data/one_tick_parsed --dbname "$dbname" --format-file "$format_file" --threading-model queued:2