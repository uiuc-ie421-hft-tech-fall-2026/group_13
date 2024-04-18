# IEX-PCAP file format

Every PCAP file begins with a global PCAP header, highlighted in Yellow, which contains the following fields:

- **Magic Number** (4 bytes): Typically d4 c3 b2 a1, but other values have special meanings. For instance, 4d 3c 2b 1a represents that the timestamps are in Nanoseconds instead of the usual microseconds.
- **Major Version** (2 bytes): Current version is 2.
- **Minor Version** (2 bytes): Current version is 4.
- **Reserved 1** (4 bytes): Not used anymore and usually 0.
- **Reserved 2** (4 bytes): Not used anymore and usually 0.
- **Snap Len** (32 bits): Maximum number of octets captured from each packet.
- **Link Type and additional information** (32 bits): Contains the link-layer type of packets in the file. For IEX, this is ethernet 01 00 00 00.

Following the global header, each PCAP packet is structured as follows:

- **PCAP Packet Header** (highlighted in green):
  - **Timestamp Seconds** (4 bytes): Seconds from the UNIX epoch.
  - **Timestamp Microseconds** (4 bytes): Additional microseconds.
  - **Captured Length** (4 bytes): Packet length captured.
  - **Original Length** (4 bytes): Packet length sent, usually the same as Captured length.

The packet payload structure is as follows:

- Starts with an **Ethernet frame** (14 bytes), followed by an **IPv4 frame** (20 bytes), and ends with a **UDP frame** (8 bytes).
- The payload then includes an **IEX packet header** (40 bytes) followed by the actual **IEX message**.
- Each IEX message is preceded by a two-byte length indicator.

This organization ensures that each packet in the PCAP file is properly formatted and can be interpreted correctly.