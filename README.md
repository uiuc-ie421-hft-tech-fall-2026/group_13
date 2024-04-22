# Group_03_Project




## OneTick Database in Lab
Copyright 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license

This project helps deploy OneTick software on a server.
In particular, completely automates the deployment and logging of a OneTick server on a Vagrant VM.
Currently, we support the integration of the historical IEX data.




## Project Members:

* Venkata Sai Narayana Bavisetty (Sai) :  Sai is a final year Ph.D. student at the University of Illinois. You can find Sai's LinkedIn profile  [here](https://www.linkedin.com/in/venkata-sai-narayana-bavisetty-62814476/) and the webpage:[here](https://sai271828.github.io/sai/)

* Karthik Vasu : Karthik is a 5th year PhD student at the University of Illinois Urbana Champaign. You can find Karthik on [LinkedIn](https://www.linkedin.com/in/karthikvasu/) and [website](https://www.karthikvasu.com)

* Prathmesh Rathod: Prathmesh is a 2nd year Master's student at the University of Illinois. You can find Prathmesh on  [LinkedIn](https://www.linkedin.com/in/prathmesh-rathod/)  

## Setup

To set up this project, follow these steps:

1) Clone the repository by running the following command in your terminal:
```git clone git@gitlab.engr.illinois.edu:ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project.git```

2) Ensure that you have Vagrant and VirtualBox installed. Refer to the [instructions](https://gitlab.engr.illinois.edu/ie421_high_frequency_trading_spring_2024/ie421_hft_spring_2024_group_03/group_03_project/-/blob/main/docs/vagrant_setup.pptx?ref_type=heads) for installation details.

3) Navigate to the directory where you cloned the project in your terminal and run the following command:
```vagrant up```


## Downloading and loading data

### IEX data

Downloading, parsing and loading instructions for IEX data is stored in `parser/IEX`

## Technologies and Tools

- **Software and Libraries:** OneTick, Python, C++, Bash
- **Virtualization Tools:** Vagrant, VirtualBox
- **Hardware:** HFT lab Machine 04; 
        Machine Specifications: 6TB of space spread across eight 900GB hard drives configured in RAID6 format
- **CI/CD Tools:** (Specific tools to be decided)
- **Data Sources:** IEX data, OneTick SIP data


## Performance analysis

| DB Name            | Compression | Multi Threading | Original size (Bytes) | Size (Bytes) | Compression ratio | Loading speed (H:MM:SS) | Query 1 time (Server) | Query 2 time (Server) | Query 3 time (Server) | Query 4 time (Server) | Query 5 time (Server) | Query 6 time (Server) | Query 1 time (Client) | Query 2 time (Client) | Query 3 time (Client) | Query 4 time (Client) | Query 5 time (Client) | Query 6 time (Client) |
|--------------------|-------------|-----------------|------------------------|--------------|--------------------|-------------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|-----------------------|
| IEX_1NATIVE        | 1           | 2               | 255220560              | 225522056    | 39.33%             | 0:44:46                 | 0.03366661           | 0.072473049          | 0.174755812          | 16.90584493          | 46.86173177          | 58.1922576           | 0.403613806          | 0.541045189          | 0.708578825          | 16.50819421          | 42.99123002          | 83.40362763          |
| IEXNATIVE          | 2           | 2               | 255220560              | 225522056    | 39.33%             | 0:26:48                 | 0.039727211          | 0.061667204          | 0.257108212          | 15.59813195          | 46.70363331          | 68.3023639           | 0.372200251          | 0.685105085          | 1.154043913          | 16.10314846          | 43.28740455          | 81.39930582          |
| IEX_GZIPNATIVE     | 2           | 2               | 255220560              | 225522056    | 39.33%             | 0:29:12                 | 0.039685488          | 0.069255114          | 0.186587572          | 15.99623656          | 46.08524513          | 59.289592            | 0.355346441          | 0.788300753          | 1.313240291          | 15.72818136          | 42.68040188          | 0.61731029           |
| IEX_ZSTDNATIVE     | 2           | 2               | 255220560              | 225522056    | 40.08%             | 0:28:44                 | 0.049441099          | 0.062715769          | 0.299414396          | 15.45035601          | 49.81199408          | 72.8867676           | 0.385979176          | 0.833220244          | 1.366273403          | 15.48890257          | 42.2596798           | 79.46614766          |
| IEX_NO_OMDSEQNATIVE| 2           | 2               | 255220560              | 225522056    | 40.00%             | 0:27:58                 | 0.03585577           | 0.064631701          | 0.176574946          | 15.29045249          | 50.83258533          | 72.3332098           | 0.382524252          | 0.689903736          | 1.159334662          | 15.75370336          | 42.36270739          | 80.25317168          |



