#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <ctime>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iomanip>
#include <string>
#include "/vagrant/utils/logger.h"

using namespace std;

class BasicPcapParser {
private:
    string filename;
    string output_filename;
    
    int cur_packet_message_count;
    int total_num_messages_processed;
    ofstream trades_output_file;
    vector<ofstream> output_files;
    string messages[26];
    ofstream output_filenames;

    
    
    string message_buffer = "";
    ifstream input_file;
    Log logger;
    struct PcapPacketHeader {
        uint32_t ts_sec;
        uint32_t ts_usec;
        uint32_t incl_len;
        uint32_t orig_len;
    };
    struct IexPacketHeader {
        uint8_t field1;
        uint8_t field2;
        uint16_t field3;
        uint32_t field4;
        uint32_t field5;
        uint16_t field6;
        uint16_t field7;
        uint64_t field8;
        uint64_t field9;
        uint64_t field10;
    };

    


public:
    BasicPcapParser(std::string filename, std::string output_filename) : filename(filename), output_filename(output_filename) {
        // Initialization of variables
        cur_packet_message_count = 0;
        total_num_messages_processed = 0;
    }



    void unpackIexPacketHeader(const std::vector<char>& buffer, IexPacketHeader& header) {
        if (buffer.size() < sizeof(IexPacketHeader)) {
            cerr << "Error: Insufficient data in buffer for unpacking." << endl;
            return;
        }

        memcpy(&header, buffer.data(), sizeof(IexPacketHeader));
    }


    void unpackPcapPacketHeader(const std::vector<uint8_t>& buffer, PcapPacketHeader& header) {
        if (buffer.size() < sizeof(PcapPacketHeader)) {
            cerr << "Error: Insufficient data in buffer for unpacking." << endl;
            return;
        }

        memcpy(&header, buffer.data(), sizeof(PcapPacketHeader));
    }

    

    void close_all_files() {
        for (auto& open_file : output_files) {
            cout << "Closing file: " << endl;
            open_file.close();
        }
    }


    void parse(int max_packets_to_parse) {
        input_file.open(filename, std::ios::binary);
        
        if (!input_file.is_open()) {
            cerr << "Error: Unable to open file " << filename << endl;
            return;
        }
        time_t start_parse_time = time(nullptr);
        cout << "Starting parsing @ " << std::put_time(std::localtime(&start_parse_time), "%c") << endl;
        logger.write("Started parsing");

        int pcap_global_header_len = 24;
        //This header contains the following fields
        // 1. 4 bytes: Magic number 
        // 2. 2 bytes: Major version number
        // 3. 2 bytes: Minor version number
        // 4. 4 bytes: Time zone offset
        // 5. 4 bytes: Time stamp accuracy
        // 6. 4 bytes: Snapshot length  
        // 7. 4 bytes: Link layer type
        // We don't need to parse this header, so we skip it. 
        // If the timestamps do not make sense, make sure the Magic number is d4 c3 b2 a1
        
        // Skip the pcap global header which is 24 bytes long
        input_file.ignore(pcap_global_header_len);
        
        int num_packets = 0;


        output_filenames.open(output_filename+".txt");
        ofstream file;
        for (int i = 0; i < 26; i++) {

            file.open(output_filename + "_" + intToZeroPaddedString(i) + ".csv");
            output_filenames << output_filename + "_" + intToZeroPaddedString(i) + ".csv" << endl;
            
            output_files.push_back(std::move(file));

            
        }
        
        output_filenames.close();

        while (true) {
            double time_float = read_packet();
            num_packets++;

            

            if ((max_packets_to_parse != -1 && num_packets > max_packets_to_parse) || time_float == -1) {


                for (int i = 0; i < 26; i++) {
                    output_files[i] << messages[i];
                    output_files[i].close();
                    messages[i] = "";
                }



                if (time_float != -1) {
                
                    time_t packet_time = static_cast<time_t>(time_float);
                    cout << std::put_time(localtime(&packet_time), "%c") << ": " << num_packets << " packets processed" << endl;
                    time_t stop_parse_time = time(nullptr);
                    cout << "Stopped parsing @ " << put_time(localtime(&stop_parse_time), "%c") << endl;
                    cout << "Parsed " << num_packets << " packets" << endl;
                    cout<< start_parse_time << endl;
                    cout<< stop_parse_time << endl;
                    double parsing_time = difftime(stop_parse_time, start_parse_time);
                    cout << "Parsed " << num_packets << " packets in " << parsing_time << " seconds" << endl;
                    cout << "Closing all output files" << endl;
                    close_all_files();
                }
                exit(0);
            }

            if (num_packets % 10000000 == 0) {
                


                for (int i = 0; i < 26; i++) {
                    output_files[i] << messages[i];
                    messages[i] = "";
                }

                time_t packet_time = static_cast<time_t>(time_float);
                cout << "Parsed " << num_packets << " packets: " << put_time(localtime(&packet_time), "%c") << endl;
            }
        }
        file.close();
    }

