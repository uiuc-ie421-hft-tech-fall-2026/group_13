import sys
from datetime import timedelta
from datetime import datetime
from download_iex_pcaps import download_dates
import glob
import subprocess
from parse_compressed_iex_pcap import parse_compressed_pcap

if __name__ == "__main__":

    if len(sys.argv) != 7:
        raise Exception("Invalid usage! need to specify startdate, enddate, and output dir")
    
    print("Dumping command line arguments: ")
    for count, arg in enumerate(sys.argv):
        print("\t", count, arg)
    
    if sys.argv[1] == "--start-date":
        start_date_str = sys.argv[2]
    else:
        raise Exception("invalid arguments; first parameter should be --start-date <START_DATE>")
    
    if sys.argv[3] == "--end-date":
        end_date_str = sys.argv[4]
    else:
        raise Exception("invalid arguments; second parameter should be --end-date <END_DATE>")
    
    if sys.argv[5] == "--download-dir":
        download_dir = sys.argv[6]
    else:
        raise Exception("invalid arguments (%s); third parameter should be --download-dir <DOWNLOAD_DIR>" % (sys.argv[5]))
    
    #if sys.argv[7] == "--symbols":
    #    symbols = sys.argv[8]
    #else:
    #    raise Exception("invalid arguments; first parameter should be --start-date <START_DATE>")
    
    # Convert start and end date strings to datetime objects
    start_date = datetime.strptime(start_date_str, "%Y-%m-%d")
    end_date = datetime.strptime(end_date_str, "%Y-%m-%d")



    # Set the symbols
    symbols = "SPY,AAPL,MSFT,AMZN,GOOGL,FB,TSLA,JPM,JNJ,V,NVDA,PG,UNH,MA,HD,PYPL,BAC,DIS,VZ,ADBE,CRM,NFLX,XOM,PFE,MRK,CMCSA,T,INTC,KO,ABT,WMT,CVX,CSCO,NKE,MCD,TMO,ABBV,BMY,ACN,ORCL,TXN,QCOM,LLY,DHR,COST,PM,AMGN,AVGO,LIN,UNP,HON,NEE,LMT,SBUX,LOW,UPS,AMT,GILD,DUK,BLK,NOW,CAT,ISRG,RTX,CHTR,AMD,FIS,FDX,ADI,TMUS,DOW,INTU,SPGI,BIIB,CVS,MO,MMM,ADP,CSX,TGT,PNC,CL,MET,BKNG,GD,SYK,MMC,CME,USB,CI,ICE,SO,PGR,AON,ECL,APD,REGN,MPC,CTAS,EQIX,GM,WBA,VRSK,D,FISV,EOG,CCI,ZTS,NEM,PAYX,DTE,WLTW,IDXX,CERN,CDNS,ANSS,MKC,RMD,SNPS,CPRT,ALXN,SWKS,OXY,MSCI,BLL,CTVA,DXCM,WEC,TROW,WST,CARR,WDAY,VFC,QRVO,WAT,NTRS,IPGP,WAB,WDC,WY,WU,NLOK,WLTW,WMB,WYNN,WRK,WEX,WYNN,XEL,XLNX,XRAY,YUM,ZBRA,ZION,ZTS"
    with open("download_and_parse.log", "a") as log_file:
        log_file.write(f"Symbols of interest: {symbols}\n")

    # Python interpreter to run the script
    PYTHON_INTERPRETER = "pypy3"



    # Iterate over each day between start and end date
    current_date = start_date
    while current_date <= end_date:
        # Convert current date to string in format YYYY-MM-DD
        current_date_str = current_date.strftime("%Y-%m-%d")
        current_date_str_2 = current_date.strftime("%Y%m%d")

        # Write the current date to the log file
        with open("download_and_parse.log", "a") as log_file:
            log_file.write(f"Downloading IEX DEEPs data from date: {current_date_str}\n")

        # Call download_dates function for current date
        download_dates(download_dir, current_date_str, current_date_str, 'DEEP')

        # Define the file pattern to search for
        file_pattern = f"data_feeds_{current_date_str_2}_{current_date_str_2}_IEXTP1_DEEP1.0.pcap.gz"

        # Search for files that match the pattern in the download directory
        matching_files = glob.glob(f"{download_dir}/DEEP/{file_pattern}")

        for file_path in matching_files:
            # Parse the pcap file
            with open("download_and_parse.log", "a") as log_file:
                log_file.write(f"Parsing file: {file_path}\n")
            
            
            command2 =f"gunzip -d -c {file_path} | tcpdump -r - -w - -s 0 | /vagrant/a.out /dev/stdin /vagrant/parsers/IEX/data/one_tick_parsed/{current_date_str_2}_trades.csv"
            subprocess.run(command2, shell=True)
            

            #Remove the file
            print(f"Removing file: {file_path}")
            with open("download_and_parse.log", "a") as log_file:
                log_file.write(f"Removing file: {file_path}\n")
            command = f"rm -f {file_path}"
            subprocess.run(command, shell=True)

        # Remove all files in data/book_snapshots/*book_snapshot.csv.gz
        book_snapshot_files = glob.glob("data/book_snapshots/*book_updates.csv.gz")
        for file_path in book_snapshot_files:
            print(f"Removing file: {file_path}")
            with open("download_and_parse.log", "a") as log_file:
                log_file.write(f"Removing file: {file_path}\n")
            command = f"rm -f {file_path}"
            subprocess.run(command, shell=True)

        # Remove all files ending with .txt.gz in data/text_tick_data
        text_tick_data_files = glob.glob("data/text_tick_data/*.txt.gz")
        for file_path in text_tick_data_files:
            print(f"Removing file: {file_path}")
            with open("download_and_parse.log", "a") as log_file:
                log_file.write(f"Removing file: {file_path}\n")
            command = f"rm -f {file_path}"
            subprocess.run(command, shell=True)
        
        # Increment current date by one day
        current_date += timedelta(days=1)

