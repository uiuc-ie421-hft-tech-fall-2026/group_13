from __future__ import print_function
import os
import sys
import statistics


dir_home = '/vagrant/client/OMD' # set appropriately for your machine, e.g. 'C:/onetick'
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

pd.set_option('display.max_rows', 5000)
pd.set_option('display.max_columns', 500)
pd.set_option('display.width', 1000)
pd.set_option('display.expand_frame_repr', False)

lib = otq.OneTickLib(None)

# VWAP using builtin OTQs
print("VWAP for AAPL from IEX")
# VWAP for AAPL from IEX
otq_file='/vagrant/client/OMD/one_market_data/one_tick/docs/otqs/AGGREGATION_EXAMPLES.otq::VWAP_and_Running_VWAP'
data = otq.run(otq_file,symbols='IEX::AAPL',start=datetime(2023,7,17,13,30),end=datetime(2023,7,17,13,45))
print(pd.DataFrame(data.output('IEX::AAPL').data))

print("VWAP for UD:1N: 12 2892166 from CME")
# VWAP for UD:1N: 12 2892166 from CME
otq_file='/vagrant/client/OMD/one_market_data/one_tick/docs/otqs/AGGREGATION_EXAMPLES.otq::VWAP_and_Running_VWAP'
data = otq.run(otq_file,symbols='CME::UD:1N: 12 2892166',start=datetime(2023,7,16,22),end=datetime(2023,7,17,0))
print(pd.DataFrame(data.output('CME::UD:1N: 12 2892166').data))