# filename: run_onetick_query.py
# author: Tom Finke, OneMarketData

import os
import sys
import time
import pytz # timezone processing
import datetime as dt

import pandas as pd # https://pandas.pydata.org
pd.set_option('max_colwidth', 100)
pd.set_option('display.width', 600)
pd.set_option('display.float_format','{:,.4f}'.format)
pd.set_option('display.max_rows', None)
pd.set_option('display.max_columns', None)

dir_home = '/home/vagrant/oneTickClient/OMD' # set appropriately for your machine, e.g. 'C:/onetick'
dir_python_lib = f'/usr/bin/python3' # point to Python distribution on your local machine, e.g. 'C:/Python36'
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

import pyomd # import OneTick Python core API (after updating the python path)
import onetick.query as otq # import OneTick Python query API (after updating the python path)
onetick_lib = otq.OneTickLib(None) # activate OneTick Python API. onetick_lib should be a singleton object, i.e. only one instance should be instantiated in your python application
"""
import onetick_security_credentials # contains usernames and passwords
onetick_lib.set_username_for_authentication(onetick_security_credentials.username_authentication)  # set only if a username is required by your OneTick tickserver for authentication
onetick_lib.set_password(onetick_security_credentials.password_authentication) # set only if a password is required by your OneTick tickserver for authentication
"""
from onetick_library_queries_common import * # library of functions to build common OneTick queries


def run_query( # function which wraps the underlying otq.run() method from the Python API
    context='DEFAULT', # point to desired context to be used by OneTick server-side tickserver process. available context names can be found in your one_tick_config.txt config file

    query=None, # can be a query object or a string containing full path to existing otq file and query. if not passed in, then build up a query object using build_query_generic() as shown below
    query_params=None, # optional query parameters
    symbols=['DEMO_L1::A', 'DEMO_L1::AA'], # list of full symbol names (or just a single name like 'DEMO_L1::A'), or a query which generates a list of symbols
    tick_type='TRD', # TRD for trade ticks, QTE for quote ticks, PRL for level 2 order book price level ticks, etc.
    
    query_start_time='20031201130000.000',  # sub-second granularity is optional
    query_end_time  ='20501201130100.000', # for OneTick queries, the end time is (almost) always exclusive
    query_timezone='America/New_York', # https://en.wikipedia.org/wiki/List_of_tz_database_time_zones
    apply_times_daily_flag=False, # if True the query is executed individually for each day in the queried interval, i.e. on each day the start time will be the start time on the first day of the query, and the end time on each day will be the end time on the last day of the query

    streaming_flag=False, # to activate CEP (realtime continuous streaming) query mode
    query_output_mode=None, # used if CEP query mode is activated
    query_callback=None, # used if CEP query mode is activatd
  
    bucket_interval=None, # for optionally generating bars, e.g. '60'
    bucket_interval_units=None, # for optionally generating bars, e.g. 'SECONDS'

    query_max_cpu_concurrency=4, # max number of CPUs/cores for OneTick tickserver to use in parallel when executing query
    print_query_result_flag=True, # print query result output
    print_head_flag=False): # print only the head of the dataframe instead of the whole thing
    

    print(f'{dt.datetime.now(pytz.timezone(query_timezone))}: run_query: context: {context}: starting')
    
    if isinstance(query, str): # if full path to an existing OneTick otq file and query name were passed in as a string, then execute that query
        tic = time.time()
        query_result = otq.run(query, username=onetick_security_credentials.username_query, context=context, query_params=query_params) # run query in the otq file, using the start/end time and timezone in the file, and optional query_parameters
        toc = time.time()
        print_query_result(query_result, print_head_flag)
        print(f'{dt.datetime.now(pytz.timezone(query_timezone))}: run_query: query finished in {toc-tic:.2f} seconds.\n')
        return query_result

    if streaming_flag: # indicates CEP (realtime continuous streaming) query
        query_start_time = dt.datetime.now(pytz.timezone(query_timezone)) - dt.timedelta(seconds=10) # start the query a little bit in the past
        query_end_time   = dt.datetime.now(pytz.timezone(query_timezone)) + dt.timedelta(seconds=30) # CEP queries require the end time to be sometime in the future
        query_output_mode = otq.QueryOutputMode.callback # set query output processing to 'callback' mode
        query_callback = StreamingQueryCallback() # each streaming tick is processed by the callback object

    else: # historical query
        print(f'{dt.datetime.now(pytz.timezone(query_timezone))}: run_query: context: {context}, query_start_time: {query_start_time}, query_end_time: {query_end_time}, query_timezone: {query_timezone}')
        query_start_time = convert_query_timestamp_str_to_object(query_start_time)
        query_end_time   = convert_query_timestamp_str_to_object(query_end_time)

    if not query: # query was not passed in
        query = build_query_generic(tick_type=tick_type, bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units) # build a generic query

    tic = time.time() # track the execution time of the query
    query_result = otq.run( # query result is a SymbolNumpyResultMap object, which encapsulates a dictionary of numpy arrays
        query,
        #username=onetick_security_credentials.username_query, # set if username for authorization/entitlements for queries is required (this username may be different than username for authentication)
        context=context, 
        query_params=query_params, # optional
        symbols=symbols, 
        start=query_start_time, 
        end=query_end_time,
        timezone=query_timezone,
        time_as_nsec=True, # show output timestamp in nanosecond granularity if possible
        apply_times_daily=apply_times_daily_flag,
        running_query_flag=streaming_flag,
        output_mode=query_output_mode,
        callback=query_callback,
        max_concurrency=query_max_cpu_concurrency)
    toc = time.time()

    if print_query_result_flag:
        #print_query_to_csv(query_result, filename='example_20220801.csv')
        print_query_result(query_result)
        # Delete later
        #print_query_to_csv(query_result, filename='output.csv')

    

    
    print(f'{dt.datetime.now(pytz.timezone(query_timezone))}: run_query: query finished in {toc-tic:.2f} seconds.\n')
    return query_result


