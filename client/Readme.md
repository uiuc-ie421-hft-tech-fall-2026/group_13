# OneTick client Linux setup

Download the client .tar .gz file from OneTick website. Run 

``` -tar -zxvf <file.tar.gz> -C OMD```

# Strategy Studio connector

Copy the following test to the `backtester_config.txt` in strategy studio

```
BACKTEST_SOURCE=OneTick
ONE_TICK_CONFIG_DIR=/home/vagrant/oneTickClient/OMD/client_data/config/one_tick_config.txt
ONE_TICK_TABLE_NAME=IEX
ONE_TICK_TICK_TYPES=T,PRL
```