import sys
from datetime import timedelta
from datetime import datetime
from download_iex_pcaps import download_dates
import glob
import subprocess
import os
from pathlib import Path
from dotenv import load_dotenv
# Load environment variables from .env file
load_dotenv()
# Add the following lines to use logger.py
sys.path.append(str(Path(os.getenv('UTILS_DIR_PATH', '/vagrant'))))
from utils.logger import Log


if __name__ == "__main__":

    if len(sys.argv) < 13 or len(sys.argv) > 14:
        print(len(sys.argv))
        raise Exception("Invalid usage! --start-date <START_DATE> --end-date <END_DATE> --parsed-dir <PARSED_DIR> --dbname <DBNAME> --format-file <FORMAT_FILE> --threading-model queued:<CORES> --delete-files")
    
    if sys.argv[1] == "--start-date":
        start_date_str = sys.argv[2]
    else:
        raise Exception("invalid arguments; first parameter should be --start-date <START_DATE>")
    
    if sys.argv[3] == "--end-date":
        end_date_str = sys.argv[4]
    else:
        raise Exception("invalid arguments; second parameter should be --end-date <END_DATE>")

    if sys.argv[5] == "--parsed-dir":
        parsed_folder = sys.argv[6]
    else:
        raise Exception("invalid arguments (%s); sixth parameter should be --parsed-folder <FOLDER>" % (sys.argv[5]))

    if sys.argv[7] == "--dbname":
        dbname = sys.argv[8]
    else:
        raise Exception("invalid arguments (%s); fourth parameter should be --dbname <DBNAME>" % (sys.argv[7]))
    
    if sys.argv[9] == "--format-file":
        format_file = sys.argv[10]
    else:
        raise Exception("invalid arguments (%s); fifth parameter should be --format-file <FORMAT_FILE>" % (sys.argv[9]))

    
    if sys.argv[11] == "--threading-model":
        threading_model = sys.argv[12]
    else:
        raise Exception("invalid arguments (%s); seventh parameter should be --threading-model queued:<CORES>" % (sys.argv[11]))
    
    if len(sys.argv) == 14 and sys.argv[13] == "--delete-files":
        delete_files = True
    else:
        delete_files = False

    print("Dumping command line arguments: ")
    for count, arg in enumerate(sys.argv):
        print("\t", count, arg)

    install_dir = os.getenv("INSTALL_DIR")
    config_dir = os.path.join(install_dir,"client_data","config","one_tick_config.txt")

    

    subprocess.run(f"export INSTALL_DIR={install_dir}", shell=True)
    subprocess.run(f"export ONE_TICK_CONFIG={config_dir}", shell=True)

    start_date = datetime.strptime(start_date_str, "%Y-%m-%d")
    end_date = datetime.strptime(end_date_str, "%Y-%m-%d")
    
    #initialize logger
    logger = Log()

    logger.write(f"Loading data from {start_date_str} to {end_date_str}\n")
    logger.write(f"Database: {dbname}\n")

    # Loop through every .txt file in the parsed_folder
    for file_path in glob.glob(os.path.join(parsed_folder , "*.txt")):
        # Extract the date from the file name
        date_str = file_path.split("/")[-1].split(".")[0]
        date = datetime.strptime(date_str, "%Y%m%d")

        if date >= start_date and date <= end_date:

            print(f"Loading: {file_path}")
            
            logger.write(f"Loading: {file_path}\n")
            command =f"$INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe -dbname {dbname} -append -format {format_file} -files @{file_path} -threading_model {threading_model}"
            #subprocess.run(command, shell=True)

            if delete_files:

                logger.write(f"Removing files from: {date_str}\n")

                with open(file_path, "r") as f:
                    for line in f:

                        os.remove(line.strip())
                        



                os.remove(file_path)

    logger.write("Data loading complete\n")