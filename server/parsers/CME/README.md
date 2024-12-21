# CME-PCAP-Decoder
Parsing CME pcaps:
Navigate to `parsers/CME/CME_parser_with_headers/mktdata` for finalized CME parser.

Loading Data into OneTick: 
Use this command needed to generate the ir-file for the script:

`java -D"sbe.output.dir"= /vagrant/parsers/CME -D"sbe.generate.ir"=true -jar <replace with path to latest sbe-all.jar> <message-declarations-file.xml>`

Ensure you have the SBE-tool downloaded from the official GitHub and use that to generate the needed ir-file.

Run process_and_load.sh to process and load extracted pcaps from CME into OneTick. Make sure to update the FILE_LIST and INPUT_DIR variables in the script as needed as well as the date in the native loader command to ensure the data is properly imported into OneTick.
