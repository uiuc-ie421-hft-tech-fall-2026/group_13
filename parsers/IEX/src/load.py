import sys
import os
from datetime import timedelta, datetime
from download_iex_pcaps import download_dates
import glob
import subprocess
from pathlib import Path
import argparse
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Add the following lines to use logger.py
sys.path.append(str(Path(os.getenv('UTILS_DIR_PATH', '/vagrant'))))
from utils.logger import Log

if __name__ == "__main__":
    
    def valid_date(s):
        try:
            datetime.strptime(s, "%Y-%m-%d")
        except ValueError:
            raise argparse.ArgumentTypeError("Invalid date format. Use YYYY-MM-DD.")
        return s
    parser = argparse.ArgumentParser(description='Process the input arguments')
    parser.add_argument('--start-date', type=valid_date, help='Start date', required=True)
    parser.add_argument('--end-date', type=valid_date, help='End date', required=True)
    parser.add_argument('--parsed-dir', type=str, help='Parsed directory', required=True)
    parser.add_argument('--dbname', type=str, help='Database name', required=True)
    parser.add_argument('--format-file', type=str, help='Format file', required=True)
    parser.add_argument('--threading-model', type=str, help='Threading model', required=True)
    parser.add_argument('--delete-files', action='store_true', help='Delete files', default=False)

    args = parser.parse_args()

    

    # You can access the arguments as attributes of the args object
    start_date_str = args.start_date
    end_date_str = args.end_date
    parsed_folder = args.parsed_dir
    dbname = args.dbname
    format_file = args.format_file
    threading_model = args.threading_model
    delete_files = args.delete_files


    print("Dumping command line arguments:")
    for arg_name, arg_value in vars(args).items():
        print("\t", arg_name, arg_value)

    install_dir = os.getenv("INSTALL_DIR")
    config_dir = os.path.join(install_dir, "client_data", "config", "one_tick_config.txt")
    ASCII_LOADER = os.getenv("ASCII_LOADER")

    subprocess.run(f"export INSTALL_DIR={install_dir}", shell=True)
    subprocess.run(f"export ONE_TICK_CONFIG={config_dir}", shell=True)

    start_date = datetime.strptime(start_date_str, "%Y-%m-%d")
    end_date = datetime.strptime(end_date_str, "%Y-%m-%d")
    
    # Initialize logger
    logger = Log()

    logger.write(f"Loading data from {start_date_str} to {end_date_str}\n")
    logger.write(f"Database: {dbname}\n")

    # Loop through every .txt file in the parsed_folder
    for file_path in glob.glob(os.path.join(parsed_folder, "*.txt")):
        # Extract the date from the file name
        date_str = file_path.split("/")[-1].split(".")[0]
        date = datetime.strptime(date_str, "%Y%m%d")

        if date >= start_date and date <= end_date:
            print(f"Loading: {file_path}")
            logger.write(f"Loading: {file_path}\n")
            command = f"{ASCII_LOADER} -dbname {dbname} -append -format {format_file} -files @{file_path} -threading_model {threading_model}"
            # subprocess.run(command, shell=True)

            if delete_files:
                logger.write(f"Removing files from: {date_str}\n")
                with open(file_path, "r") as f:
                    for line in f:
                        os.remove(line.strip())
                os.remove(file_path)

    logger.write("Data loading complete\n")
