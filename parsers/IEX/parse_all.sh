#!/vagrant/.env BASH_PATH

#if [ -z "$PYTHON_INTERP"]; then
#       PYTHON_INTERP=pypy3
#fi

if [ -e /usr/bin/python3 ]; then
        PYTHON_INTERP=python3
fi

if [ -e /usr/bin/pypy3.7 ]; then
        PYTHON_INTERP=pypy3.7
fi

if [ -e /var/lib/snapd/snap/bin/pypy3 ]; then
        PYTHON_INTERP=pypy3
fi


for pcap in $(ls data/iex_downloads/DEEP/*gz);
do
        pcap_date=$(echo $pcap | sed -r 's/.*data_feeds_(.*)_(.*)_IEXTP.*/\1/')
	echo "PCAP_FILE=$pcap PCAP_DATE=$pcap_date"
	#gunzip -d -c $pcap | tcpdump -r - -w - -s 0 | $PYTHON_INTERP src/parse_iex_pcap.py /dev/stdin --symbols SPY
	gunzip -d -c $pcap | tcpdump -r - -w - -s 0 | $PYTHON_INTERP src/parse_iex_pcap.py /dev/stdin --symbols SPY,AAPL --trade-date $pcap_date --output-deep-books-too

done;

python3 src/convert_to_OneTick.py data/book_snapshots data/one_tick_parsed

