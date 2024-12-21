# CME-PCAP-Decoder
CME PCAP decoder
Here's the command needed to generate the ir-file for the script:
`java -D"sbe.output.dir"= /vagrant/parsers/CME -D"sbe.generate.ir"=true -jar <replace with path to latest sbe-all.jar> <message-declarations-file.xml>`
Ensure you have the SBE-tool downloaded from the official GitHub and use that to generate the needed ir-file.