## Project Timeline and Phases

### Phase 1: Feb 15 - Mar 15
- Get access to OneTick software and complete the training modules available online.
- Secure access to the Fin-Tech Lab.
- Install Vagrant for automatic VM spin-up. Refer to relevant previous projects for guidance.
- Begin consolidation of documentation and prepare an initial presentation.
- Start parsing SIP and IEX data to feed into OneTick.
- Obtain access to OneTick data.
- Gain access to Strategy Studio for backtesting preparation.
- Review and analyze the CSV files from IEX and OneTick for data integration.

### Phase 2: Mar 15 - Apr 15
- Set up and test backtesting capabilities using OneTick Data.
- Acquire and integrate IEX data into the OneTick database.
- Similarly, prepare and execute backtesting for IEX data within the system.
- Continue to consolidate the project documentation, adding insights from the current phase, and refine the presentation and examples based on recent developments.

### Phase 3: Apr 15- May 15
- Explore and identify efficient methods for Read/Write operations within OneTick to enhance performance.
- Investigate the feasibility of implementing custom trading strategies within the project scope.
- Extend the OneTick database to include cryptocurrency data, ensuring a broader dataset for analysis and backtesting.

## Project Goals

### Minimum Target
- Access and training on OneTick software.
- Installation of Vagrant for VM management.
- Initial dataset parsing and loading into OneTick database.

### Expected Completion Goals
- Integration with Strategy Studio for backtesting.
- Comprehensive documentation covering setup, data handling, and backtesting processes.

### Reach Goals
- Optimization of database operations.
- Implementation of custom trading strategies.
- Inclusion of cryptocurrency data in the database.

# Team Contributions

## Venkata Sai Narayana Bavisetty (Sai) - Team Leader
- **Responsibilities:** 
    - Contribute to coding efforts across the project.
    - Develop and execute queries for the OneTick database.
    - Lead the creation and maintenance of project documentation.
    - Engage in data collection (DC) and modeling to support project objectives.
    - Act as the primary maintainer, coding leader, and coordinator for the project, ensuring seamless communication and integration of work across the team.

## Karthik Vasu
- **Responsibilities:** 
    - Contribute to coding efforts, with a focus on robustness and efficiency.
    - Develop and execute queries for the OneTick database, ensuring accurate and timely data retrieval.
    - Participate in the creation of project documentation, including technical guides and user manuals.
    - Engage in data collection and modeling to enhance the project's analytical capabilities.

## Prathmesh Rathod
- **Responsibilities:** 
    - Specialize in managing and optimizing the OneTick database, ensuring its performance and reliability for the project's needs.
    - Contribute to coding efforts, particularly in database interaction and data processing scripts.
    - Assist in the development and maintenance of project documentation, focusing on database management and operation sections.
    - Play a key role in data collection and analysis, utilizing the OneTick database's capabilities to support project objectives..

## External Resources

- **IEX Data:** Free market data for testing and development.
- **OneTick Software and License:** Essential for the project's core functionality.

## Final Deliverables

The project will culminate in the setup of an Onetick database containing financial data from IEX and potentially cryptocurrency markets. Detailed documentation will guide users on querying and updating the database, ensuring the project's long-term utility and accessibility. This comprehensive resource will serve as a foundational tool for financial data analysis and strategy backtesting within the Fin-tech lab.

<!--## Description 

This repository is divided into the following folders:

* notebooks : This folder contains notebooks we use before commiting to a python file.
* docs : This folder contains the documentation for this project. 
* config : This folder contains the config information.
* data : This folder contains all the data.
* utils : This folder contains the most common functions we will utilize. -->








