# IEX-PCAP file format

Every PCAP file begins with a global PCAP header, which contains the following fields:

- **Magic Number** (4 bytes): Typically d4 c3 b2 a1, but other values have special meanings. For instance, 4d 3c 2b 1a represents that the timestamps are in Nanoseconds instead of the usual microseconds.
- **Major Version** (2 bytes): Current version is 2.
- **Minor Version** (2 bytes): Current version is 4.
- **Reserved 1** (4 bytes): Not used anymore and usually 0.
- **Reserved 2** (4 bytes): Not used anymore and usually 0.
- **Snap Len** (32 bits): Maximum number of octets captured from each packet.
- **Link Type and additional information** (32 bits): Contains the link-layer type of packets in the file. For IEX, this is ethernet 01 00 00 00.

Following the global header, each PCAP packet is structured as follows:

- **PCAP Packet Header** :
  - **Timestamp Seconds** (4 bytes): Seconds from the UNIX epoch.
  - **Timestamp Microseconds** (4 bytes): Additional microseconds.
  - **Captured Length** (4 bytes): Packet length captured.
  - **Original Length** (4 bytes): Packet length sent, usually the same as Captured length.

The packet payload structure is as follows:

- Starts with an **Ethernet frame** (14 bytes), followed by an **IPv4 frame** (20 bytes), and ends with a **UDP frame** (8 bytes).
- The payload then includes an **IEX packet header** (40 bytes) followed by the **message length** (2 bytes), and ends with the actual **IEX message**.


> **Global PCAP header (24 bytes)**

> **PCAP packet header (16 bytes)**

> **Packet payload**
>
> - Ethernet frame (14 bytes)
>
> - IPv4 frame (20 bytes)
>
> - UDP frame (8 bytes)
>
> - IEX packet
>   - IEX Header (40 bytes)
>   - IEX message 1 len (2 bytes)
>   - IEX message 1
>   - IEX message 2 len (2 bytes)
>   - IEX message 2


### Reading the First 500 Bytes from IEX DEEP File for 14 Spec 2023

1. **Global PCAP Header (24 bytes)**:
   - `d4 c3 b2 a1 | 02 00 | 04 00 | 00 00 00 00 | 00 00 00 00`
   - `ff ff 00 00 | 01 00 00 00`

2. **PCAP Packet Header**:
   - `8d ed 02 65 | 70 e5 03 00`
   - `52 00 00 00 | 52 00 00 00`
     - Indicates packet length is 82 bytes (52 in Hex).

3. **Ethernet Frame**:
   - `01 00 5e 57 15 04 b8 59`
   - `9f f9 2d 53 08 00`

4. **IPv4 Frame**:
   - `45 00 00 44 00 00 00 00 40 11`
   - `c8 67 17 e2 9b 84 e9 d7 15 04`

5. **UDP Frame**:
   - `28 8a 28 8a 00 30 d4 ee`

6. **IEX Packet**:
   - **IEX Header (40 bytes)**:
     - `01 00 04 80 01 00 00 00 00 00 9e 4c 00 00`
     - `00 00 00 00 00 00 00 00 00 00 01 00 00 00 00 00`
     - `00 00 54 e0 71 c4 36 c0 84 17`
   - **No IEX Message** (Length is 0 for this packet).

7. **Next Packet**:
   - `8e ed 02 65 1f 08 04 00 52 00 00 00 52 00 00 00`
   - ... (Details similar to above, with no IEX message).

8. **Third Packet**:
   - `8e ed 02 65 07 a7 07 00 d7 05 00 00 d7 05 00 00`
   - ... (Details similar to above, with no IEX message).



The third packet starts

8e ed 02 65 07 a7 07 00 d7 05 00 00 d7 05 00 00

01 00 5e 57 15 04 b8 59 9f f9 2d 53 08 00 45 00

05 c9 00 00 00 00 40 11 c2 e2 17 e2 9b 84 e9 d7

15 04 28 8a 28 8a 05 b5 3e c1 01 00 04 80 01 00

00 00 00 00 9e 4c 85 05 43 00 00 00 00 00 00 00

00 00 01 00 00 00 00 00 00 00 ae 85 ec 09 37 c0

84 17 0a 00 53 4f 1e 46 ec 09 37 c0 84 17 13 00

50 00 1e 46 ec 09 37 c0 84 17 41 20 20 20 20 20

20 20 20 12 00 4f 4e 1e 46 ec 09 37 c0 84 17 41

20 20 20 20 20 20 20 16 00 48 54 1e 46 ec 09 37

c0 84 17 41 20 20 20 20 20 20 20 20 20 20 20 12

00 49 20 1e 46 ec 09 37 c0 84 17 41 20 20 20 20

20 20 20 13 00 50 00 73 49 ec 09 37 c0 84 17 41

41 20 20 20 20 20 20 20 12 00 4f 4e 73 49 ec 09

37 c0 84 17 41 41 20 20 20 20 20 20 16 00 48 54

73 49 ec 09 37 c0 84 17 41 41 20 20 20 20 20 20

20 20 20 20 12 00 49 20 73 49 ec 09 37 c0 84 17

41 41 20 20 20 20 20 20