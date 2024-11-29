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
struct packHeader{
    uint32_t sendTime;
    uint32_t sendTimeNS;
    uint32_t seqNum;
    uint32_t pcapLen;
    uint16_t packetSize;
    uint8_t numMsgs;
    uint8_t flag;
};

void writeToFile(const vector<packHeader>& packList, ofstream& outputFile){
    stringstream content;
    for(const packHeader& temp: packList){
        content << temp.pcapLen << "," << temp.packetSize << "," << static_cast<int>(temp.flag) << "," << static_cast<int>(temp.numMsgs) << "," << temp.seqNum << "," << temp.sendTime << "," << temp.sendTimeNS << "\n";
    }
    outputFile << content.str();

}

int main(){
    int batch_size = 10000;
    string input_file = "NYSE_example.pcap";
    string output_file = "orderbook.csv";
    ofstream output(output_file);
    if(!output.is_open()){ 
        cout << "Could not open file " << output_file <<"." << endl;
        return 1;
    }
    
    output << "PcapLen,PktSize,DeliveryFlag,NumberMsgs,SeqNum,SendTime,SendTimeNs" << endl;
    ifstream input(input_file,ios::binary);
    if(!input.is_open()){
        cout << "Could not open file " << input_file << "."<< endl;
        return 1;
    }

    char byte;
    vector<uint8_t> bytes;
    string halfByteString = "";
    while(input.get(byte)){
        // halfByteString+=byte;
        bytes.push_back(byte);
    }
    //number of total pcaps
    cout << bytes.size() << endl;
    //print out pcaps
    // for (int i = 0; i < 1000;i++) {
    //     output << std::hex << std::setw(2) << std::setfill('0') << (int)bytes[i] << " ";
    // }

    //skip the global header-24 bytes:
    bytes.erase(bytes.begin(),bytes.begin()+24);

    //copy bytes to array:
    unsigned char* buf = new unsigned char[bytes.size()];
    unsigned char* bufPointer = buf;
    copy(bytes.begin(),bytes.end(),buf);
    cout << "finished" << endl;

    //test on packet 1:
    // bufPointer+= 62;
    // packHeader temp;
    // temp.packetSize = static_cast<uint16_t>(bufPointer[1] << 8) | bufPointer[0];
    // temp.flag = bufPointer[2];
    // temp.numMsgs = bufPointer[3];
    // temp.seqNum = static_cast<uint32_t>(bufPointer[7] << 24) | static_cast<uint32_t>(bufPointer[6] << 16) | static_cast<uint32_t>(bufPointer[5] << 8) | bufPointer[4];
    // temp.sendTime = static_cast<uint32_t>(bufPointer[11] << 24) | static_cast<uint32_t>(bufPointer[10] << 16) | static_cast<uint32_t>(bufPointer[9] << 8) | bufPointer[8];
    // temp.sendTimeNS = static_cast<uint32_t>(bufPointer[15] << 24) | static_cast<uint32_t>(bufPointer[14] << 16) | static_cast<uint32_t>(bufPointer[13] << 8) | bufPointer[12];
    // output << temp.packetSize << "," << static_cast<int>(temp.flag) << "," << static_cast<int>(temp.numMsgs) << "," << temp.seqNum << "," << temp.sendTime << "," << temp.sendTimeNS << "\n";
    // bufPointer+=static_cast<int>(temp.packetSize);
    // bufPointer+=62;

    // //packet 2:
    // packHeader temp2;
    // temp2.packetSize = static_cast<uint16_t>(bufPointer[1] << 8) | bufPointer[0];
    // temp2.flag = bufPointer[2];
    // temp2.numMsgs = bufPointer[3];
    // temp2.seqNum = static_cast<uint32_t>(bufPointer[7] << 24) | static_cast<uint32_t>(bufPointer[6] << 16) | static_cast<uint32_t>(bufPointer[5] << 8) | bufPointer[4];
    // temp2.sendTime = static_cast<uint32_t>(bufPointer[11] << 24) | static_cast<uint32_t>(bufPointer[10] << 16) | static_cast<uint32_t>(bufPointer[9] << 8) | bufPointer[8];
    // temp2.sendTimeNS = static_cast<uint32_t>(bufPointer[15] << 24) | static_cast<uint32_t>(bufPointer[14] << 16) | static_cast<uint32_t>(bufPointer[13] << 8) | bufPointer[12];
    // output << temp2.packetSize << "," << static_cast<int>(temp2.flag) << "," << static_cast<int>(temp2.numMsgs) << "," << temp2.seqNum << "," << temp2.sendTime << "," << temp2.sendTimeNS << "\n";
    int byteNum = bytes.size();
    int packetNum = 0;
    int batchNum = 0;
    vector<packHeader> headerList;
    headerList.reserve(10000);
    while(byteNum > 0){
        //get packet length to avoid having to check for VLAN trailer:
        uint32_t pcapLength = (static_cast<uint32_t>((static_cast<uint16_t>(bufPointer[11])<<8) | bufPointer[10])<<16) | ((static_cast<uint16_t>(bufPointer[9])<<8) | bufPointer[8]);
        //skip pcap packet header - 16 bytes
        bufPointer+=16;
        byteNum-=16;

        //skip networks headers-46 bytes
        bufPointer+=46;
        byteNum-=46;
        
        //NYSE packet header-16 bytes
        packHeader temp;
        temp.pcapLen = pcapLength;
        temp.packetSize = static_cast<uint16_t>(bufPointer[1] << 8) | bufPointer[0];
        temp.flag = bufPointer[2];
        temp.numMsgs = bufPointer[3];
        temp.seqNum = static_cast<uint32_t>(bufPointer[7] << 24) | static_cast<uint32_t>(bufPointer[6] << 16) | static_cast<uint32_t>(bufPointer[5] << 8) | bufPointer[4];
        temp.sendTime = static_cast<uint32_t>(bufPointer[11] << 24) | static_cast<uint32_t>(bufPointer[10] << 16) | static_cast<uint32_t>(bufPointer[9] << 8) | bufPointer[8];
        temp.sendTimeNS = static_cast<uint32_t>(bufPointer[15] << 24) | static_cast<uint32_t>(bufPointer[14] << 16) | static_cast<uint32_t>(bufPointer[13] << 8) | bufPointer[12];
        headerList.push_back(temp);
        //parse each specific message type:
        // cout << "Parsed message " <<temp.packetSize <<" " << pcapLength << endl;


        //write to csv
        if(headerList.size()>batch_size){
            cout << "batch " << batchNum << " completed" << endl;
            writeToFile(headerList,output);
            headerList.clear();
            batchNum++;
        }
        //proceed to next package:
        bufPointer+=pcapLength;
        bufPointer-=46;
        byteNum-=pcapLength;
        byteNum+=46;
        packetNum++;
    }

    if(!headerList.empty()){
        writeToFile(headerList,output);
    }

    cout << packetNum << endl;
    input.close();
    output.close();
    

    return 0;
}