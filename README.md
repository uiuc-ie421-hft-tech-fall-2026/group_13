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

4) Now ssh into the VM
```vagrant ssh```

5) Encure that you have `onetickdb.zip` and `one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz` in the `\vagrant` folder.

6) Run the following command to setup the OneTick Database:
```./setup.sh```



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








