# Strategy Studio with OneTick Connector

This folder sets up a Strategy Studio instance in a vagrant VM with OneTick connecter installed

## Install Instructions

1. Clone this Repository.
2. Download the Strategy Studio setup files into this folder, namely

[strategy_studio_ubuntu20_gcc940_server_backtesting_upgrade.3.4.0.0.tar.gz](https://davidl.web.illinois.edu/dropbox/strategy_studio_ubuntu20_gcc940_server_backtesting_upgrade.3.4.0.0.tar.gz)

[strategy_studio_ubuntu20_gcc940_sdk.3.4.0.0.tar.gz](https://davidl.web.illinois.edu/dropbox/strategy_studio_ubuntu20_gcc940_sdk.3.4.0.0.tar.gz)

[license.txt](https://uofi.box.com/s/c5ce68ycd6jp7c7fzgltgpyuaxqlnmnf)

3. Download the OneTick linux client file to this folder, namely

[one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz](https://davidl.web.illinois.edu/dropbox/one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz)

4. Run `vagrant up`
5. Run `vagrant ssh` to get into the VM

## Installation Configuration

### OneTick DB Connection

To configure the connection to the OneTick Server, update the IP address and port number in `OMD/client_data/config/one_tick_config.txt`. By default, we use `localhost` for the IP address and `40001` for the port. Ensure that port forwarding is set up to the IP address hosting the Tick server:

```bash
ssh -p <tickserverport> -L 40001:localhost:40001 <tickserverIP>
```

To test the connection to the DB, edit `OMD/queries/test.py` with the correct date and symbol, then run:

```bash
python3 OMD/queries/test.py
```

### SS and OneTick Connector

Edit the OneTick part of `backup_files/backtester_config.txt` for your OneTick installation. If you wish to use the default install, leave this unchanged.

To check the connection between SS and OneTick, follow these steps:

1. Clone the [OneTickSSTest](https://gitlab.engr.illinois.edu/ie497_ie597_independent_study_spring_2024/ie497_ie597_spring_2024_group_03/group_03_project) repository to `/home/vagrant/ss/sdk/RCM/StrategyStudio/examples/strategies`.

2. Edit the makefile in the test directory inside the project with the correct symbols and dates.

3. Edit `Test.cpp` as required.

4. Run the following commands:

   ```bash
   make start_server
   make create_instance
   make run_backtest
   ```

   If the connection to the DB is successful, you will see the ticks printed in the terminal.