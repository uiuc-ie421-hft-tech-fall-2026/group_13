# Dataloader instructions

1. First copy the code within <db> tags in example_locator.server to the client_data/config/locator.server in your OneTick installation. This tells OneTick where to load the database and it's name.
2. Now run the command: export ONE_TICK_CONFIG=/vagrant/OMD/client_data/config/one_tick_config.txt
3. Now run ./ascii_loader_daily.exe -dbname EXAMPLE_20220801 -datadate 20220801 -format /vagrant/OMD/dataloaders/format.cfg -files /vagrant/OMD/data_loaders/example_data/IEX_20220801_example.csv  . This should be able to load the file to onetick DB (you might need to navigate to the correct folder first).
4. To retrieve this data, simply run example.py contained in the `src` folder.
