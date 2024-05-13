# OneTick Database in Lab

Copyright 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license.

This project facilitates the deployment of OneTick software on a server, automating the deployment and logging of a OneTick server on a Vagrant VM. Currently, the project supports the integration of historical IEX data.

## Project Members

* **Venkata Sai Narayana Bavisetty (Sai)**: Sai is a final year Ph.D. student at the University of Illinois. You can find Sai on [LinkedIn](https://www.linkedin.com/in/venkata-sai-narayana-bavisetty-62814476/) and [website](https://sai271828.github.io/sai/).

* **Karthik Vasu**: Karthik is a 5th year Ph.D. student at the University of Illinois Urbana Champaign. You can find Karthik on [LinkedIn](https://www.linkedin.com/in/karthikvasu/) and [website](https://www.karthikvasu.com).

* **Prathmesh Rathod**: Prathmesh is a 2nd year Master's student at the University of Illinois. You can find Prathmesh on [LinkedIn](https://www.linkedin.com/in/prathmesh-rathod/).

## Server

To set up the server, refer to the instructions in [Server](/server/).

## Client

To set up the OneTick Client, refer to the instructions in [Client](/client).

## Strategy Studio

To set up a Strategy Studio VM with the OneTick client, refer to the instructions in [Strategy Studio](/strategystudioubuntu2004).

## Technologies and Tools

- **Software and Libraries**: OneTick, Python, C++, Bash, RCM-X Strategy Studio
- **Virtualization Tools**: Vagrant, VirtualBox
- **Data Sources**: [IEX Market Data](https://iextrading.com/trading/market-data/)
- **Hardware Specifications**:
  - **Processor Name**: Intel(R) Xeon(R) CPU E5-2620 0 @ 2.00GHz
  - **Execution Technology**: 6 cores and 12 threads
  - **Memory Technology**: 64-bit
  - **Processor Cache**:
    - Internal L1 cache: 192 KB
    - Internal L2 cache: 1536 KB
    - Internal L3 cache: 15360 KB
  - **Memory**: 8 x 900GB WD9001BKHG-02D22 drives in RAID 5




## Team Contributions

### Venkata Sai Narayana Bavisetty - Team Leader
  - Optimized the IEX parser code for efficient performance.
  - Contributed to cleaning the codebase and added comments for readability.
  - Authored comprehensive Readme files to explain repository modules.
  - Developed a logger module for convenient logging and debugging.
  - Played a role in testing, debugging, and integrating SS for codebase stability.

### Karthik Vasu 
  - Spearheaded the development of a C++ parser for IEX data.
  - Automated downloading, parsing, and loading of IEX data with versatile scripts.
  - Debugged loading issues for seamless system functionality.
  - Optimized system performance and scalability with best practices.


### Prathmesh Rathod 
  - Automated setup of the OneTick Server to streamline processes.
  - Enhanced project clarity and navigability with detailed README files.
  - Conducted thorough code reviews and testing to identify and resolve bugs.
  - Created demo videos showcasing software capabilities and project functionality.