    double read_packet() {
        int packet_header_len = 4 + 4 + 4 + 4;
        if (!input_file.is_open()) {
            cerr << "Error: Unable to open file " << filename << endl;
            return 1;
        }

        char packet_header[16];

        input_file.read(packet_header, packet_header_len);

        if (input_file.eof() || input_file.gcount() != 16) {
            cout << "End of file reached... terminating!" << endl;
            time_t stop_parse_time = time(nullptr);
            cout << "Stopped parsing @ " << put_time(localtime(&stop_parse_time), "%c") << endl;
            close_all_files();

            return -1;
        }

        

        PcapPacketHeader pcap_packet_header;
        unpackPcapPacketHeader(std::vector<uint8_t>(packet_header, packet_header + 16), pcap_packet_header);


        auto ts_sec = pcap_packet_header.ts_sec;
        auto ts_usec = pcap_packet_header.ts_usec;
        auto incl_len = pcap_packet_header.incl_len;
        //auto orig_len = pcap_packet_header.orig_len;
        //We skip the orig_len field as it is not needed for our purposes. Usually orig_len is equal to incl_len

        // time_float is primarily used to know packet time while parsing
        double time_float = ts_sec + (ts_usec * 1e-6);
        uint64_t packet_capture_time_in_nanoseconds = (ts_sec * 1e9) + (ts_usec * 1e3);
        if (incl_len < 42) {
            cout << "Invalid packet length: " << incl_len << endl;
            return time_float;
        }
        int offset_into_iex_payload = 14 + 20 + 8;
        //The first 14 bytes are the Ethernet header, the next 20 bytes are the IP header, and the next 8 bytes are the UDP header
        //We skip these headers to get to the IEX payload
        input_file.ignore(offset_into_iex_payload);
        vector<char> iex_payload(incl_len-42);
        
        input_file.read(iex_payload.data(), incl_len-42);
        parse_iex_payload(iex_payload, packet_capture_time_in_nanoseconds);

        return time_float;
    }

    void parse_iex_payload(const std::vector<char>& payload, uint64_t packet_capture_time_in_nanoseconds) {
        
        auto start = payload.begin();
        auto end = payload.begin()+40;
        vector<char> sliced_payload(start, end);
        
        IexPacketHeader header;
        unpackIexPacketHeader(sliced_payload, header);
        

        //uint8_t version = header.field1;
        //uint8_t reserved = header.field2;
        //uint8_t protocol_id = header.field3;
        //uint8_t channel_id = header.field4;
        //uint64_t session_id = header.field5;
        //uint64_t stream_offset = header.field8;
        //uint64_t first_msg_seq_num = header.field9;
        uint16_t payload_len = header.field6;
        uint16_t message_count = header.field7;
        uint64_t send_time = header.field10;

        if (payload.size() != payload_len + 40) {
            throw runtime_error("Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header");
        }

        const vector<char> message_bytes(payload.begin() + 40, payload.end());

        size_t cur_offset = 0;
        cur_packet_message_count = message_count;
        
        for (size_t i = 0; i < message_count; ++i) {
            total_num_messages_processed++;
            size_t message_id = total_num_messages_processed;

            uint16_t tuple_message_len;
            memcpy(&tuple_message_len, &message_bytes[cur_offset], sizeof(uint16_t));
            size_t message_len = tuple_message_len;
            vector<char> message_bytes_sliced(message_bytes.begin() + cur_offset + 2, message_bytes.begin() + cur_offset + 2 + message_len);
            parse_iex_message(message_bytes_sliced, packet_capture_time_in_nanoseconds,send_time);

            cur_offset += 2 + message_len;

        }

        if (cur_offset != payload_len) {
            throw runtime_error("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len");
        }
    }