class StreamingQueryCallback(otq.CallbackBase): # callback class for OneTick tickserver to use for CEP (continuous realtime streaming) queries
    def __init__(self):
        otq.CallbackBase.__init__(self)

    def replicate(self):
        return StreamingQueryCallback()

    def process_tick_descriptor(self, desc):
        print(f'callback: process_tick_descriptor')

    def process_callback_label(self, callback_label):
        print(f'callback: callback_label: {callback_label}')

    def process_symbol_name(self, symbol_name):
        print(f'callback: symbol_name: {symbol_name}')

    def process_symbol_group_name(self, symbol_group_name):
        print(f'callback: symbol_group_name: {symbol_group_name}')

    def process_tick_type(self, tick_type):
        print(f'callback: tick_type: {tick_type}')

    def process_tick(self, tick, time):
        print(tick) # simply print each tick as it arrives

    def process_sorting_order(self, sorted_by_time_flag):
        print(f'callback: sorted_by_time_flag: {sorted_by_time_flag}')

    def process_data_quality_change(self, symbol_name, data_quality, time):
        print(f'callback: process_data_quality: symbol_name: {symbol_name}, data_quality: {data_quality}')

    def done(self):
        print(f'callback: CEP query finished.')

    def process_error(self, error_code, error_msg):
        print(f'callback: error: error_code: {error_code}, error_msg: {error_msg}')


def print_query_result(query_result, print_head_flag=False): # convert query results from dictionary of numpy arrays to Pandas dataframes
    if not query_result:
        return

    full_symbol_names_sorted = sorted([full_symbol_name for full_symbol_name in query_result.__iter__()], key=lambda s: s.name) # keys of dictionary are the full symbol names

    for s in full_symbol_names_sorted:
        df = pd.DataFrame(query_result[s]) # convert query result for given full symbol name into Pandas dataframe
        if not df.empty:
            print(s.name, '\n') # print full symbol name
            if print_head_flag:
                print(df.head(), '\n')
            else:
                print(df, '\n') # print dataframe


