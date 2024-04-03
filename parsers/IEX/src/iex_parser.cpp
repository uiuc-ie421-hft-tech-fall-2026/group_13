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
    std::string filename;
    std::string trades_output_filename;
    std::vector<std::ofstream> open_files_list;
    int cur_packet_message_count;
    int total_num_messages_processed;
    std::ofstream trades_output_file;
    std::string output_filename;
    std::ofstream output_file;
    std::vector<std::ofstream> output_files;
    std::string messages[26];
    ofstream output_filenames;

    
    
    std::string message_buffer = "";
    std::ifstream file;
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

    struct PcapHeader {
        unsigned int magic_number;
        unsigned short version_major;
        unsigned short version_minor;
        int this_zone;
        unsigned int sigfigs;
        unsigned int snaplen;
        unsigned int network;
    };


public:
    BasicPcapParser(std::string filename, std::string trades_output_filename) : filename(filename), trades_output_filename(trades_output_filename) {
        // Initialization of variables
        cur_packet_message_count = 0;
        total_num_messages_processed = 0;
        // Open trades output file
        //if (!trades_output_filename.empty()) {
            
            //trades_output_file.open(trades_output_filename);
            //open_files_list.push_back(std::move(trades_output_file));
            //trades_output_file << "COLLECTION_TIME,MESSAGE_ID,MESSAGE_TYPE,SYMBOL,SIZE,PRICE,TRADE_ID,TRADE_FLAGS\n";

        //}
    }



    void unpackIexPacketHeader(const std::vector<char>& buffer, IexPacketHeader& header) {
        if (buffer.size() < sizeof(IexPacketHeader)) {
            std::cerr << "Error: Insufficient data in buffer for unpacking." << std::endl;
            return;
        }

        std::memcpy(&header, buffer.data(), sizeof(IexPacketHeader));
    }


    void iex_packet_header_struct(const std::vector<uint8_t>& buffer, PcapPacketHeader& header) {
        if (buffer.size() < sizeof(PcapPacketHeader)) {
            std::cerr << "Error: Insufficient data in buffer for unpacking." << std::endl;
            return;
        }

        std::memcpy(&header, buffer.data(), sizeof(PcapPacketHeader));
    }

    

    void close_all_files() {
        for (auto& open_file : open_files_list) {
            open_file.close();
        }
    }


    void parse(int max_packets_to_parse) {
        file.open(filename, std::ios::binary);

        if (!file.is_open()) {
            std::cerr << "Error: Unable to open file " << filename << std::endl;
            return;
        }
        std::time_t start_parse_time = std::time(nullptr);
        std::cout << "Starting parsing @ " << std::put_time(std::localtime(&start_parse_time), "%c") << std::endl;
        logger.write("Started parsing");
        PcapHeader pcap_header;
        int pcap_header_len = 4 + 2 + 2 + 4 + 4 + 4 + 4;
        file.read(reinterpret_cast<char*>(&pcap_header), pcap_header_len);

        int num_packets = 0;

        // std::cout << "packet_timestamp,message_timestamp,symbol,size,price" << std::endl;
        int count = 1;
        //output_file.open(trades_output_filename);

        output_filenames.open(trades_output_filename+".txt");
        ofstream file;
        for (int i = 0; i < 26; i++) {

            file.open(trades_output_filename + "_" + intToZeroPaddedString(i) + ".csv");
            output_filenames << trades_output_filename + "_" + intToZeroPaddedString(i) + ".csv" << endl;

            output_files.push_back(std::move(file));

            
        }
        
    output_filenames.close();

        while (true) {
            double time_float = read_packet();
            num_packets++;

            

            if ((max_packets_to_parse != -1 && num_packets > max_packets_to_parse) || time_float == -1) {
                
                //output_filename = getFirstPart(trades_output_filename, ".csv")+ "_" + intToZeroPaddedString(count) + ".csv";
                //output_filename = trades_output_filename + "_" + std::to_string(num_packets / 10000000) + ".csv" ;
                //output_file.open(output_filename);
                //output_file << message_buffer;
                //output_file.close();

                for (int i = 0; i < 26; i++) {
                    output_files[i] << messages[i];
                    output_files[i].close();
                    messages[i] = "";
                }

                //message_buffer = "";

                if (time_float != -1) {
                
                    std::time_t packet_time = static_cast<std::time_t>(time_float);
                    std::cout << std::put_time(std::localtime(&packet_time), "%c") << ": " << num_packets << " packets processed" << std::endl;
                    std::time_t stop_parse_time = std::time(nullptr);
                    std::cout << "Stopped parsing @ " << std::put_time(std::localtime(&stop_parse_time), "%c") << std::endl;
                    double parsing_time = difftime(stop_parse_time, start_parse_time);
                    std::cout << "Parsed " << num_packets << " packets in " << parsing_time << " seconds" << std::endl;
                    std::cout << "Closing all output files" << std::endl;
                    close_all_files();
                }
                exit(0);
            }

            if (num_packets % 10000000 == 0) {
                
                //output_filename = getFirstPart(trades_output_filename, ".csv")+ "_" + intToZeroPaddedString(count) + ".csv";
                //count++;
                //output_filename = trades_output_filename + "_" + std::to_string(num_packets / 10000000) + ".csv" ;
                //output_file.open(output_filename);
                //output_file << message_buffer;
                //output_file.close();

                //message_buffer = "";

                for (int i = 0; i < 26; i++) {
                    output_files[i] << messages[i];
                    messages[i] = "";
                }

                std::time_t packet_time = static_cast<std::time_t>(time_float);
                std::cout << "Parsed " << num_packets << " packets: " << std::put_time(std::localtime(&packet_time), "%c") << std::endl;
            }
        }
        file.close();
    }

    double read_packet() {
        int packet_header_len = 4 + 4 + 4 + 4;
        if (!file.is_open()) {
            std::cerr << "Error: Unable to open file " << filename << std::endl;
            return 1;
        }

        char bytes[16];
        //std::cout << bytes << std::endl;
        file.read(bytes, packet_header_len);
        //std::cout << bytes << std::endl;
        if (file.eof() || file.gcount() != 16) {
            std::cout << "End of file reached... terminating!" << std::endl;
            std::time_t stop_parse_time = std::time(nullptr);
            std::cout << "Stopped parsing @ " << std::put_time(std::localtime(&stop_parse_time), "%c") << std::endl;
            close_all_files();
            //exit(EXIT_FAILURE);
            return -1;
        }

        

        PcapPacketHeader pcap_packet_header;
        iex_packet_header_struct(std::vector<uint8_t>(bytes, bytes + 16), pcap_packet_header);

        // auto [ts_sec, ts_usec, incl_len, orig_len] = pcap_packet_header(std::string(bytes, 16));
        auto ts_sec = pcap_packet_header.ts_sec;
        auto ts_usec = pcap_packet_header.ts_usec;
        auto incl_len = pcap_packet_header.incl_len;
        auto orig_len = pcap_packet_header.orig_len;

        double time_float = ts_sec + (ts_usec * 1e-6);
        uint64_t packet_capture_time_in_nanoseconds = (ts_sec * 1e9) + (ts_usec * 1e3);

        std::vector<char> packet_payload_bytes(incl_len);
        file.read(packet_payload_bytes.data(), incl_len);

        int offset_into_iex_payload = 14 + 20 + 8;
        std::vector<char> iex_payload(packet_payload_bytes.begin() + offset_into_iex_payload, packet_payload_bytes.end());

        parse_iex_payload(iex_payload, packet_capture_time_in_nanoseconds);

        return time_float;
    }

    void parse_iex_payload(const std::vector<char>& payload, uint64_t packet_capture_time_in_nanoseconds) {
        
        auto start = payload.begin();
        auto end = payload.begin()+40;
        std::vector<char> sliced_payload(start, end);
        
        IexPacketHeader header;
        unpackIexPacketHeader(sliced_payload, header);
        //std::tuple<uint8_t, uint8_t, uint8_t, uint8_t, uint64_t, uint16_t, uint16_t, uint64_t, uint64_t, uint64_t> header = iex_packet_header_struct(payload);

        uint8_t version = header.field1;
        uint8_t reserved = header.field2;
        uint8_t protocol_id = header.field3;
        uint8_t channel_id = header.field4;
        uint64_t session_id = header.field5;
        uint16_t payload_len = header.field6;
        uint16_t message_count = header.field7;
        uint64_t stream_offset = header.field8;
        uint64_t first_msg_seq_num = header.field9;
        uint64_t send_time = header.field10;

        if (payload.size() != payload_len + 40) {
            throw std::runtime_error("Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header");
        }

        const std::vector<char> message_bytes(payload.begin() + 40, payload.end());

        size_t cur_offset = 0;
        cur_packet_message_count = message_count;
        
        for (size_t i = 0; i < message_count; ++i) {
            total_num_messages_processed++;
            size_t message_id = total_num_messages_processed;

            uint16_t tuple_message_len;
            memcpy(&tuple_message_len, &message_bytes[cur_offset], sizeof(uint16_t));
            size_t message_len = tuple_message_len;
            std::vector<char> message_bytes_sliced(message_bytes.begin() + cur_offset + 2, message_bytes.begin() + cur_offset + 2 + message_len);
            std::string message_string = parse_iex_message(message_bytes_sliced, packet_capture_time_in_nanoseconds,send_time);

            cur_offset += 2 + message_len;

            if (!message_string.empty()) {
                message_buffer += message_string;
                //trades_output_file << message_string;
            }
        }

        if (cur_offset != payload_len) {
            throw std::runtime_error("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len");
        }
    }

    std::string parse_iex_message(const std::vector<char>& message_payload, long long packet_capture_time_in_nanoseconds,long long send_time) {
        char message_type_byte = message_payload[0];
        std::string message_type(1, message_type_byte); // Convert from byte to char / string

        if (message_type == "T") {
            std::string trade_string = parse_trade_report_message(message_payload, packet_capture_time_in_nanoseconds,send_time);
            return trade_string;
        } 
        else if (message_type == "8") {
            const std::string bid = "0";
            std::string message_event_string = parse_price_level_update( packet_capture_time_in_nanoseconds, send_time ,message_payload, bid);
            return message_event_string;
        } 
        else if (message_type == "5") {
            const std::string ask = "1";
            std::string message_event_string = parse_price_level_update( packet_capture_time_in_nanoseconds, send_time, message_payload, ask);
            return message_event_string;
        } 
        else {
            return ""; // Return an empty string if message_type is not 'T'
        }
    }


    std::string parse_trade_report_message(const std::vector<char>& payload, long long packet_capture_time_in_nanoseconds,long long send_time) {
        char sale_condition_flags;
        unsigned long long timestamp_raw;
        char symbol_raw[8];
        unsigned int size;
        unsigned long long price_raw;
        unsigned long long trade_id;

        // Unpack the data from the payload
        std::memcpy(&sale_condition_flags, &payload[1], sizeof(char));
        std::memcpy(&timestamp_raw, &payload[2], sizeof(unsigned long long));
        std::memcpy(symbol_raw, &payload[10], 8);
        std::memcpy(&size, &payload[18], sizeof(unsigned int));
        std::memcpy(&price_raw, &payload[22], sizeof(unsigned long long));
        std::memcpy(&trade_id, &payload[30], sizeof(unsigned long long));

        // Convert symbol from raw bytes to string
        std::string symbol(symbol_raw, symbol_raw + 8);
        symbol = symbol.substr(0, symbol.find(' ')); // Remove trailing null characters

        // Convert timestamp to datetime string
        std::string collection_time_string = convert_epoch_nanoseconds_to_datetime_string(packet_capture_time_in_nanoseconds);
        std::string source_time_string = convert_epoch_nanoseconds_to_datetime_string(send_time);

        // Calculate price
        double price = static_cast<double>(price_raw) * 1e-4;

        int message_id = total_num_messages_processed;

        std::string saleConditionString = convert_trade_sale_condition_to_string(sale_condition_flags);

        // Create the message string
        std::string message_string = collection_time_string + "," + source_time_string + "," + std::to_string(message_id) + ",T," + symbol + "," + std::to_string(size) + ","
                                    + std::to_string(price) + "," + std::to_string(trade_id) + "," + saleConditionString + "\n";

        int alpha_index = getAlphabetOrderIndex(symbol);
        messages[alpha_index] += message_string;

        return "";
    }



    std::string parse_price_level_update(const uint64_t packet_capture_time_in_nanoseconds,
                                long long send_time,
                                const std::vector<char>& payload,
                                const std::string& buy_or_sell) {
        char event_flags;
        uint64_t timestamp_raw;
        char symbol_raw[8];
        uint32_t size;
        int32_t price_raw;

        std::memcpy(&event_flags, &payload[1], sizeof(char));
        std::memcpy(&timestamp_raw, &payload[2], sizeof(uint64_t));
        std::memcpy(symbol_raw, &payload[10], sizeof(symbol_raw));
        std::memcpy(&size, &payload[18], sizeof(uint32_t));
        std::memcpy(&price_raw, &payload[22], sizeof(uint32_t));

        int message_id = total_num_messages_processed;

        double price = price_raw * 1e-4;
        std::string symbol(symbol_raw, 8);
        symbol = symbol.substr(0, symbol.find(' '));

        // SymbolBook& symbol_book = symbol_to_book_dictionary[symbol];

        std::string collection_time_string = convert_epoch_nanoseconds_to_datetime_string(packet_capture_time_in_nanoseconds);
        std::string source_time_string = convert_epoch_nanoseconds_to_datetime_string(send_time);
        std::string record_type;
        if (size == 0) {
            record_type = "Z";
        } else {
            record_type = "R";
        }
        
        //if (event_flags == '\x01') {
            //std::string book_update_string = symbol_book.get_price_level_snapshot_string(num_price_levels);
        std::string event_output_string = collection_time_string + "," + source_time_string + "," + std::to_string(message_id) + "," +
                                        + "PRL,"  + symbol + "," + std::to_string(price) + "," +std::to_string(size) + "," + buy_or_sell + "," + record_type  + ","+event_flags+"\n";

        
        int alpha_index = getAlphabetOrderIndex(symbol);

        messages[alpha_index] += event_output_string;


        return "";
            
        //}

        //return "";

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
    
    int max_packets_to_parse = 1e9;
    //int max_packets_to_parse = 10000000;

    BasicPcapParser parser(iex_pcap_file_to_parse, trades_output_file_name);
    
    parser.parse(max_packets_to_parse);

    std::cout << "Finished parsing " << iex_pcap_file_to_parse << "; closing all output files" << std::endl;
    
    parser.close_all_files();

    return 0;
}
