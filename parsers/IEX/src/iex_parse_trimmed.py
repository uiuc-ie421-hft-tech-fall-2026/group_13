import struct
import datetime
import sys
from math import floor
import sys
import gzip


class BasicPcapParser():
    def __init__(self, filename, trades_output_filename):
        self.filename = filename
        self.trades_output_filename = trades_output_filename
        
        self.trades_per_symbol_output_file_hash = {}

        self.symbol_to_book_dictionary = {}
        
        self.open_files_list = []
        
        self.print_stdout = False
        
        self.output_gz = False
    

        self.cur_packet_message_count = 0
        self.total_num_messages_processed = 0
        

        self.pcap_packet_header_struct = struct.Struct("IIII").unpack
        self.iex_packet_header_struct = struct.Struct("bbHIIHHQQQ").unpack
        
        if trades_output_filename is not None:
            if self.output_gz is False:
                self.trades_output_file = open(self.trades_output_filename, "w")
            else:
                self.trades_output_filename = "%s.gz" % (self.trades_output_filename)
                self.trades_output_file = gzip.open(self.trades_output_filename, "wt")
            self.open_files_list.append(self.trades_output_file)
            self.trades_output_file.write("SOURCE_TIME,SYMBOL,SIZE,PRICE,TRADE_ID,MESSAGE_TYPE\n")
        else:
            self.trades_output_file = None


    def close_all_files(self):
        for open_file in self.open_files_list:
            open_file.close()


    def parse(self, max_packets_to_parse):
        self.file = open(self.filename, "rb")
        start_parse_time = datetime.datetime.now()
        print("Starting parsing @ %s" % (start_parse_time))
        pcap_header_len = 4 + 2 + 2 + 4 + 4 + 4 + 4
        byte = self.file.read(pcap_header_len)
        
        (magic_number, version_major, version_minor, this_zone, sigfigs, snaplen, network) = struct.unpack("IHHiIII", byte)
        num_packets = 0
        
        print("packet_timestamp,message_timestamp,symbol,size,price")
        while True:
            time_float = self.read_packet()
            num_packets = num_packets + 1
            
            if max_packets_to_parse is not None and num_packets > max_packets_to_parse:
                packet_time = datetime.datetime.fromtimestamp(time_float).strftime('%c')
                print("%s: %d packets processed" % (packet_time, num_packets))
                stop_parse_time = datetime.datetime.now()
                print("Stopped parsing @ %s" % (stop_parse_time))
                parsing_time = stop_parse_time - start_parse_time
                print("Parsed %d packets in %s" % (num_packets, parsing_time))
                print("Closing all output files")
                self.close_all_files()
                sys.exit(0)
            
            
            if num_packets % 500000 == 0:

                packet_time = datetime.datetime.fromtimestamp(time_float).strftime('%c')
                print("Parsed %d packets: %s" % (num_packets, packet_time))
        print("Finished end of parsing loop")
        self.file.close()


    def read_packet(self):
        packet_header_len = 4 + 4 + 4 + 4
        
        bytes = self.file.read(packet_header_len)
        if bytes == '' or len(bytes) != 16:
            print("End of file reached... terminating!")
            self.close_all_files()
            sys.exit()
        (ts_sec, ts_usec, incl_len, orig_len) = self.pcap_packet_header_struct(bytes)
        
        time_float = ts_sec + (ts_usec * 1e-6)
        packet_capture_time_in_nanoseconds = (ts_sec * 1e9) + (ts_usec * 1e3)
            
        packet_payload_bytes = self.file.read(incl_len)
        offset_into_iex_payload = 14 + 20 + 8
        iex_payload = packet_payload_bytes[offset_into_iex_payload:]
        self.parse_iex_payload(iex_payload,packet_capture_time_in_nanoseconds)
        return time_float


    def parse_iex_payload(self, payload,packet_capture_time_in_nanoseconds):

        (version, reserved, protocol_id, channel_id, session_id, payload_len, message_count, stream_offset, first_msg_seq_num, send_time) = self.iex_packet_header_struct(payload[0:40])
        
        if len(payload) != payload_len + 40: #the number fourty comes from the length of standard IEX header which is fourty bytes. the payload length (amount of data inside the message) should be equal to length of full IEX message (which includes header) minus the header length
            raise Exception("Invalid parser state; the length of UDP packet payload should be fourty plus the payload_len within IEX header")
        
        message_bytes = payload[40:]
        
        cur_offset = 0
        self.cur_packet_message_count = message_count
        for i in range(0, message_count):
            self.total_num_messages_processed = self.total_num_messages_processed + 1
            message_id = self.total_num_messages_processed

            (tuple_message_len) = struct.unpack("H", message_bytes[cur_offset:cur_offset+2])
            message_len = tuple_message_len[0]

            message_string = self.parse_iex_message(message_bytes[cur_offset+2:cur_offset+2+message_len],packet_capture_time_in_nanoseconds)
            cur_offset = cur_offset + 2 + message_len
            if message_string is not None:
                self.trades_output_file.write(message_string)

        if cur_offset != payload_len:
            raise Exception("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len")
        
        
    def parse_iex_message(self,message_payload,packet_capture_time_in_nanoseconds):
        message_type_byte = struct.unpack("c", message_payload[:1])[0]
        message_type = message_type_byte.decode() # convert from byte to char / string

        if message_type == 'T':
            trade_string = self.parse_trade_report_message(message_payload,packet_capture_time_in_nanoseconds)
            trade_string = ",".join([str(x) for x in trade_string])+',T\n'
        
            return trade_string
        else:
            return None


    def parse_trade_report_message(self,payload,packet_capture_time_in_nanoseconds):
        (sale_condition_flags, timestamp_raw, symbol_raw, size, price_raw, trade_id) = struct.unpack("=cQ8sIQQ", payload[1:])
        symbol = symbol_raw.decode().rstrip()
        collection_time_string = self.convert_epoch_nanoseconds_to_datetime_string(packet_capture_time_in_nanoseconds)

        price = price_raw * 1e-4

        return ( collection_time_string, symbol, size, price, trade_id)
    
    @staticmethod
    def convert_epoch_nanoseconds_to_datetime_string(nanoseconds_epoch, output_microseconds=False):
        epoch_seconds = floor(nanoseconds_epoch * 1e-9)
        epoch_partial_seconds = nanoseconds_epoch - int(epoch_seconds * 1e9)
        
        sending_timestamp_string_containing_date_and_time_to_second = datetime.datetime.utcfromtimestamp(epoch_seconds).strftime('%Y-%m-%d %H:%M:%S')
        
        if output_microseconds is False: #then output partial nanoseconds
            fractional_seconds_string = "%09d" % epoch_partial_seconds
        else:
            fractional_seconds_string = "%06d" % int(round(epoch_partial_seconds/1000.0)) #convert from nanoseconds to microseconds
        
        full_date_time_fractional_seconds_string = "%s.%s" % (sending_timestamp_string_containing_date_and_time_to_second, fractional_seconds_string)
        
        return_string = "%s" % (full_date_time_fractional_seconds_string)
        return return_string




iex_pcap_file_to_parse = sys.argv[1]
trades_output_file_name = "output.csv"

max_packets_to_parse = 1e9

num_price_levels_to_print = 3
parser = BasicPcapParser(iex_pcap_file_to_parse, trades_output_file_name)

parser.parse(max_packets_to_parse)

print("Finished parsing %s; closing all output files" % (iex_pcap_file_to_parse))
parser.close_all_files()