def print_query_to_csv(query_result, filename, print_head_flag=False): # convert query results from dictionary of numpy arrays to Pandas dataframes
    if not query_result:
        return

    full_symbol_names_sorted = sorted([full_symbol_name for full_symbol_name in query_result.__iter__()], key=lambda s: s.name) # keys of dictionary are the full symbol names

    for s in full_symbol_names_sorted:
        df = pd.DataFrame(query_result[s]) # convert query result for given full symbol name into Pandas dataframe
        if not df.empty:
            df.to_csv(filename, mode='a', index=False, header=False)
            print(f"Data for {s} appended to {filename}")





def convert_timestamp_string_to_timeval_t(timestamp_string): # to support an input timestamp string with nanosecond granularity, such as '20201111130635.570591501'
    year = timestamp_string[0:4]
    month = timestamp_string[4:6]
    day = timestamp_string[6:8]
    hour = timestamp_string[8:10]
    minute = timestamp_string[10:12]
    second = timestamp_string[12:14]
    nanoseconds = timestamp_string[15:25]
    timestamp_string = f'{year}-{month}-{day} {hour}:{minute}:{second}.{nanoseconds}' # convert input string to pandas-compatible string format

    pandas_datetime_object = pd.to_datetime(timestamp_string) # convert input string to pandas datetime object
    epoch_time = pandas_datetime_object.value # convert pandas datetime object to epoch time
    pyomd_timeval_t_object = pyomd.timeval_t(pyomd.OT_time_nsec(epoch_time)) # convert epoch time to OneTick pyomd timeval_t object

    return pyomd_timeval_t_object # output is OneTick pyomd timeval_t object (which supports nanoseconds)
    
def convert_query_timestamp_str_to_object(query_timestamp_str): # convert timezone-naive input timestamp string to output timestamp object
    if len(query_timestamp_str) == 24: # nanosecond timestamp granularity
        return convert_timestamp_string_to_timeval_t(query_timestamp_str) # OneTick pyomd timeval_t object (which supports nanoseconds)
    elif len(query_timestamp_str) == 14: # seconds timestamp granularity
        return dt.datetime.strptime(query_timestamp_str, '%Y%m%d%H%M%S') # datetime object
    else: # sub-second timestamp granularity
        return dt.datetime.strptime(query_timestamp_str, '%Y%m%d%H%M%S.%f') # datetime object