    void parse_iex_message(const std::vector<char>& message_payload, long long packet_capture_time_in_nanoseconds,long long send_time) {
        char message_type_byte = message_payload[0];
        string message_type(1, message_type_byte); // Convert from byte to char / string

        if (message_type == "T") {
            parse_trade_report_message(message_payload, packet_capture_time_in_nanoseconds,send_time);
        } 
        else if (message_type == "8") {
            const string bid = "0";
            parse_price_level_update( packet_capture_time_in_nanoseconds, send_time ,message_payload, bid);
  
        } 
        else if (message_type == "5") {
            const string ask = "1";
            parse_price_level_update( packet_capture_time_in_nanoseconds, send_time, message_payload, ask);
        } 
    }


    void parse_trade_report_message(const std::vector<char>& payload, long long packet_capture_time_in_nanoseconds,long long send_time) {
        char sale_condition_flags;
        unsigned long long timestamp_raw;
        char symbol_raw[8];
        unsigned int size;
        unsigned long long price_raw;
        unsigned long long trade_id;

        // Unpack the data from the payload
        memcpy(&sale_condition_flags, &payload[1], sizeof(char));
        memcpy(&timestamp_raw, &payload[2], sizeof(unsigned long long));
        memcpy(symbol_raw, &payload[10], 8);
        memcpy(&size, &payload[18], sizeof(unsigned int));
        memcpy(&price_raw, &payload[22], sizeof(unsigned long long));
        memcpy(&trade_id, &payload[30], sizeof(unsigned long long));

        // Convert symbol from raw bytes to string
        string symbol(symbol_raw, symbol_raw + 8);
        symbol = symbol.substr(0, symbol.find(' ')); // Remove trailing null characters

        // Convert timestamp to datetime string
        string collection_time_string = convert_epoch_nanoseconds_to_datetime_string(packet_capture_time_in_nanoseconds);
        string source_time_string = convert_epoch_nanoseconds_to_datetime_string(send_time);

        // Calculate price
        double price = static_cast<double>(price_raw) * 1e-4;

        int message_id = total_num_messages_processed;

        string saleConditionString = convert_trade_sale_condition_to_string(sale_condition_flags);

        // Create the message string
        string message_string = to_string(timestamp_raw)+","+to_string(packet_capture_time_in_nanoseconds) + "," + to_string(send_time) + "," + to_string(message_id) + ",T," + symbol + "," + to_string(size) + ","
                                    + to_string(price) + "," + to_string(trade_id) + "," + saleConditionString + "\n";

        int alpha_index = getAlphabetOrderIndex(symbol);
        messages[alpha_index] += message_string;

    }



    void parse_price_level_update(const uint64_t packet_capture_time_in_nanoseconds,
                                long long send_time,
                                const vector<char>& payload,
                                const string& buy_or_sell) {
        char event_flags;
        uint64_t timestamp_raw;
        char symbol_raw[8];
        uint32_t size;
        int32_t price_raw;

        memcpy(&event_flags, &payload[1], sizeof(char));
        memcpy(&timestamp_raw, &payload[2], sizeof(uint64_t));
        
        memcpy(symbol_raw, &payload[10], sizeof(symbol_raw));
        memcpy(&size, &payload[18], sizeof(uint32_t));
        memcpy(&price_raw, &payload[22], sizeof(uint32_t));
        
        int message_id = total_num_messages_processed;

        double price = price_raw * 1e-4;
        string symbol(symbol_raw, 8);
        symbol = symbol.substr(0, symbol.find(' '));


        string collection_time_string = convert_epoch_nanoseconds_to_datetime_string(packet_capture_time_in_nanoseconds);
        string source_time_string = convert_epoch_nanoseconds_to_datetime_string(send_time);
        string record_type;
        if (size == 0) {
            record_type = "Z";
        } else {
            record_type = "R";
        }
        
        if (event_flags == '\x01') {
            //std::string book_update_string = symbol_book.get_price_level_snapshot_string(num_price_levels);
            
            string flag = "1";
            string event_output_string = to_string(timestamp_raw)+","+std::to_string(packet_capture_time_in_nanoseconds) + "," + std::to_string(send_time) + "," + std::to_string(message_id) + "," +
                                        + "PRL,"  + symbol + "," + std::to_string(price) + "," +std::to_string(size) + "," + buy_or_sell + "," + record_type  + ","+flag+"\n";
            int alpha_index = getAlphabetOrderIndex(symbol);
            messages[alpha_index] += event_output_string;
            
        }
        else if (event_flags == '\x00')
        {
            
            string flag="0";
            string event_output_string = to_string(timestamp_raw)+","+std::to_string(packet_capture_time_in_nanoseconds) + "," + std::to_string(send_time) + "," + std::to_string(message_id) + "," +
                                        + "PRL,"  + symbol + "," + std::to_string(price) + "," +std::to_string(size) + "," + buy_or_sell + "," + record_type  + ","+flag+"\n";
            int alpha_index = getAlphabetOrderIndex(symbol);
            messages[alpha_index] += event_output_string;
            
        }
        else
        {
            cout << "Error: Invalid event flag encountered in price level update message" << endl;
            
            logger.write("Error: Invalid event flag encountered in price level update message");
        }
        
        

        


            
        //}


    }












