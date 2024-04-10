import sys
import os
from datetime import timedelta, datetime
from download_iex_pcaps import download_dates
import glob
import subprocess
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Add the following lines to use logger.py
sys.path.append(str(Path(os.getenv('UTILS_DIR_PATH', '/vagrant'))))
from utils.logger import Log

if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise Exception("Invalid usage! Need to specify startdate, enddate, and output dir")
    
    print("Dumping command line arguments:")
    for count, arg in enumerate(sys.argv):
        print("\t", count, arg)
    
    if sys.argv[1] == "--start-date":
        start_date_str = sys.argv[2]
    else:
        raise Exception("Invalid arguments; first parameter should be --start-date <START_DATE>")
    
    if sys.argv[3] == "--end-date":
        end_date_str = sys.argv[4]
    else:
        raise Exception("Invalid arguments; second parameter should be --end-date <END_DATE>")
    
    if sys.argv[5] == "--download-dir":
        download_dir = sys.argv[6]
    else:
        raise Exception("Invalid arguments (%s); third parameter should be --download-dir <DOWNLOAD_DIR>" % (sys.argv[5]))
    
    # Convert start and end date strings to datetime objects
    start_date = datetime.strptime(start_date_str, "%Y-%m-%d")
    end_date = datetime.strptime(end_date_str, "%Y-%m-%d")
    
    # Initialize logger
    logger = Log()

    # Iterate over each day between start and end date
    current_date = start_date
    while current_date <= end_date:
        # Convert current date to string in format YYYY-MM-DD
        current_date_str = current_date.strftime("%Y-%m-%d")
        current_date_str_2 = current_date.strftime("%Y%m%d")

        # Write the current date to the log file
        logger.write(f"Downloading IEX DEEPs data from date: {current_date_str}\n")

        # Call download_dates function for current date
        download_dates(download_dir, current_date_str, current_date_str, 'DEEP')

        # Define the file pattern to search for
        file_pattern = f"data_feeds_{current_date_str_2}_{current_date_str_2}_IEXTP1_DEEP1.0.pcap.gz"

        # Search for files that match the pattern in the download directory
        matching_files = glob.glob(f"{download_dir}/DEEP/{file_pattern}")

        for file_path in matching_files:
            # Parse the pcap file
            logger.write(f"Parsing file: {file_path}\n")
            IEX_PARSER = os.getenv('IEX_PARSER', '/vagrant/parsers/IEX/src/iex_parser.out')
            ONE_TICK_PARSED= os.getenv('ONE_TICK_PARSED', '/vagrant/parsers/IEX/data/one_tick_parsed')
            command2 =f"gunzip -d -c {file_path} | tcpdump -r - -w - -s 0 | {IEX_PARSER} /dev/stdin {ONE_TICK_PARSED}/{current_date_str_2}"
            subprocess.run(command2, shell=True)

            # Remove the file
            print(f"Removing file: {file_path}")
            logger.write(f"Removing file: {file_path}\n")
            command = f"rm -f {file_path}"
            subprocess.run(command, shell=True)

        # Increment current date by one day
        current_date += timedelta(days=1)
