#!/bin/bash
echo "Beginning preprocessing"

#Directories containing extracted pcaps
INPUT_DIR="/vagrant/parsers/CME/Data"
FILE_LIST="fileList2.txt"
counter=0;

# Pass files through preprocessor
for pcap_file in "$INPUT_DIR"/*.pcap; do
	filename=$(basename "$pcap_file")
	echo "Processing pcap: $filename"
	/vagrant/OMD/one_market_data/one_tick/bin/pcap_decoder.exe -input_file $pcap_file -output_file /vagrant/parsers/CME/fullDay/fullDayExtracted/processed$counter -packets_type udp
	((counter++)) 
done

echo "Finished preprocessing"
echo "Beginning loading"

# Clear file list to avoid overlap
: > "$FILE_LIST"
# GZIP files to pass them to the loader command later, append their names to file list
for file in $(ls "$INPUT_DIR"/*.omd_pcap | sort -V); do
	filename=$(basename "$file")
	echo "File: $filename"
	gzip -k -6 "$file"
	echo "$file.gz" >> "$FILE_LIST"
done

echo "Running CME native loader"

/vagrant/OMD/one_market_data/one_tick/bin/cme_mdp_loader_daily.exe -dbname CME -datadate 20230716 -input_format mdp3_pcap -ir_files /vagrant/parsers/CME/Data/templates_FixBinary_v12.sbeir -input_files @/vagrant/parsers/CME/Data/"$FILE_LIST"
