//
// Created by hruks on 11/26/2024.
//


#include "src/tests/TestParser.h"
#include "src/exchanges/cme/CMEParser.h"
#include <vector>
#include <iostream>
#include <charconv>
#include <filesystem>
#include <limits>
#include <string_view>

#include "src/exchanges/cboe/CBOEParser.h"
#include "src/exchanges/nasdaq/NASDAQParser.h"
#include "src/exchanges/nyse/NYSEParser.h"

#define INFO Logger::LogLevel::INFO
#define DEBUG Logger::LogLevel::DEBUG
#define WARNING Logger::LogLevel::WARNING
#define ERROR Logger::LogLevel::ERROR
#define FOCUS Logger::LogLevel::FOCUS
#define EXTRACT_DEBUG Logger::LogLevel::EXTRACT_DEBUG

namespace {
    template <typename T>
    T parse_number(std::string_view input, const char* name) {
        T number{};
        const auto [end, error] = std::from_chars(input.data(), input.data() + input.size(), number);
        if (error != std::errc{} || end != input.data() + input.size()) {
            throw std::invalid_argument(std::string("Invalid ") + name);
        }
        return number;
    }

    void export_ticks(int argc, char** argv) {
        const std::string_view exchange = argv[1];
        if ((exchange != "cme" || argc != 6) && (exchange != "nasdaq" || argc != 5)) {
            throw std::invalid_argument(
                "Usage:\n  parser cme INPUT.pcap OUTPUT.csv SECURITY_ID SYMBOL\n"
                "  parser nasdaq INPUT.pcap OUTPUT.csv SESSION_MIDNIGHT_EPOCH_NS");
        }

        const std::string input = argv[2];
        const std::string output = argv[3];
        std::ifstream capture(input, std::ios::binary);
        unsigned char header[24]{};
        if (!capture.read(reinterpret_cast<char*>(header), sizeof(header)) ||
            header[0] != 0xd4 || header[1] != 0xc3 || header[2] != 0xb2 || header[3] != 0xa1 ||
            header[20] != 1 || header[21] != 0 || header[22] != 0 || header[23] != 0) {
            throw std::invalid_argument("Expected a little-endian Ethernet PCAP with microsecond timestamps");
        }
        if (std::filesystem::exists(output) && std::filesystem::equivalent(input, output)) {
            throw std::invalid_argument("Input and output must be different files");
        }

        const auto process = [](ParserBase& parser) {
            parser.set_log_levels({INFO, WARNING, ERROR});
            parser.process_packets(std::numeric_limits<size_t>::max(), 25000, 1, 0, true);
        };

        if (exchange == "cme") {
            const auto security_id = parse_number<int32_t>(argv[4], "CME security ID");
            const std::string symbol = argv[5];
            if (symbol.empty() || symbol.find_first_of(",\"\r\n") != std::string::npos) {
                throw std::invalid_argument("Invalid CME output symbol");
            }
            CMEParser parser(input, "", false, output, true, "", false, {}, {}, {{security_id, symbol}});
            process(parser);
        } else {
            const auto midnight = parse_number<uint64_t>(argv[4], "session midnight epoch nanoseconds");
            NASDAQParser parser(input, "", false, "", false, output, true, {}, {}, midnight);
            process(parser);
        }
    }
}

