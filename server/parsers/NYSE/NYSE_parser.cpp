/*------------------
Created By Aditya Dalal
Date: 11/28/2024
*/
#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <chrono>
#include <thread>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iomanip>
#include <string>

using namespace std;

class nyse_parser{
    private:
        struct packHeader{
            uint32_t sendTime;
            uint32_t sendTimeNS;
            uint32_t seqNum;
            uint16_t packetSize;
            uint8_t numMsgs;
            uint8_t flag;
        };
        struct message{
            uint64_t packetCaptureTime;
            uint64_t sendTime;
            uint64_t sendTimeNS;
            unsigned char* buffer;
            uint16_t msgSize;
            uint16_t msgType;
        };
        vector<uint8_t> bytes;
        vector<message> messageList;
        unsigned char* bufPointer;
        unsigned char* origPointer;
        string input_file;
        string output_file;
        int batch_size = 10000;
        //functions for parsing each message type:
        void parse100(stringstream& content, const message& message100){
            uint32_t sourceTimeNS = static_cast<uint32_t>(message100.buffer[7] << 24) | static_cast<uint32_t>(message100.buffer[6] << 16) | static_cast<uint32_t>(message100.buffer[5] << 8) | message100.buffer[4];
            uint32_t symbolIDX = static_cast<uint32_t>(message100.buffer[11] << 24) | static_cast<uint32_t>(message100.buffer[10] << 16) | static_cast<uint32_t>(message100.buffer[9] << 8) | message100.buffer[8];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message100.buffer[15] << 24) | static_cast<uint32_t>(message100.buffer[14] << 16) | static_cast<uint32_t>(message100.buffer[13] << 8) | message100.buffer[12];
            uint64_t orderID = (static_cast<uint64_t>(message100.buffer[23]) << 56) |(static_cast<uint64_t>(message100.buffer[22]) << 48) |(static_cast<uint64_t>(message100.buffer[21]) << 40) |(static_cast<uint64_t>(message100.buffer[20]) << 32) |static_cast<uint64_t>(message100.buffer[19] << 24) | static_cast<uint64_t>(message100.buffer[18] << 16) | static_cast<uint64_t>(message100.buffer[17] << 8) | message100.buffer[16];
            uint32_t price = static_cast<uint32_t>(message100.buffer[27] << 24) | static_cast<uint32_t>(message100.buffer[26] << 16) | static_cast<uint32_t>(message100.buffer[25] << 8) | message100.buffer[24];
            uint32_t volume = static_cast<uint32_t>(message100.buffer[31] << 24) | static_cast<uint32_t>(message100.buffer[30] << 16) | static_cast<uint32_t>(message100.buffer[29] << 8) | message100.buffer[28];
            char side;
            if(message100.buffer[32]==0x53) side = 'S';
            if(message100.buffer[32]==0x42) side = 'B';
            //Look into only displaying when the ascii values are not blank or null
            string firm = "";
            firm+=static_cast<char>(message100.buffer[47])+static_cast<char>(message100.buffer[36])+static_cast<char>(message100.buffer[35])+static_cast<char>(message100.buffer[34])+static_cast<char>(message100.buffer[33]);
            content << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << "," << orderID << "," << price << "," << volume << "," << static_cast<char>(message100.buffer[32]) << "," << firm;
        }
        void parse101(stringstream& content, const message& message101){
            uint32_t sourceTimeNS = static_cast<uint32_t>(message101.buffer[7] << 24) | static_cast<uint32_t>(message101.buffer[6] << 16) | static_cast<uint32_t>(message101.buffer[5] << 8) | message101.buffer[4];
            uint32_t symbolIDX = static_cast<uint32_t>(message101.buffer[11] << 24) | static_cast<uint32_t>(message101.buffer[10] << 16) | static_cast<uint32_t>(message101.buffer[9] << 8) | message101.buffer[8];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message101.buffer[15] << 24) | static_cast<uint32_t>(message101.buffer[14] << 16) | static_cast<uint32_t>(message101.buffer[13] << 8) | message101.buffer[12];
            uint64_t orderID = (static_cast<uint64_t>(message101.buffer[23]) << 56) |(static_cast<uint64_t>(message101.buffer[22]) << 48) |(static_cast<uint64_t>(message101.buffer[21]) << 40) |(static_cast<uint64_t>(message101.buffer[20]) << 32) |static_cast<uint64_t>(message101.buffer[19] << 24) | static_cast<uint64_t>(message101.buffer[18] << 16) | static_cast<uint64_t>(message101.buffer[17] << 8) | message101.buffer[16];
            uint32_t price = static_cast<uint32_t>(message101.buffer[27] << 24) | static_cast<uint32_t>(message101.buffer[26] << 16) | static_cast<uint32_t>(message101.buffer[25] << 8) | message101.buffer[24];
            uint32_t volume = static_cast<uint32_t>(message101.buffer[31] << 24) | static_cast<uint32_t>(message101.buffer[30] << 16) | static_cast<uint32_t>(message101.buffer[29] << 8) | message101.buffer[28];
            uint8_t positionChange = static_cast<uint8_t>(message101.buffer[32]);
            char side;
            if(message101.buffer[33]==0x53) side = 'S';
            if(message101.buffer[33]==0x42) side = 'B';
            content << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << "," << orderID << "," << price << "," << volume << "," << side << ",," <<positionChange;
        }
        void parse102(stringstream& content, const message& message102){
            uint32_t sourceTimeNS = static_cast<uint32_t>(message102.buffer[7] << 24) | static_cast<uint32_t>(message102.buffer[6] << 16) | static_cast<uint32_t>(message102.buffer[5] << 8) | message102.buffer[4];
            uint32_t symbolIDX = static_cast<uint32_t>(message102.buffer[11] << 24) | static_cast<uint32_t>(message102.buffer[10] << 16) | static_cast<uint32_t>(message102.buffer[9] << 8) | message102.buffer[8];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message102.buffer[15] << 24) | static_cast<uint32_t>(message102.buffer[14] << 16) | static_cast<uint32_t>(message102.buffer[13] << 8) | message102.buffer[12];
            uint64_t orderID = (static_cast<uint64_t>(message102.buffer[23]) << 56) |(static_cast<uint64_t>(message102.buffer[22]) << 48) |(static_cast<uint64_t>(message102.buffer[21]) << 40) |(static_cast<uint64_t>(message102.buffer[20]) << 32) |static_cast<uint64_t>(message102.buffer[19] << 24) | static_cast<uint64_t>(message102.buffer[18] << 16) | static_cast<uint64_t>(message102.buffer[17] << 8) | message102.buffer[16];
            content << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << "," << orderID <<",,,,,,,";
        }
        void parse103(stringstream& content, const message& message103){
            uint32_t sourceTimeNS = static_cast<uint32_t>(message103.buffer[7] << 24) | static_cast<uint32_t>(message103.buffer[6] << 16) | static_cast<uint32_t>(message103.buffer[5] << 8) | message103.buffer[4];
            uint32_t symbolIDX = static_cast<uint32_t>(message103.buffer[11] << 24) | static_cast<uint32_t>(message103.buffer[10] << 16) | static_cast<uint32_t>(message103.buffer[9] << 8) | message103.buffer[8];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message103.buffer[15] << 24) | static_cast<uint32_t>(message103.buffer[14] << 16) | static_cast<uint32_t>(message103.buffer[13] << 8) | message103.buffer[12];
            uint64_t orderID = (static_cast<uint64_t>(message103.buffer[23]) << 56) |(static_cast<uint64_t>(message103.buffer[22]) << 48) |(static_cast<uint64_t>(message103.buffer[21]) << 40) |(static_cast<uint64_t>(message103.buffer[20]) << 32) |static_cast<uint64_t>(message103.buffer[19] << 24) | static_cast<uint64_t>(message103.buffer[18] << 16) | static_cast<uint64_t>(message103.buffer[17] << 8) | message103.buffer[16];
            uint32_t tradeID = static_cast<uint32_t>(message103.buffer[27] << 24) | static_cast<uint32_t>(message103.buffer[26] << 16) | static_cast<uint32_t>(message103.buffer[25] << 8) | message103.buffer[24];
            uint32_t price = static_cast<uint32_t>(message103.buffer[31] << 24) | static_cast<uint32_t>(message103.buffer[30] << 16) | static_cast<uint32_t>(message103.buffer[29] << 8) | message103.buffer[28];
            uint32_t volume = static_cast<uint32_t>(message103.buffer[35] << 24) | static_cast<uint32_t>(message103.buffer[34] << 16) | static_cast<uint32_t>(message103.buffer[33] << 8) | message103.buffer[32];
            uint8_t printFlag = static_cast<uint8_t>(message103.buffer[36]);
            char trd1 = static_cast<char>(message103.buffer[38]);
            char trd2 = static_cast<char>(message103.buffer[39]);
            char trd3 = static_cast<char>(message103.buffer[40]);
            char trd4 = static_cast<char>(message103.buffer[41]);
            
            //Look into only displaying when the ascii values are not blank or null
            content << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << "," << orderID << "," << price << "," << volume << ",,,," << printFlag << "," <<trd1 <<"," <<trd2 <<"," <<trd3<<"," <<trd4;
        }
        void parse104(stringstream& content, const message& message104){
            uint32_t sourceTimeNS = static_cast<uint32_t>(message104.buffer[7] << 24) | static_cast<uint32_t>(message104.buffer[6] << 16) | static_cast<uint32_t>(message104.buffer[5] << 8) | message104.buffer[4];
            uint32_t symbolIDX = static_cast<uint32_t>(message104.buffer[11] << 24) | static_cast<uint32_t>(message104.buffer[10] << 16) | static_cast<uint32_t>(message104.buffer[9] << 8) | message104.buffer[8];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message104.buffer[15] << 24) | static_cast<uint32_t>(message104.buffer[14] << 16) | static_cast<uint32_t>(message104.buffer[13] << 8) | message104.buffer[12];
            uint64_t orderID = (static_cast<uint64_t>(message104.buffer[23]) << 56) |(static_cast<uint64_t>(message104.buffer[22]) << 48) |(static_cast<uint64_t>(message104.buffer[21]) << 40) |(static_cast<uint64_t>(message104.buffer[20]) << 32) |static_cast<uint64_t>(message104.buffer[19] << 24) | static_cast<uint64_t>(message104.buffer[18] << 16) | static_cast<uint64_t>(message104.buffer[17] << 8) | message104.buffer[16];
            uint64_t newOrderID = (static_cast<uint64_t>(message104.buffer[31]) << 56) |(static_cast<uint64_t>(message104.buffer[30]) << 48) |(static_cast<uint64_t>(message104.buffer[29]) << 40) |(static_cast<uint64_t>(message104.buffer[28]) << 32) |static_cast<uint64_t>(message104.buffer[27] << 24) | static_cast<uint64_t>(message104.buffer[26] << 16) | static_cast<uint64_t>(message104.buffer[25] << 8) | message104.buffer[24];
            uint32_t volume = static_cast<uint32_t>(message104.buffer[39] << 24) | static_cast<uint32_t>(message104.buffer[38] << 16) | static_cast<uint32_t>(message104.buffer[37] << 8) | message104.buffer[36];
            uint32_t price = static_cast<uint32_t>(message104.buffer[35] << 24) | static_cast<uint32_t>(message104.buffer[34] << 16) | static_cast<uint32_t>(message104.buffer[33] << 8) | message104.buffer[32];
            char side = static_cast<char>(message104.buffer[40]);
            //Look into only displaying when the ascii values are not blank or null
            content << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << "," << orderID << "," << price << "," << volume << "," << side << ",,,,,,,," <<newOrderID;
        }
        void parse106(stringstream& content, const message& message100){
            uint32_t sourceTime = static_cast<uint32_t>(message100.buffer[7] << 24) | static_cast<uint32_t>(message100.buffer[6] << 16) | static_cast<uint32_t>(message100.buffer[5] << 8) | message100.buffer[4];
            uint32_t sourceTimeNS = static_cast<uint32_t>(message100.buffer[11] << 24) | static_cast<uint32_t>(message100.buffer[10] << 16) | static_cast<uint32_t>(message100.buffer[9] << 8) | message100.buffer[8];
            uint32_t symbolIDX = static_cast<uint32_t>(message100.buffer[15] << 24) | static_cast<uint32_t>(message100.buffer[14] << 16) | static_cast<uint32_t>(message100.buffer[13] << 8) | message100.buffer[12];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message100.buffer[19] << 24) | static_cast<uint32_t>(message100.buffer[18] << 16) | static_cast<uint32_t>(message100.buffer[17] << 8) | message100.buffer[16];
            uint64_t orderID = (static_cast<uint64_t>(message100.buffer[27]) << 56) |(static_cast<uint64_t>(message100.buffer[26]) << 48) |(static_cast<uint64_t>(message100.buffer[25]) << 40) |(static_cast<uint64_t>(message100.buffer[24]) << 32) |static_cast<uint64_t>(message100.buffer[23] << 24) | static_cast<uint64_t>(message100.buffer[22] << 16) | static_cast<uint64_t>(message100.buffer[21] << 8) | message100.buffer[20];
            uint32_t price = static_cast<uint32_t>(message100.buffer[31] << 24) | static_cast<uint32_t>(message100.buffer[30] << 16) | static_cast<uint32_t>(message100.buffer[39] << 8) | message100.buffer[28];
            uint32_t volume = static_cast<uint32_t>(message100.buffer[35] << 24) | static_cast<uint32_t>(message100.buffer[34] << 16) | static_cast<uint32_t>(message100.buffer[33] << 8) | message100.buffer[32];
            char side = static_cast<char>(message100.buffer[36]);

            //Look into only displaying when the ascii values are not blank or null
            string firm = "";
            firm+=static_cast<char>(message100.buffer[41])+static_cast<char>(message100.buffer[40])+static_cast<char>(message100.buffer[39])+static_cast<char>(message100.buffer[38])+static_cast<char>(message100.buffer[37]);
            content << sourceTime << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << "," << orderID << "," << price << "," << volume << "," << side << "," << firm;
        }
        void parse110(stringstream& content, const message& message110){
            uint32_t sourceTimeNS = static_cast<uint32_t>(message110.buffer[7] << 24) | static_cast<uint32_t>(message110.buffer[6] << 16) | static_cast<uint32_t>(message110.buffer[5] << 8) | message110.buffer[4];
            uint32_t symbolIDX = static_cast<uint32_t>(message110.buffer[11] << 24) | static_cast<uint32_t>(message110.buffer[10] << 16) | static_cast<uint32_t>(message110.buffer[9] << 8) | message110.buffer[8];
            uint32_t symbolSeqNum = static_cast<uint32_t>(message110.buffer[15] << 24) | static_cast<uint32_t>(message110.buffer[14] << 16) | static_cast<uint32_t>(message110.buffer[13] << 8) | message110.buffer[12];
            uint32_t tradeID = static_cast<uint32_t>(message110.buffer[19] << 24) | static_cast<uint32_t>(message110.buffer[18] << 16) | static_cast<uint32_t>(message110.buffer[17] << 8) | message110.buffer[16];
            uint32_t price = static_cast<uint32_t>(message110.buffer[23] << 24) | static_cast<uint32_t>(message110.buffer[22] << 16) | static_cast<uint32_t>(message110.buffer[21] << 8) | message110.buffer[20];
            uint32_t volume = static_cast<uint32_t>(message110.buffer[27] << 24) | static_cast<uint32_t>(message110.buffer[26] << 16) | static_cast<uint32_t>(message110.buffer[25] << 8) | message110.buffer[24];
            uint8_t printFlag = static_cast<uint8_t>(message110.buffer[28]);
            char trd1 = static_cast<char>(message110.buffer[29]);
            char trd2 = static_cast<char>(message110.buffer[30]);
            char trd3 = static_cast<char>(message110.buffer[31]);
            char trd4 = static_cast<char>(message110.buffer[32]);
            
            //Look into only displaying when the ascii values are not blank or null
            content << "," << sourceTimeNS << "," << symbolIDX << "," << symbolSeqNum << ",," << price << "," << volume << ",,,," << printFlag << "," <<trd1 <<"," <<trd2 <<"," <<trd3<<"," <<trd4<<","<<tradeID;
        }

    public:
        nyse_parser(int batch, string inputFile, string outputFile){
            batch_size = batch;
            input_file = inputFile;
            output_file = outputFile;

            //open and store the bytes into a vector:
            ifstream input(input_file,ios::binary);
            if(!input.is_open()){
                cout << "Could not open file " << input_file << "."<< endl;
                //add exception handling
            }

            char byte;
            input.seekg(0, ios::end);
            streamsize fileSize = input.tellg();
            input.seekg(0, ios::beg);
            bytes.reserve(fileSize);
            vector<char> buffer(2048);
            while (input.read(buffer.data(), buffer.size())) {
                bytes.insert(bytes.end(), buffer.begin(), buffer.begin() + input.gcount());
            }
            bytes.insert(bytes.end(), buffer.begin(), buffer.begin() + input.gcount());
            cout << bytes.size() << endl;
            //skip the global header-24 bytes:
            bytes.erase(bytes.begin(),bytes.begin()+24);

            //copy bytes to array:
            unsigned char* buf = new unsigned char[bytes.size()];
            bufPointer = buf;
            origPointer = buf;
            copy(bytes.begin(),bytes.end(),buf);
        }

        ~nyse_parser(){
            delete origPointer;
        }

        void parse(){
            ofstream output(output_file);
            if(!output.is_open()){ 
                cout << "Could not open file " << output_file <<"." << endl;
                //add exception handling
            }
            output << "SendTime,SendTimeNS,MsgSize,MsgType,SourceTime,SourceTimeNS,SymbolIndex,SymbolSeqNum,OrderID,Price,Volume,Side,Firm,PositionChange,PrintFlag,Trd1,Trd2,Trd3,Trd4,TradeID" << endl;
            int byteNum = bytes.size();
            int packetNum = 0;
            int batchNum = 0;
            messageList.reserve(1000);
            packHeader temp;
            while(byteNum > 0){
                //get packet length to avoid having to check for VLAN trailer:
                uint32_t pcapLength = (static_cast<uint32_t>((static_cast<uint16_t>(bufPointer[11])<<8) | bufPointer[10])<<16) | ((static_cast<uint16_t>(bufPointer[9])<<8) | bufPointer[8]);
                uint64_t packetCaptureTimeTotal = (static_cast<uint32_t>((static_cast<uint16_t>(bufPointer[3])<<8) | bufPointer[2])<<16) | ((static_cast<uint16_t>(bufPointer[1])<<8) | bufPointer[0]) + (static_cast<uint32_t>((static_cast<uint16_t>(bufPointer[7])<<8) | bufPointer[6])<<16) | ((static_cast<uint16_t>(bufPointer[5])<<8) | bufPointer[4]);
                //skip pcap packet header - 16 bytes and skip network headers:
                bufPointer+=16;
                byteNum-=16;

                //skip networks headers-46 bytes
                bufPointer+=46;
                byteNum-=46;
                
                //NYSE packet header-16 bytes
                // temp.pcapLen = pcapLength;
                temp.packetSize = static_cast<uint16_t>(bufPointer[1] << 8) | bufPointer[0];
                // temp.flag = bufPointer[2];
                // temp.numMsgs = bufPointer[3];
                // temp.seqNum = static_cast<uint32_t>(bufPointer[7] << 24) | static_cast<uint32_t>(bufPointer[6] << 16) | static_cast<uint32_t>(bufPointer[5] << 8) | bufPointer[4];
                temp.sendTime = static_cast<uint32_t>(bufPointer[11] << 24) | static_cast<uint32_t>(bufPointer[10] << 16) | static_cast<uint32_t>(bufPointer[9] << 8) | bufPointer[8];
                temp.sendTimeNS = static_cast<uint32_t>(bufPointer[15] << 24) | static_cast<uint32_t>(bufPointer[14] << 16) | static_cast<uint32_t>(bufPointer[13] << 8) | bufPointer[12];
                // headerList.push_back(temp);
                //parse each specific message type:
                // cout << "Parsed message " <<temp.packetSize <<" " << pcapLength << endl;
                int count = 0;
                message tempMessage;
                unsigned char* tempPointer = bufPointer;
                tempPointer+=16;
                while(count <(temp.packetSize-16)){
                    tempMessage.packetCaptureTime = packetCaptureTimeTotal;
                    tempMessage.sendTime = temp.sendTime;
                    tempMessage.sendTimeNS = temp.sendTimeNS;
                    tempMessage.buffer = tempPointer;
                    tempMessage.msgSize = static_cast<uint16_t>(tempPointer[1] << 8) | tempPointer[0];
                    tempMessage.msgType = static_cast<uint16_t>(tempPointer[3] << 8) | tempPointer[2];
                    count+=tempMessage.msgSize;
                    tempPointer+=tempMessage.msgSize;
                    messageList.push_back(tempMessage);
                }
                //write to csv
                if(messageList.size()>batch_size){
                    // cout << "batch " << batchNum << " completed" << endl;
                    writeToFile(messageList,output);
                    messageList.clear();
                    batchNum++;
                }
                //proceed to next package:
                bufPointer+=pcapLength;
                bufPointer-=46;
                byteNum-=pcapLength;
                byteNum+=46;
                packetNum++;
            }

            if(!messageList.empty()){
                writeToFile(messageList,output);
            }
            cout << packetNum << endl;
            output.close();
        }

        void writeToFile(const vector<message>& messList, ofstream& outputFile){
            stringstream content;
            for(const message& tempM: messList){
                content <<tempM.packetCaptureTime << "," << tempM.sendTime << "," << tempM.sendTimeNS << "," << tempM.msgSize << "," << tempM.msgType << ",";
                if(tempM.msgType==100) parse100(content,tempM);
                if(tempM.msgType==101) parse101(content,tempM);
                if(tempM.msgType==102) parse102(content,tempM);
                if(tempM.msgType==103) parse103(content,tempM);
                if(tempM.msgType==104) parse104(content,tempM);
                if(tempM.msgType==106) parse106(content,tempM);
                if(tempM.msgType==110) parse110(content,tempM);
                content << "\n";
            }
            outputFile << content.str();
        }
};

//used for testing
// int main(){
//     string in = "NYSE_example.pcap";
//     string out = "orderbook.csv";
//     auto start = chrono::high_resolution_clock::now();
//     nyse_parser pcap(10000,in,out);
//     pcap.parse();
//     auto end = chrono::high_resolution_clock::now();
//     std::chrono::duration<double> struct_duration = end - start;
//     std::cout << "Time: " << struct_duration.count() << " seconds\n";
//     return 0 ;
// }