from __future__ import print_function
import os
import sys
import statistics


dir_home = '/vagrant/strategystudioubuntu2004/OMD' # set appropriately for your machine, e.g. 'C:/onetick'
dir_python_lib = f'/usr/bin/python3.8' # point to Python distribution on your local machine, e.g. 'C:/Python36'
dir_onetick = f'{dir_home}/one_market_data/one_tick' # point to OneTick distribution on your local machine
dir_onetick_bin = f'{dir_onetick}/bin'
dir_onetick_lib = f'{dir_onetick}/lib'
dir_onetick_bin_python = f'{dir_onetick}/bin/python'

os.environ['ONE_TICK_CONFIG'] = f'{dir_home}/client_data/config/one_tick_config.txt' # point to OneTick main config file on your local machine
os.environ['PATH']            = ':'.join([dir_onetick_bin_python, dir_onetick_bin, dir_onetick_lib, dir_python_lib, os.environ['PATH']])
os.environ['LD_LIBRARY_PATH'] = ':'.join([dir_onetick_bin_python, dir_onetick_bin, dir_onetick_lib, dir_python_lib]) 
os.environ['PYTHONPATH']      = ':'.join([dir_onetick_bin_python, dir_onetick_bin, dir_onetick_lib, dir_python_lib])

sys.path.append(dir_onetick_bin_python) # add OneTick directories to python path
sys.path.append(dir_onetick_bin)
sys.path.append(dir_onetick_lib)


import onetick.query as otq
import pandas as pd
import numpy as np
from datetime import datetime
import time

lib = otq.OneTickLib(None)

def run_q(symbol):
    query = otq.Passthrough().tick_type('T')
    #print(f"Query: {query}")
    g = otq.Graph(query)
    result = otq.run(g,symbols=symbol,start=datetime(2023,10,2,5,30),end=datetime(2023,10,2,16))
    print(pd.DataFrame(result.output(symbol).data).head())




dbname = "IEX"

symbols = ['AAPL','MSFT','GOOGL','AMZN','FB','TSLA','NFLX','NVDA','INTC','CSCO']

symb = [dbname+"::"+s for s in symbols]

# Query time for AAPL

start_time = time.time()
run_q(symb[0])
end_time = time.time()
time_1 = end_time - start_time
