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
- The payload then includes an **IEX packet header** (40 bytes) followed by the **message length** (2 bytes), and ends with the actual **IEX message**.



> Global PCAP header (24 bytes)

> PCAP packet header (16 bytes)

> Packet payload
> 
> - Ethernet frame (14 bytes)
> 
> - IPv4 frame (20 bytes)
> 
> - UDP frame (8 bytes)
> 
> - IEX packet
> 
>    - IEX Header (40 bytes)
> 
>    - IEX message 1 len (2 bytes)
> 
>    - IEX message 1
> 
>    - IEX message 2 len (2 bytes)
> 
>    - IEX message 2
```html
<div style="background-color: #f9f9f9; padding: 10px; border-radius: 5px; margin-bottom: 10px;">
    <strong>Global PCAP header (24 bytes)</strong>
</div>

<div style="background-color: #f9f9f9; padding: 10px; border-radius: 5px; margin-bottom: 10px;">
    <strong>PCAP packet header (16 bytes)</strong>
</div>

<div style="background-color: #f9f9f9; padding: 10px; border-radius: 5px; margin-bottom: 10px;">
    <strong>Packet payload</strong>
    <ul>
        <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">Ethernet frame (14 bytes)</li>
        <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">IPv4 frame (20 bytes)</li>
        <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">UDP frame (8 bytes)</li>
        <li style="background-color: #f9f9f9; padding: 5px; border-radius: 3px; margin-top: 5px;">IEX packet
            <ul>
                <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">IEX Header (40 bytes)</li>
                <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">IEX message 1 len (2 bytes)</li>
                <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">IEX message 1</li>
                <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">IEX message 2 len (2 bytes)</li>
                <li style="background-color: #f0f0f0; padding: 5px; border-radius: 3px; margin-top: 5px;">IEX message 2</li>
            </ul>
        </li>
    </ul>
</div>
```

Below we demonstrate by writing the first 500 bytes from IEX DEEP file for 14 Spec 2023.

The first part in Yellow is the Global PCAP header:

d4 c3 b2 a1 | 02 00 | 04 00 | 00 00 00 00 | 00 00 00 00

ff ff 00 00 | 01 00 00 00

The PCAP packet starts here:

This is the PCAP header

8d ed 02 65 | 70 e5 03 00

52 00 00 00 | 52 00 00 00

This for instance tells us that the packet len is 82 bytes (52 in Hex).

Next comes the ethernet frame:

01 00 5e 57 15 04 b8 59

9f f9 2d 53 08 00

Second comes the IPv4 frame:

45 00 00 44 00 00 00 00 40 11

c8 67 17 e2 9b 84 e9 d7 15 04

Finally we have the UDP Frame:

28 8a 28 8a 00 30

d4 ee

From here on starts the actual IEX packet. However, IEX packet has its on header of length 40 bytes.

01 00 04 80 01 00 00 00 00 00 9e 4c 00 00

00 00 00 00 00 00 00 00 00 00 01 00 00 00 00 00

00 00 54 e0 71 c4 36 c0 84 17

If you add up everything so far, you should see the packet length is already at 82 this means for this packet the length of the IEX message is 0!

So now starts the next packet

8e ed 02 65 1f 08 04 00 52 00 00 00 52 00 00 00

01 00 5e 57 15 04 b8 59 9f f9 2d 53 08 00 45 00

00 44 00 00 00 00 40 11 c8 67 17 e2 9b 84 e9 d7

15 04 28 8a 28 8a 00 30 2a 74 01 00 04 80 01 00

00 00 00 00 9e 4c 00 00 00 00 00 00 00 00 00 00

00 00 01 00 00 00 00 00 00 00 77 1f f9 ff 36 c0

84 17

The hird packet starts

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