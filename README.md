# group_03_project




## OneTick Database in Lab
Copyright 2023 University of Illinois Board of Trustees. All Rights Reserved. Licensed under the MIT license


The goal of this project is to deploy the OneTick software on the servers at the Fin-tech lab.
We plan to use DevOps inorder to automate the spin up of the VM. For the data, we plan to use two sources. 
Namely, the SIP data from OneTick and the IEX data that is freely available.
Further, we plan to integrate this with strategy studio in order to backtest strategies.
Finally, we also plan to have documentation for all the automation scripts.



## Project Members:

* Venkata Sai Narayana Bavisetty (Sai) :  Sai is a final year Ph.D. student at the University of Illinois. You can find Sai's LinkedIn profile  [here](https://www.linkedin.com/in/venkata-sai-narayana-bavisetty-62814476/) and the webpage:[here](https://sai271828.github.io/sai/)

* Karthik Vasu : Karthik is a 5th year PhD student at the University of Illinois Urbana Champaign. You can find Karthik on [LinkedIn](https://www.linkedin.com/in/karthikvasu/) and [website](https://www.karthikvasu.com)

* Prathmsh Rathod: Prathmesh is a 2nd year Master's student at the University of Illinois. You can find Prathmesh on  [LinkedIn](https://www.linkedin.com/in/prathmesh-rathod/)  

## Setup

Here we will write down how to set up this project. We will mention the softwares needed and any other packages that need to be installed.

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

## Individual Contributions

- **Sai:** Acting as the team leader and main coordinator, Sai will lead the coding efforts, database management, and documentation, ensuring the project's technical and administrative success.
- **Karthik:** Karthik will contribute to coding, database queries, and documentation, focusing on the technical aspects of the project.
- **Prathmesh:** Prathmesh will handle specific OneTick database operations, contributing to the project's data management strategy.

## External Resources

- **IEX Data:** Free market data for testing and development.
- **OneTick Software and License:** Essential for the project's core functionality.

## Final Deliverables

The project will culminate in the setup of an Onetick database containing financial data from IEX and potentially cryptocurrency markets. Detailed documentation will guide users on querying and updating the database, ensuring the project's long-term utility and accessibility. This comprehensive resource will serve as a foundational tool for financial data analysis and strategy backtesting within the Fin-tech lab.

## Description 

This repository is divided into the following folders:

* notebooks : This folder contains notebooks we use before commiting to a python file.
* docs : This folder contains the documentation for this project. 
* config : This folder contains the config information.
* data : This folder contains all the data.
* utils : This folder contains the most common functions we will utilize.

















