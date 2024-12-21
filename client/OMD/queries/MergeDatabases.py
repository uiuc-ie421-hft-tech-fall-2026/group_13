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

# Query Merging AAPL for ticks by price and size > 10
start = datetime(2023,7,16,10,30)
end = datetime(2023,7,31,16)
branch1 = otq.Chainlet(otq.Passthrough(fields="PRICE"),otq.WhereClause(where="PRICE>1").tick_type("PRL"))
branch2 = otq.Chainlet(otq.Passthrough(fields="SIZE"),otq.WhereClause(where="SIZE>100").tick_type("PRL"))
mergeEp = otq.merge([branch1["IF"], branch2["ELSE"]])
g2 = otq.Graph(mergeEp).start_time(start).end_time(end)
mergeResult = otq.run(g2,symbols="IEX::AAPL")
df2 = pd.DataFrame(mergeResult.output('IEX::AAPL').data)
print(df2)

print("Querying Multiple Databases(IEX and CME): ")

#query for getting all data symbols
stage1_graph = otq.GraphQuery(otq.FindDbSymbols(pattern = '%_').tick_type('PRL'))
stage1_graphCME = otq.GraphQuery(otq.FindDbSymbols(pattern = 'UD:WZ%_').tick_type('PRL'))
result = otq.run(stage1_graph,symbols=['CME::','IEX::'],start=start,end=end)
result2 = otq.run(stage1_graphCME,symbols="CME::",start=start,end=end)
combo = np.append(result2['CME::']['SYMBOL_NAME'],(result['IEX::']['SYMBOL_NAME']).astype('U25'))
print("List of aggregated symbols: ")
print(combo)
df = pd.DataFrame(result.output("CME::").data)
print(df)

#query for merging different symbols
# stage2_graph = otq.Graph(otq.NumTicks().tick_type('PRL') >> otq.Merge().symbols(result) >> otq.WhereClause(where='VALUE > 10'))
# db_list = otq.run(stage2_graph, symbols=None, start=start, end=end)
# print(pd.DataFrame(db_list.output('').data).head())

#Has 1951 entries-> "CME::UD:1N: 12 2892166". Good to use to see the queries run on 2 databases as entire CME database is too large 
# to run queries on efficiently in current setup. Helps to use a subset of the symbols instead.

# # merging two seperate databases:
stage3_graph = otq.Graph(otq.Passthrough(fields='PRICE').tick_type('PRL') >> otq.Merge().symbols(combo.tolist()) >> otq.WhereClause(where='PRICE = 15 or PRICE = 193.4'))
dbList = otq.run(stage3_graph,symbols=None,start=start,end=end)
print(pd.DataFrame(dbList.output('').data))