def run_query_examples(): # lots of examples of calls to the run_query() function which implement various use cases. uncomment the one you want to run

    #run_query() # default call to run_query() with no parameters
    #run_query(query=otq.Graph(otq.Passthrough().tick_type('TRD'))) # pass in a query object directly and run the query

    #run_query(query=build_query_passthrough(),             symbols='CME::ES\\H21', query_start_time='20210112103000', query_end_time='20210112103001', query_timezone='America/Chicago') # run a simple example passthrough query
    #run_query(query=build_query_passthrough_with_filter(), symbols='CME::ES\\H21', query_start_time='20210112103000', query_end_time='20210112103001', query_timezone='America/Chicago') # run example query with a simple filter
    #run_query(query=build_query_bars_with_filter(),        symbols='CME::ES\\H21', query_start_time='20210112103000', query_end_time='20210112103500', query_timezone='America/Chicago') # run a simple example query to generate bars

    run_query(query=otq.Graph(otq.Passthrough().tick_type('PRL')), symbols='IEX_DATA::AAPL') # simplest possible call to otq.run() (without the run_query() wrapper)
    #run_query(query=otq.Graph(otq.Passthrough().tick_type('T')), symbols='EXAMPLE_20220801::SPY') # simplest possible call to otq.run() (without the run_query() wrapper)
    #run_query(query=f'{dir_home}/client_data/otqs/util/onetick_util.otq::passthrough') # run query from an existing OneTick otq file located on client-side
    
    #run_query( # run query from an existing OneTick otq file located on client-side, with query parameters
    #    query=f'{dir_home}/client_data/otqs/read_BARS_1MIN.otq::getBARS', # full path to query in existing otq file
    #    query_params={'PRODUCT_CODE': 'ES', 'SCHEMA': 'BARS_1MIN', 'TYPE': 'TRADE'}, # optonal query parameters. PRODUCT_CODE: [CL|ES|6E|ZN|ZM|FGBL], SCHEMA: [BARS_1MIN|QBARS_1MIN], TYPE: [TRADE|QUOTE]
    #    print_head_flag=True) # print just the head instead of the entire dataframe 

    #run_query(context='onetick_cloud.443') # point to a specific OneTick context (tickserver environment)
    #run_query(context='onetick_cloud.aws.40015') # point to a different context
    
    #run_query(query_start_time='20031201130000', query_end_time='20031201131000', query_timezone='America/New_York', bucket_interval='60', bucket_interval_units='SECONDS') # generate bars (passing in bucket_interval is the trigger)

    #run_query(symbols=build_query_get_symbols(database='DEMO_L1', symbol_pattern='A%')) # symbol list is generated via a query
    
    #run_query(symbols='CME::ES\\H21', query_start_time='20210112103000',           query_end_time='20210112103000.020',       query_timezone='America/Chicago') # query timestamps have seconds and millisecond granularity
    #run_query(symbols='CME::ES\\H21', query_start_time='20210112130636.806277819', query_end_time='20210112130638.692712800', query_timezone='America/Chicago') # query timestamps have nanosecond granularity

    #run_query(symbols=['CME::ES\\H21', 'CME::ES\\K21'], query_start_time='20210112103000', query_end_time='20210112103005', query_timezone='America/Chicago', bucket_interval='1', bucket_interval_units='SECONDS') # generate bars with list of symbols
    #run_query(symbols='CBOE_C1::SPX   210219C04005000', query_start_time='20201231130000', query_end_time='20201231140000', query_timezone='America/Chicago') # CBOE_C1 database is in OneTick Cloud
    
    #run_query(context='vela.primary.40002', symbols=build_query_get_symbols(database='CME', symbol_pattern='ES__21'), streaming_flag=True) # run query in CEP mode (realtime continuous streaming)


    #run_query( # build and run query to generate NBBO bars
    #    query=build_query_nbbo_bars(), # build query object and pass it in
    #    symbols=build_query_get_symbols(database='NYSE_TAQ', symbol_pattern='AAP%'), 
    #    query_start_time='20201201093000', query_end_time='20201205093500', query_timezone='America/New_York', apply_times_daily_flag=True)
  
    #run_query( # build and run query to generate order book snapshots at specific time points
    #    query=build_query_order_book_with_matching_timestamps(
    #        bucket_interval='1', bucket_interval_units='TICKS', 
    #        order_book_levels='2', 
    #        timestamps_to_match=['20201118170000.128144845', '20201118170000.973673269'], query_timezone='America/Chicago'), 
    #    symbols=build_query_get_symbols(database='CME', symbol_pattern='ES\\\\_21'), 
    #    query_start_time='20201118170000.123', query_end_time='20201118170000.987', query_timezone='America/Chicago')
   
    #run_query( # build and run query to generate order book snapshots during a specific phase of the market, e.g. only during 'Trading', excluding 'Auction'
    #    context='onetick_cloud.aws.40015',
    #    query=build_query_order_book_during_market_phase(bucket_interval='1', bucket_interval_units='SECONDS', order_book_levels='2'), 
    #    symbols=build_query_get_symbols(database='CBOE_C1', symbol_pattern='SPXW  210305P03400000'), 
    #    query_start_time='20210126081500', query_end_time='20210126163005', query_timezone='America/Chicago')
    
    #run_query( # build and run query to produce order book snapshots at timestamps coming from another time series, such as from trade tick timestamps, including at markout timestamps N nanoseconds from the underlying timestamps
    #    context='onetick_cloud.aws.40015',
    #    query=build_query_order_book_at_times_with_markouts(time_delta_ns='1000000000', order_book_snapshot_interval='1', order_book_snapshot_interval_units='TICKS', order_book_levels='2'), 
    #    symbols=build_query_get_symbols(database='CME', symbol_pattern='ES\\\\H21'), 
    #    query_start_time='20210219100000.000', query_end_time='20210219100010.000', query_timezone='America/New_York')
    
    
    #run_query(query=build_query_test_01(), symbols='CME::ES\\H21', query_start_time='20201118170000.123', query_end_time='20201118170000.987', query_timezone='America/Chicago') # just a test query


if __name__ == '__main__':
    run_query_examples()