int main(int argc, char** argv) {
    try {
        if (argc > 1) {
            export_ticks(argc, argv);
            return 0;
        }
        cout << "C++ PCAP Parser runner starting...\n\n";

        // Set your inputs
        const string& NYSE_FILE_INPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/data/ny4-xchi-pillar-b-20230822T133000.pcap";
        const string& CME_FILE_INPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/data/dc3-glbx-a-20230716T110000.pcap";
        const string& NASDAQ_FILE_INPUT = "C:/data/dev/NASDAQ_ITCH_parser/sample_NASDAQ_ITCH.pcap";
        const string& CBOE_FILE_INPUT = "";

        // Set your outputs
        const string& NYSE_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/nyse/output/results.csv";
        const string& CME_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/cme/output/results.csv";
        const string& NASDAQ_FILE_OUTPUT = "C:/data/dev/NASDAQ_ITCH_parser/results.csv";
        const string& CBOE_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/cboe/output/results.csv";

        // Set your PRL outputs
        const string& NYSE_PRL_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/nyse/output/results_PRL.csv";
        const string& CME_PRL_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/cme/output/results_PRL.csv";
        const string& NASDAQ_PRL_FILE_OUTPUT = "C:/data/dev/NASDAQ_ITCH_parser/results_PRL.csv";
        const string& CBOE_PRL_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/cboe/output/results_PRL.csv";

        // Set your TRD outputs
        const string& NYSE_TRD_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/nyse/output/results_TRD.csv";
        const string& CME_TRD_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/cme/output/results_TRD.csv";
        const string& NASDAQ_TRD_FILE_OUTPUT = "C:/data/dev/NASDAQ_ITCH_parser/results_TRD.csv";
        const string& CBOE_TRD_FILE_OUTPUT = "C:/data/dev/OneTickPersonal/CMEDecoder/PCAPParser/src/exchanges/cboe/output/results_TRD.csv";

        // Specify allowed template / message IDs -- empty means all enabled
        std::set<uint16_t> allowed_messages = {};

        // Specify custom header (OPTIONAL)
        std::vector<std::string> custom_header = {
            "PacketNumber", "Timestamp", "msgSeqNum", "sendingTime",
            "msgSize", "blockLength", "templateID", "schemaID", "version",
            "transactTime", "matchEventIndicator", "noMDEntries", "numInGroup",
            "highLimitPrice", "lowLimitPrice"
        };


        // Instantiate parser
        // NYSEParser nyse_parser(NYSE_FILE_INPUT,
        //     NYSE_FILE_OUTPUT,true,
        //     NYSE_PRL_FILE_OUTPUT,true,
        //     NYSE_TRD_FILE_OUTPUT, true,
        //     allowed_messages, custom_header);
        // nyse_parser.set_log_levels({INFO}); // possible {INFO, DEBUG, WARNING, ERROR, FOCUS, EXTRACT_DEBUG}

        // CMEParser cme_parser(CME_FILE_INPUT,
        //     CME_FILE_OUTPUT, true,
        //     CME_PRL_FILE_OUTPUT, true,
        //     CME_TRD_FILE_OUTPUT, true,
        //     allowed_messages, custom_header);
        // cme_parser.set_log_levels({INFO}); // possible {INFO, DEBUG, WARNING, ERROR, FOCUS, EXTRACT_DEBUG}

        NASDAQParser nasdaq_parser(NASDAQ_FILE_INPUT, NASDAQ_FILE_OUTPUT, true,
            NASDAQ_PRL_FILE_OUTPUT, true,
            NASDAQ_TRD_FILE_OUTPUT, true,
            allowed_messages, custom_header);
        nasdaq_parser.set_log_levels({INFO}); // possible {INFO, DEBUG, WARNING, ERROR, FOCUS, EXTRACT_DEBUG}
        //
        // CBOEParser cboe_parser(CBOE_FILE_INPUT,
        //     CBOE_FILE_OUTPUT, true,
        //     CBOE_PRL_FILE_OUTPUT, true,
        //     CBOE_TRD_FILE_OUTPUT, true,
        //     allowed_messages, custom_header);
        // cboe_parser.set_log_levels({INFO}); // possible {INFO, DEBUG, WARNING, ERROR, FOCUS, EXTRACT_DEBUG}

        // Initial params
        constexpr size_t total_packets = 100000;
        constexpr size_t batch_size = 25000;
        constexpr size_t start_packet = 1;
        constexpr size_t end_packet = 0;
        const size_t OPTIMAL_HARDWARE_THREAD_COUNT = std::thread::hardware_concurrency();
        const size_t num_threads = OPTIMAL_HARDWARE_THREAD_COUNT; // Adjust based on your system's capabilities

        // Input print
        cout << "\nUser has entered the following info: "
        << "\n" << "total_packets: " << total_packets
        << "\n" << "batch_size: " << batch_size
        << "\n" << "start_packet: " << start_packet
        << "\n" << "end_packet: " << end_packet
        << "\n" << "num_threads: " << num_threads
        << "\n" << "Recommended thread count: " << OPTIMAL_HARDWARE_THREAD_COUNT << "\n";

        // Single-threaded processing
        cout << "\nStarting single-threaded processing...";

        // RUN YOUR PREFFERED METHODS
        // nyse_parser.process_nth_packet(2);
        // nyse_parser.process_packets(total_packets, batch_size, start_packet, end_packet);

        // cme_parser.process_packets(total_packets, batch_size, start_packet, end_packet);


        // @todo: NASDAQ parser should override parserbase process packets to use multimessage payload
        nasdaq_parser.process_packets(total_packets, batch_size, start_packet, end_packet);


        // for NYSE look 589349, looks like a problem packet


        // Multi-threaded processing
        // logger.info("Starting multithreaded processing...");
        // parser.process_packets_multithreaded(total_packets, batch_size, start_packet, end_packet, num_threads);

        // Multi-threaded pool
        // parser.process_packets_with_thread_pool(total_packets, batch_size, start_packet, end_packet, num_threads);

        // parser.process_packets_with_priority_queue(total_packets, batch_size, start_packet, end_packet, num_threads);

        // parser.process_nth_packet(10);
        // parser.process_nth_packet(21);

    } catch (const std::exception& e) {
        std::cerr << "[ERROR] Exception: " << e.what() << std::endl;
        return 1;
    }

    return 0;
}
