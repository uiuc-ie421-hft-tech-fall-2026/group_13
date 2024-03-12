#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <ctime>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iomanip>


class BasicPcapParser {
private:
    std::string filename;
    std::string trades_output_filename;
    std::vector<std::ofstream> open_files_list;
    bool output_gz;
    int cur_packet_message_count;
    int total_num_messages_processed;
    std::ofstream trades_output_file;
    std::ifstream file;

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
        if (!trades_output_filename.empty()) {
            if (!output_gz) {
                std::ofstream trades_output_file(trades_output_filename);
                open_files_list.push_back(std::move(trades_output_file));
                trades_output_file << "SOURCE_TIME,SYMBOL,SIZE,PRICE,TRADE_ID,MESSAGE_TYPE\n";
            } else {
                trades_output_filename = trades_output_filename + ".gz";
                std::ofstream trades_output_file(trades_output_filename);
                open_files_list.push_back(std::move(trades_output_file));
                trades_output_file << "SOURCE_TIME,SYMBOL,SIZE,PRICE,TRADE_ID,MESSAGE_TYPE\n";
            }
        }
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
        std::ifstream file(filename, std::ios::binary);
        // Parsing logic
    }

    void parse(int max_packets_to_parse) {
        std::ifstream file(filename, std::ios::binary);
        file.open(filename, std::ios::binary);
        std::time_t start_parse_time = std::time(nullptr);
        // std::cout << "Starting parsing @ " << std::put_time(std::localtime(&start_parse_time), "%c") << std::endl;

        PcapHeader pcap_header;
        file.read(reinterpret_cast<char*>(&pcap_header), sizeof(PcapHeader));

        int num_packets = 0;

        std::cout << "packet_timestamp,message_timestamp,symbol,size,price" << std::endl;
        while (true) {
            double time_float = read_packet();
            num_packets++;

            if (max_packets_to_parse != -1 && num_packets > max_packets_to_parse) {
                std::time_t packet_time = static_cast<std::time_t>(time_float);
                std::cout << std::put_time(std::localtime(&packet_time), "%c") << ": " << num_packets << " packets processed" << std::endl;
                std::time_t stop_parse_time = std::time(nullptr);
                std::cout << "Stopped parsing @ " << std::put_time(std::localtime(&stop_parse_time), "%c") << std::endl;
                double parsing_time = difftime(stop_parse_time, start_parse_time);
                std::cout << "Parsed " << num_packets << " packets in " << parsing_time << " seconds" << std::endl;
                std::cout << "Closing all output files" << std::endl;
                close_all_files();
                exit(0);
            }

            if (num_packets % 500000 == 0) {
                std::time_t packet_time = static_cast<std::time_t>(time_float);
                std::cout << "Parsed " << num_packets << " packets: " << std::put_time(std::localtime(&packet_time), "%c") << std::endl;
            }
        }
        file.close();
    }

    double read_packet() {
        int packet_header_len = 4 + 4 + 4 + 4;

        char bytes[16];
        file.read(bytes, packet_header_len);
        
        if (file.eof() || file.gcount() != 16) {
            std::cout << "End of file reached... terminating!" << std::endl;
            close_all_files();
            exit(EXIT_FAILURE);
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

        const std::vector<uint8_t> message_bytes(payload.begin() + 40, payload.end());

        size_t cur_offset = 0;
        cur_packet_message_count = message_count;
        
        for (size_t i = 0; i < message_count; ++i) {
            total_num_messages_processed++;
            size_t message_id = total_num_messages_processed;

            uint16_t tuple_message_len;
            memcpy(&tuple_message_len, &message_bytes[cur_offset], sizeof(uint16_t));
            size_t message_len = tuple_message_len;

            std::string message_string = parse_iex_message(std::vector<uint8_t>(message_bytes.begin() + cur_offset + 2, message_bytes.begin() + cur_offset + 2 + message_len), packet_capture_time_in_nanoseconds);

            cur_offset += 2 + message_len;

            if (!message_string.empty()) {
                trades_output_file.write(message_string.c_str());
            }
        }

        if (cur_offset != payload_len) {
            throw std::runtime_error("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len");
        }
    }

    std::string parse_iex_message(const std::vector<char>& message_payload, long long packet_capture_time_in_nanoseconds) {
        // Parsing IEX message logic
        return ""; // Placeholder return value
    }


    // Start here

    std::vector<std::string> parse_trade_report_message(const std::vector<char>& payload, long long packet_capture_time_in_nanoseconds) {
        // Parsing trade report message logic
        return {}; // Placeholder return value
    }

    static std::string convert_epoch_nanoseconds_to_datetime_string(long long nanoseconds_epoch, bool output_microseconds = false) {
        // Conversion logic
        return ""; // Placeholder return value
    }
};

int main(int argc, char* argv[]) {
    if (argc < 2) {
        std::cerr << "Usage: " << argv[0] << " <input_pcap_file>" << std::endl;
        return 1;
    }

    std::string iex_pcap_file_to_parse = argv[1];
    std::string trades_output_file_name = "output.csv";
    
    int max_packets_to_parse = 1e9;

    BasicPcapParser parser(iex_pcap_file_to_parse, trades_output_file_name);
    
    parser.parse(max_packets_to_parse);

    std::cout << "Finished parsing " << iex_pcap_file_to_parse << "; closing all output files" << std::endl;
    
    parser.close_all_files();

    return 0;
}