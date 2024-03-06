#!/vagrant/.env BASH_PATH

#symbols = "SPY,AAPL,MSFT,AMZN,GOOGL,FB,TSLA,JPM,JNJ,V,NVDA,PG,UNH,MA,HD,PYPL,BAC,DIS,VZ,ADBE,CRM,NFLX,XOM,PFE,MRK,CMCSA,T,INTC,KO,ABT,WMT,CVX,CSCO,NKE,MCD,TMO,ABBV,BMY,ACN,ORCL,TXN,QCOM,LLY,DHR,COST,PM,AMGN,AVGO,LIN,UNP,HON,NEE,LMT,SBUX,LOW,UPS,AMT,GILD,DUK,BLK,NOW,CAT,ISRG,RTX,CHTR,AMD,FIS,FDX,ADI,TMUS,DOW,INTU,SPGI,BIIB,CVS,MO,MMM,ADP,CSX,TGT,PNC,CL,MET,BKNG,GD,SYK,MMC,CME,USB,CI,ICE,SO,PGR,AON,ECL,APD,REGN,MPC,CTAS,EQIX,GM,WBA,VRSK,D,FISV,EOG,CCI,ZTS,NEM,PAYX,DTE,WLTW,IDXX,CERN,CDNS,ANSS,MKC,RMD,SNPS,CPRT,ALXN,SWKS,OXY,MSCI,BLL,CTVA,DXCM,WEC,TROW,WST,CARR,WDAY,VFC,QRVO,WAT,NTRS,IPGP,WAB,WDC,WY,WU,NLOK,WLTW,WMB,WYNN,WRK,WEX,WYNN,XEL,XLNX,XRAY,YUM,ZBRA,ZION,ZTS"

echo "Starting download and parsing" >> download_and_parse.log
python3 src/download_and_parse.py --start-date 2023-09-08 --end-date 2023-09-08 --download-dir data/iex_downloads
echo "Finished download and parsing" >> download_and_parse.log
echo "Starting conversion to OneTick" >> download_and_parse.log
python3 src/convert_to_OneTick.py data/book_snapshots data/one_tick_parsed
echo "Finished conversion to OneTick" >> download_and_parse.log

export INSTALL_DIR=/vagrant/OMD
export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt

dbname="IEX_TRADES"
format_file="/vagrant/dataloaders/format.cfg"
echo "Loading data into OneTick" >> download_and_parse.log
echo "Using database: $dbname" >> download_and_parse.log
echo "Using format file: $format_file" >> download_and_parse.log
# Loop through each CSV file in the directory
for file in "data/one_tick_parsed"/*.csv; do
    # Check if the file exists
    if [ -f "$file" ]; then
        # Run the ascii_loader.exe on the file
        echo "Loading: data/one_tick_parsed/$file" >> download_and_parse.log
        $INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe -dbname "$dbname" -format "$format_file" -files "$file"

        # Remove the file
        echo "Removing: $file" >> download_and_parse.log
        rm "$file"
        
    fi
done

echo "Finished loading data into OneTick" >> download_and_parse.log
echo "Done"