    std::string convert_epoch_nanoseconds_to_datetime_string(long long nanoseconds_epoch, bool output_microseconds = false) {
        long long epoch_seconds = nanoseconds_epoch / 1'000'000'000;
        long long epoch_partial_seconds = nanoseconds_epoch - (epoch_seconds * 1'000'000'000);

        // Convert epoch seconds to a struct tm
        std::time_t epoch_time = static_cast<std::time_t>(epoch_seconds);
        std::tm* time_info = std::gmtime(&epoch_time);

        char timestamp_string[20]; // Format: YYYY-MM-DD HH:MM:SS
        std::strftime(timestamp_string, sizeof(timestamp_string), "%Y%m%d%H%M%S", time_info);

        std::string fractional_seconds_string;
        if (output_microseconds) {
            fractional_seconds_string = std::to_string(static_cast<int>(std::round(epoch_partial_seconds / 1000.0)));
        } else {
            fractional_seconds_string = std::to_string(epoch_partial_seconds);
        }

        std::stringstream ss;
        ss << timestamp_string;
        std::string time_str = ss.str();
        std::string full_date_time_fractional_seconds_string = time_str + "." + fractional_seconds_string;

        return full_date_time_fractional_seconds_string;
    }

    std::string convert_trade_sale_condition_to_string(char sale_condition_flags) {
        int sale_condition_flags_int = static_cast<int>(sale_condition_flags);
        std::vector<std::string> sale_condition_strings;

        if (sale_condition_flags_int & 0x80) {
            sale_condition_strings.push_back("INTERMARKET_SWEEP");
        }
        if (sale_condition_flags_int & 0x40) {
            sale_condition_strings.push_back("EXTENDED_HOURS");
        } else {
            sale_condition_strings.push_back("REGULAR_HOURS");
        }
        if (sale_condition_flags_int & 0x20) {
            sale_condition_strings.push_back("ODD_LOT");
        }
        if (sale_condition_flags_int & 0x10) {
            sale_condition_strings.push_back("TRADE_THROUGH_EXEMPT");
        }
        if (sale_condition_flags_int & 0x08) {
            sale_condition_strings.push_back("SINGLE_PRICE_CROSS");
        }

        // Generate a single string containing all encoded fields within sale_condition_flags, separated by '|'
        std::string sale_condition_string = "";
        for (const auto& condition : sale_condition_strings) {
            sale_condition_string += condition + "|";
        }
        // Remove the trailing '|'
        if (!sale_condition_string.empty()) {
            sale_condition_string.pop_back();
        }

        return sale_condition_string;
    }

    std::string getFirstPart(const std::string& str, const std::string& delimiter) {
        size_t pos = str.find(delimiter);
        if (pos == std::string::npos) {
            // Return the original string if the delimiter is not found
            return str;
        }
        return str.substr(0, pos);
    }

    std::string intToZeroPaddedString(int num) {
        // Convert integer to zero-padded string
        std::ostringstream oss;
        oss << std::setw(2) << std::setfill('0') << num;
        return oss.str();
    }

    int getAlphabetOrderIndex(const std::string& str) {
        if (!str.empty()) {
            char firstLetter = str[0];
            if (std::isalpha(firstLetter)) {
                char lowercaseLetter = std::tolower(firstLetter);
                int index = lowercaseLetter - 'a' ;
                return index;
            }
        }
        return -1; // Return -1 if the string is empty or the first character is not a letter
    }
};



int main(int argc, char* argv[]) {
    if (argc < 3) {
        std::cerr << "Usage: " << argv[0] << " <input_pcap_file> <output.csv_file>" << std::endl;
        return 1;
    }

    std::string iex_pcap_file_to_parse = argv[1];
    std::string trades_output_file_name = argv[2];

    
    int max_packets_to_parse = 11000000;
    //int max_packets_to_parse = 10000000;

    BasicPcapParser parser(iex_pcap_file_to_parse, trades_output_file_name);
    
    parser.parse(max_packets_to_parse);

    std::cout << "Finished parsing " << iex_pcap_file_to_parse << "; closing all output files" << std::endl;
    
    parser.close_all_files();

    return 0;
}
