#!/vagrant/.env BASH_PATH
python3 src/download_and_parse.py --start-date 2024-02-27 --end-date 2024-02-28 --download-dir data/iex_downloads
python3 src/convert_to_OneTick.py data/book_snapshots data/one_tick_parsed
