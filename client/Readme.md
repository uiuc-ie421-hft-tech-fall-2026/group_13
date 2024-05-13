## Client Setup Instructions

OneTick servers require a OneTick Client installation to connect and query. This section provides a guide on setting up the Client to query the tick server.

OneTick offers numerous methods to query from a database. We provide python queries to connect to a OneTick database and query the data into pandas dataframe [queries](\group_03_project\client\OMD\queries). To learn about using the other forms visit the [OneTick Academy](https://academy.onetick.com/)

### Setting up the OneTick client on Linux

1. Begin by downloading the [`one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz`](https://davidl.web.illinois.edu/dropbox/one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz) file into the Client directory. Please note that access to this website requires a password.
2. Extract the downloaded file using the following command:
   ```bash
   tar -zxvf <file.tar.gz> -C OMD
   ```

### Verifying the Installation

1. Before proceeding, ensure that the tick server is running.
2. Set up port forwarding to the IP address hosting the Tick server using the following SSH command:
   ```bash
   ssh -p <tickserverport> -L 40001:localhost:40001 <tickserverIP>
   ```
3. To confirm the setup, execute the sample queries located in [`queries`](\group_03_project\client\OMD\queries). Adjust the database name, symbol, and dates as needed.

### Directory Structure

The Client directory comprises the following key components:

- **OMD**: This directory is where the OneTick client is installed. It contains two subdirectories:
  1. **Client_data**: Holds information related to the OneTick client, including subdirectories such as config, otqs, and scripts. The `config` directory is particularly important as it stores the locations of the tick server and the `one_tick_config.txt` file, vital for OneTick's functionality.
  2. **queries**: Contains a Python script `test.py` that can be used to verify the correct functioning of the client.