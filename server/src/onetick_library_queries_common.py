# filename: onetick_library_queries_common.py
# author: Tom Finke, OneMarketData

import onetick.query as otq # OneTick Python API


def build_query_passthrough( # build a simple passthrough query
    tick_type='TRD'): # TRD for trade ticks, QTE for quote ticks, etc.

    query_chainlet = otq.Chainlet( # a chainlet connects several event processors 
        otq.Passthrough(fields='EXCH_TIME, DELETED_TIME, TICK_STATUS, OMDSEQ', drop_fields=True).tick_type(tick_type), # select all fields except these
        otq.AddFields(fields=f'SYMBOL_NAME = _SYMBOL_NAME, TICK_TYPE = "{tick_type}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'), # add some useful fields
        otq.Table(fields='SYMBOL_NAME, TICK_TYPE', keep_input_fields=True)) # rearrange column names

    query = otq.Graph(query_chainlet) # instantiate a graph query object

    return query


def build_query_passthrough_with_filter( # build a passthrough query with a filter
    tick_type='TRD', # TRD for trade ticks
    tick_filter='PRICE > 0 and SIZE > 1'): # filter for ticks

    query_chainlet = otq.Chainlet( # a chainlet connects several event processors 
        otq.Passthrough(fields='EXCH_TIME, DELETED_TIME, TICK_STATUS, OMDSEQ', drop_fields=True).tick_type(tick_type), # select all fields except these
        otq.WhereClause(where=tick_filter), # keep ticks which pass this filter
        otq.AddFields(fields=f'SYMBOL_NAME = _SYMBOL_NAME, TICK_TYPE = "{tick_type}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'), # add some useful fields
        otq.Table(fields='SYMBOL_NAME, TICK_TYPE', keep_input_fields=True)) # rearrange column names

    query = otq.Graph(query_chainlet) # instantiate a graph query object

    return query


def build_query_bars_with_filter( # build a simple bars query with filter on underlying ticks
    tick_type='TRD', # TRD for trade ticks
    tick_filter='PRICE > 0 and SIZE > 1', # filter for ticks
    bucket_interval=60, # interval for bars
    bucket_interval_units='SECONDS'): # interval units for bars

    query_chainlet = otq.Chainlet( # a chainlet connects several event processors 
        otq.Passthrough(fields='EXCH_TIME, DELETED_TIME, TICK_STATUS, OMDSEQ', drop_fields=True).tick_type(tick_type), # select all fields except these
        otq.WhereClause(where=tick_filter), # keep ticks which pass this filter
        otq.ComputeEp('FIRST OPEN, HIGH, LOW, LAST CLOSE, VWAP, SUM(INPUT_FIELD_NAME=SIZE) VOLUME, NUM_TICKS NUM_TRADES', bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, append_output_field_name=False), # generate bars at given interval
        otq.AddFields(fields=f'SYMBOL_NAME = _SYMBOL_NAME, TICK_TYPE = "{tick_type}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'), # add some useful fields
        otq.Table(fields='SYMBOL_NAME, TICK_TYPE', keep_input_fields=True)) # rearrange column names

    query = otq.Graph(query_chainlet) # instantiate a graph query object

    return query


def build_query_generic( # build up a query object from OneTick event processors
    tick_type='TRD', # TRD for trade ticks, QTE for quote ticks, PRL for level 2 order book price level ticks, etc.

    passthrough_fields='', # emtpy string means select all fields
    passthrough_fields_to_drop='DELETED_TIME, TICK_STATUS, OMDSEQ', # database fields to drop from query output

    bucket_interval=None, # for optionally generating bars, e.g. '60'
    bucket_interval_units=None, # for optionally generating bars, e.g. 'SECONDS'
    bar_fields='FIRST OPEN, HIGH, LOW, LAST CLOSE, VWAP, SUM(INPUT_FIELD_NAME=SIZE) VOLUME, NUM_TICKS NUM_TRADES', # fields for generating bars
    bar_filter='NUM_TRADES > 0', # filter for generating bars

    trade_filter='PRICE > 0 and SIZE > 0', # filter for trade ticks
    trade_conditions_to_discard='AZ2456789'): # filter out trade ticks with these condition codes (set to '' to disable)


    query_prefix = otq.Chainlet( # start off the query with these event processors
        otq.Passthrough(fields=passthrough_fields).tick_type(tick_type), # select these fields
        otq.Passthrough(fields=passthrough_fields_to_drop, drop_fields=True)) # drop these fields

    if bucket_interval: # presence of bucket_interval parameter triggers generation of bars
        query_main = otq.Chainlet(
            otq.WhereClause(where=trade_filter), # filter out unwanted trade ticks
            #otq.CharacterPresent(field='COND', characters=trade_conditions_to_discard, discard_on_match=True), # filter out unwanted trade ticks based on trade condition codes
            otq.ComputeEp(bar_fields, bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, append_output_field_name=False), # compute bars
            otq.WhereClause(where=bar_filter), # filter out unwanted bar ticks
            otq.AddFields(fields=f'BAR_TYPE = "{bucket_interval}_{bucket_interval_units}"'))
    else:
        query_main = otq.Chainlet(
            otq.Passthrough()) # you can add more event processors here, for now it's just a passthrough

    query_suffix = otq.Chainlet( # append these event processors to the end of the query
        otq.AddFields(fields=f'TIMESTAMP = TIMESTAMP, SYMBOL_NAME = _SYMBOL_NAME, TICK_TYPE = "{tick_type}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'), # add timestamp, symbol name, tick type, and query current time fields to query output
        otq.Table(fields='TIMESTAMP, SYMBOL_NAME, TICK_TYPE', keep_input_fields=True)) # rearrange column names

    query = otq.Graph(otq.Chainlet(query_prefix, query_main, query_suffix)) # build graph query object from query chainlets

    return query


def build_query_get_symbols( # build a 'stage 1' query to find symbols in a database to use as the symbol list for a 'stage 2' query
    database='',
    symbol_pattern='%', # can use OneTick wildcard symbols: _ matches one character, % matches any number of characters
    symbol_pattern_regex='.*'): # '.*' matches all characters

    print(f'build_query_get_symbols: database: {database}, symbol_pattern: {symbol_pattern}, symbol_pattern_regex: {symbol_pattern_regex}')

    symbol_query = otq.Graph(otq.Chainlet(
        otq.FindDbSymbols(pattern=symbol_pattern).symbol(database + '::').tick_type('ALL'),
        otq.RegexMatches(field='SYMBOL_NAME', pattern=symbol_pattern_regex)))

    # this eval() command with query.unique_name tells the OneTick tickserver to execute this 'stage 1' symbol query on the server-side along with the 'stage 2' query,
    # which improves performance by avoiding unnecessarily sending the results of the stage 1 query from the tickserver back to the client
    query = 'eval({})'.format(symbol_query.unique_name) # unique_name returns name of in-memory OTQ file constructed from this query

    return query


def build_query_nbbo_bars( # NBBO means national best bid and best offer
    bucket_interval='60',
    bucket_interval_units='SECONDS',

    trade_conditions_to_discard = 'ABDEGHKLNPSTUVWXYZ145789'): # set to '' to disable


    branch_nbbo_bid = otq.Chainlet(
        otq.WhereClause(where='BID_PRICE > 0 and BID_SIZE > 0').tick_type('QTE'), # filter out unwanted ticks
        otq.LastTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, group_by='EXCHANGE', time_series_type='STATE_TS'), # STATE_TS means the latest ticks before the current bucket will be used as initial ticks for the current bucket
        otq.RenameFields(rename_fields='TICK_TIME = BID_TIME'), # because subsequent aggregation event processor also will create a TICK_TIME field
        otq.HighTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, input_field_name='BID_PRICE'),
        otq.Passthrough(fields='BID_PRICE|BID_SIZE|EXCHANGE|BID_TIME', drop_fields=False, use_regex=True).node_name('NBBO_BID'))

    branch_nbbo_ask = otq.Chainlet(
        otq.WhereClause(where='ASK_PRICE > 0 and ASK_SIZE > 0').tick_type('QTE'),
        otq.LastTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, group_by='EXCHANGE', time_series_type='STATE_TS'),
        otq.RenameFields(rename_fields='TICK_TIME = ASK_TIME'),
        otq.LowTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, input_field_name='ASK_PRICE'),
        otq.Passthrough(fields='ASK_PRICE|ASK_SIZE|EXCHANGE|ASK_TIME', drop_fields=False, use_regex=True).node_name('NBBO_ASK'))

    branch_last_bid = otq.Chainlet(
        otq.WhereClause(where='BID_PRICE > 0 and BID_SIZE > 0').tick_type('QTE'),
        otq.LastTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, group_by='EXCHANGE', time_series_type='STATE_TS'),
        otq.RenameFields(rename_fields='TICK_TIME = BID_TIME'),
        otq.HighTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, input_field_name='BID_TIME'),
        otq.Passthrough(fields='BID_PRICE|BID_SIZE|EXCHANGE|BID_TIME', drop_fields=False, use_regex=True).node_name('LAST_BID'))

    branch_last_ask = otq.Chainlet(
        otq.WhereClause(where='ASK_PRICE > 0 and ASK_SIZE > 0').tick_type('QTE'),
        otq.LastTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, group_by='EXCHANGE', time_series_type='STATE_TS'),
        otq.RenameFields(rename_fields='TICK_TIME = ASK_TIME'),
        otq.LowTick(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, input_field_name='ASK_TIME'),
        otq.Passthrough(fields='ASK_PRICE|ASK_SIZE|EXCHANGE|ASK_TIME', drop_fields=False, use_regex=True).node_name('LAST_ASK'))

    branch_num_quote_ticks = otq.NumTicks(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, output_field_name='NUM_TICKS').tick_type('QTE').node_name('QTE')

    branch_trades = otq.Chainlet(
        otq.WhereClause(where='PRICE > 0 and SIZE > 0').tick_type('TRD'),
        otq.CharacterPresent(field='COND', characters=trade_conditions_to_discard, discard_on_match=True),
        otq.Compute('FIRST OPEN, HIGH, LOW, LAST CLOSE, VWAP, SUM(INPUT_FIELD_NAME = "SIZE") VOLUME, LAST_TIME(time_series_type = "STATE_TS") LAST_TIME, NUM_TICKS NUM_TICKS',
            bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, append_output_field_name=False).node_name('TRD'))

    query = otq.Graph(otq.Chainlet(
        otq.attach([ # attach() funnels multiple branches into a JOIN or MERGE
            branch_nbbo_bid,
            branch_nbbo_ask,
            branch_last_bid,
            branch_last_ask,
            branch_num_quote_ticks,
            branch_trades],
        otq.JoinByTime(leading_sources='QTE', add_source_prefix=True, match_if_identical_times=True)),
        otq.AddFields(fields=f'TIMESTAMP = TIMESTAMP, SYMBOL_NAME = _SYMBOL_NAME, BAR_TYPE = "{bucket_interval}_{bucket_interval_units}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'), # add timestamp, symbol name, tick type, and query current time fields to query output
        otq.Table(fields='TIMESTAMP, SYMBOL_NAME, BAR_TYPE', keep_input_fields=True))) # rearrange column names

    return query


def build_query_order_book_with_matching_timestamps( # here and modify in test when copy over
    tick_type='PRL_FULL',
    bucket_interval='60',
    bucket_interval_units='SECONDS',
    order_book_levels='2',
    query_timezone='America/New_York',
    timestamps_to_match=['20201118170000.128144845', '20201118170000.973673269']): # show order book snapshots only at these time points

    where_clause = ' or '.join([f'TIMESTAMP = PARSE_NSECTIME("%Y%m%d%H%M%S.%J", "{t}", "{query_timezone}")' for t in timestamps_to_match]) # keep ticks with timestamps in timestamps_to_match
    #where_clause = 'TIMESTAMP = UPDATE_TIME'

    query = otq.Graph(otq.Chainlet(
        #otq.Passthrough().tick_type(tick_type), # for testing and debugging
        #otq.WhereClause(where='RECORD_TYPE = "Z"').tick_type(tick_type), # for testing and debugging

        otq.ObSnapshotFlat(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, max_levels=order_book_levels).tick_type(tick_type), # generate order book snapshots from order book price level ticks
        otq.WhereClause(where=where_clause), # filter ticks based on where clause
        otq.AddFields(fields=f'TIMESTAMP = TIMESTAMP, SYMBOL_NAME = _SYMBOL_NAME, OB_SNAPSHOT_INTERVAL = "{bucket_interval}_{bucket_interval_units}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'),
        otq.Table(fields='TIMESTAMP, SYMBOL_NAME, OB_SNAPSHOT_INTERVAL', keep_input_fields=True))) # rearrange column names

    return query


def build_query_order_book_during_market_phase( # build query to generate order book snapshots during a specific period of the market, e.g. only during 'Trading' phase, not during 'Auction' phase
    tick_type='PRL_FULL', # price level tick type
    bucket_interval='1', # interval for order book snapshots
    bucket_interval_units='SECONDS', # units for order book snapshots
    order_book_levels='2', # number of order book levels to calculate and display
    market_phase_code='T', # see OneTick Cloud data dictionary, e.g. CBOE_C1 database values for MKT_PHASE: H=Halted, Q=Queuing, R=Opening rotation, T=Trading
    mkt_num_days_lookback='5'): # number of days to look back for a MKT tick (contains market phase / instrument status information)
    
    query = otq.Graph(otq.Chainlet(
        otq.attach([
            otq.Chainlet(
                otq.attach([ # attach() funnels multiple branches into a node such as MERGE or JOIN
                    otq.AddFields(fields='MKT_PHASE = "", OB_LOCK_FLAG = 1').tick_type(tick_type), # time series of order book ticks to generate order book 'locks' for OB_LOCK event processor
                    otq.Chainlet(
                        otq.Passthrough(go_back_to_first_tick=f'expr(86400 * {mkt_num_days_lookback})', back_tick_if_none_at_start_time=True).tick_type('MKT'), # time series of MKT ticks (look back to find most recent one)
                        otq.AddFields(fields='OB_LOCK_FLAG = 1'))],
                otq.Merge()), # merge the two input time series together by timestamp using MERGE (a more elegant solution might use JOIN_BY_TIME, but it's not supported before an OB_SNAPSHOT event processor)

                otq.DeclareStateVariables(variables='int OB_LOCK_FLAG = 1'), # keep track of the 'lock' using a state variable based on market phases (positive value means to exclude price level ticks from order book)
                otq.UpdateFields(set='STATE::OB_LOCK_FLAG = 0', where=f'MKT_PHASE = "{market_phase_code}"'), # keep ticks which have market phase code
                otq.UpdateFields(set='STATE::OB_LOCK_FLAG = 1', where=f'MKT_PHASE != "" and MKT_PHASE != "{market_phase_code}"'), # discard ticks which do not have market phase code
                otq.UpdateFields(set='OB_LOCK_FLAG = STATE::OB_LOCK_FLAG'), # set time series field to value of state variable
                otq.WhereClause(where='MKT_PHASE = ""'), # remove the merged MKT ticks before feeding into OB_SNAPSHOT event processor
                otq.Passthrough().node_name('ob_lock')), # the OB_LOCK event processor requires this additional PASSTHROUGH

            otq.Passthrough().tick_type(tick_type).node_name(tick_type)], # time series of order book (e.g. PRL) ticks to feed into order book event processor

            otq.ObLock(lock_field_name='OB_LOCK_FLAG', lock_source_name='ob_lock')), # OB_LOCK excludes ticks from order book generation based on two inputs: time series of order book ticks and time series of 'lock' indicators

        otq.ObSnapshotFlat(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, max_levels=order_book_levels), # generate order book snapshots from order book price level ticks
        otq.AddFields(fields=f'TIMESTAMP = TIMESTAMP, SYMBOL_NAME = _SYMBOL_NAME, OB_SNAPSHOT_INTERVAL = "{bucket_interval}_{bucket_interval_units}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'),
        otq.Table(fields='TIMESTAMP, SYMBOL_NAME, OB_SNAPSHOT_INTERVAL', keep_input_fields=True))) # rearrange column names

    return query

    '''
    sample output from run_query(
        query=build_query_order_book_during_market_phase(bucket_interval='1', bucket_interval_units='SECONDS', order_book_levels='2'),
        symbols=build_query_get_symbols(database='CBOE_C1', symbol_pattern='SPXW  210305P03400000'),
        query_start_time='20210126081500', query_end_time='20210126163005', query_timezone='America/Chicago')
    
    onetick@localhost:/onetick/client_data/scripts/py$ python run_onetick_query.py
    
    build_query_get_symbols: database: CBOE_C1, symbol_pattern: SPXW  210305P03400000, symbol_pattern_regex: .*
    2021-02-11 20:20:41.382292-06:00: run_query: context: onetick_cloud.443: starting
    2021-02-11 20:20:41.382323-06:00: run_query: context: onetick_cloud.443, query_start_time: 20210126081500, query_end_time: 20210126163005, query_timezone: America/Chicago
    
    CBOE_C1::SPXW  210305P03400000
                         Time  BID_PRICE1           BID_UPDATE_TIME1  BID_SIZE1  ASK_PRICE1           ASK_UPDATE_TIME1  ASK_SIZE1  BID_PRICE2           BID_UPDATE_TIME2  BID_SIZE2  ASK_PRICE2           ASK_UPDATE_TIME2  ASK_SIZE2
    0     2021-01-26 08:30:04     17.0000 2021-01-26 08:30:03.747867        136     17.4000 2021-01-26 08:30:03.748330          1     16.8000 2021-01-26 08:30:02.678832         90     17.5000 2021-01-26 08:30:03.934179        154
    1     2021-01-26 08:30:05     17.0000 2021-01-26 08:30:04.567596        161     17.5000 2021-01-26 08:30:04.993197        224     16.8000 2021-01-26 08:30:04.205052        263     17.6000 2021-01-26 08:30:04.667198        204
    2     2021-01-26 08:30:06     17.0000 2021-01-26 08:30:05.905758        101     17.5000 2021-01-26 08:30:05.930121        314     16.9000 2021-01-26 08:30:05.905758        137     17.6000 2021-01-26 08:30:04.667198        204
    3     2021-01-26 08:30:07     17.0000 2021-01-26 08:30:06.474515        161     17.5000 2021-01-26 08:30:06.831243        314     16.9000 2021-01-26 08:30:06.474515         38     17.6000 2021-01-26 08:30:04.667198        204
    4     2021-01-26 08:30:08     17.0000 2021-01-26 08:30:07.884710        161     17.5000 2021-01-26 08:30:07.884710        197     16.9000 2021-01-26 08:30:06.474515         38     17.6000 2021-01-26 08:30:04.667198        204
    ...
    28797 2021-01-26 16:30:01     17.4000 2021-01-26 15:14:59.926213         46     17.7000 2021-01-26 15:14:58.677052         90     17.3000 2021-01-26 15:14:59.960630        165     17.8000 2021-01-26 15:14:41.224860         90
    28798 2021-01-26 16:30:02     17.4000 2021-01-26 15:14:59.926213         46     17.7000 2021-01-26 15:14:58.677052         90     17.3000 2021-01-26 15:14:59.960630        165     17.8000 2021-01-26 15:14:41.224860         90
    28799 2021-01-26 16:30:03     17.4000 2021-01-26 15:14:59.926213         46     17.7000 2021-01-26 15:14:58.677052         90     17.3000 2021-01-26 15:14:59.960630        165     17.8000 2021-01-26 15:14:41.224860         90
    28800 2021-01-26 16:30:04     17.4000 2021-01-26 15:14:59.926213         46     17.7000 2021-01-26 15:14:58.677052         90     17.3000 2021-01-26 15:14:59.960630        165     17.8000 2021-01-26 15:14:41.224860         90
    28801 2021-01-26 16:30:05     17.4000 2021-01-26 15:14:59.926213         46     17.7000 2021-01-26 15:14:58.677052         90     17.3000 2021-01-26 15:14:59.960630        165     17.8000 2021-01-26 15:14:41.224860         90
    
    2021-02-11 20:22:06.976358-06:00: run_query: query finished in 8.16 seconds.
    '''


def build_query_order_book_at_times_with_markouts( # build query to produce order book snapshots at timestamps coming from another time series, such as from trade tick timestamps, including at markout timestamps N nanoseconds from the underlying timestamps
    tick_type='TRD', # for underlying series of tick timestamps on which to match the order book snapshot timestamps
    filter_for_underlying_ticks='TIMESTAMP != TIMESTAMP[-1] or PRICE != PRICE[-1]', # passthrough underlying ticks which have either unique timestamps or unique prices
    time_delta_ns='1000000000', # number of nanoseconds relative to original underlying timestamps at which to create markout timestamps

    order_book_tick_type='PRL_FULL', # order book tick type
    order_book_snapshot_interval='1', # interval for order book snapshots
    order_book_snapshot_interval_units='TICKS', # units for order book snapshots
    order_book_levels='2'): # number of order book levels to calculate and display


    branch_underlying_timestamps = otq.Chainlet(
        otq.WhereClause(where=filter_for_underlying_ticks).tick_type(tick_type), # passthrough ticks using this filter
        otq.AddFields(fields='int TIME_DELTA_NS = 0')) # field to keep track of the timestamp delta for markouts

    branch_markout_timestamps = otq.Chainlet(
        branch_underlying_timestamps,
        otq.WhereClause(where=f'DATEADD("nanosecond", {time_delta_ns}, TIMESTAMP, _TIMEZONE) < _END_TIME'), # timestamps (in particular the final one in the time series) need to fall within the query time range
        otq.UpdateField(field=f'TIMESTAMP', value=f'DATEADD("nanosecond", {time_delta_ns}, TIMESTAMP, _TIMEZONE)'), # update the original underlying timestamp to the markout timestamp with the time delta
        otq.UpdateFields(set=f'TIME_DELTA_NS = {time_delta_ns}')) # show the timestamp delta for markouts

    branch_timestamps = otq.Chainlet(
        otq.attach([
            branch_underlying_timestamps, 
            branch_markout_timestamps],
        otq.Merge()), # merge the two branches, so JOIN_BY_TIME will use this combined set of underlying and markout timestamps to match on the order book timestamps
        otq.Passthrough(fields='TIME_DELTA_NS').node_name(tick_type)) # no need to pass through the rest of the fields


    branch_order_book_snapshots = otq.ObSnapshotFlat(
        bucket_interval=order_book_snapshot_interval, 
        bucket_interval_units=order_book_snapshot_interval_units, 
        max_levels=order_book_levels).tick_type(order_book_tick_type).node_name(order_book_tick_type) # generate order book snapshots from order book price level ticks


    query = otq.Graph(otq.Chainlet(
        otq.attach([ # attach() funnels multiple branches into a JOIN or MERGE
            branch_timestamps,
            branch_order_book_snapshots], # use JOIN_BY_TIME to match the order book snapshot timestamps to the underlying timestamps and markout timestamps
        otq.JoinByTime(join_type='INNER', source_order=tick_type, leading_sources=tick_type, same_timestamp_join_policy='LATEST_TICKS', match_if_identical_times=False, add_source_prefix=False)), # see OMD KB-190 for description of parameters

        otq.AddFields(fields=f'TIMESTAMP = TIMESTAMP, SYMBOL_NAME = _SYMBOL_NAME, TICK_TYPE = "{tick_type}", OB_SNAPSHOT_INTERVAL = "{order_book_snapshot_interval}_{order_book_snapshot_interval_units}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'),
        otq.Table(fields='TIMESTAMP, SYMBOL_NAME, TICK_TYPE, OB_SNAPSHOT_INTERVAL', keep_input_fields=True))) # rearrange column names

    return query

    '''
    sample output:

    CME::ES\H21
                                  Time                     TIMESTAMP  SYMBOL_NAME TICK_TYPE OB_SNAPSHOT_INTERVAL                 TRD.TIMESTAMP  TIME_DELTA_NS            PRL_FULL.TIMESTAMP  BID_PRICE1              BID_UPDATE_TIME1  BID_SIZE1  ASK_PRICE1              ASK_UPDATE_TIME1  ASK_SIZE1  BID_PRICE2              BID_UPDATE_TIME2  BID_SIZE2  ASK_PRICE2              ASK_UPDATE_TIME2  ASK_SIZE2  QUERY_EXECUTION_TIME_GMT
    0   2021-02-19 10:00:00.056874261 2021-02-19 10:00:00.056874261  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:00.056874261              0 2021-02-19 10:00:00.056874261  3,923.2500 2021-02-19 10:00:00.056874261         55  3,923.5000 2021-02-19 10:00:00.049473859         49  3,923.0000 2021-02-19 10:00:00.001075759         88  3,923.7500 2021-02-19 09:59:59.709070689         87            20210225174137
    1   2021-02-19 10:00:00.069971815 2021-02-19 10:00:00.069971815  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:00.069971815              0 2021-02-19 10:00:00.069971815  3,923.2500 2021-02-19 10:00:00.069658175         65  3,923.5000 2021-02-19 10:00:00.069971815         39  3,923.0000 2021-02-19 10:00:00.001075759         88  3,923.7500 2021-02-19 09:59:59.709070689         87            20210225174137
    2   2021-02-19 10:00:00.070087827 2021-02-19 10:00:00.070087827  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:00.070087827              0 2021-02-19 10:00:00.070087827  3,923.2500 2021-02-19 10:00:00.069658175         65  3,923.5000 2021-02-19 10:00:00.070087827         31  3,923.0000 2021-02-19 10:00:00.001075759         88  3,923.7500 2021-02-19 09:59:59.709070689         87            20210225174137
    3   2021-02-19 10:00:00.070164703 2021-02-19 10:00:00.070164703  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:00.070164703              0 2021-02-19 10:00:00.070164703  3,923.2500 2021-02-19 10:00:00.070163533         68  3,923.5000 2021-02-19 10:00:00.070164703         30  3,923.0000 2021-02-19 10:00:00.001075759         88  3,923.7500 2021-02-19 09:59:59.709070689         87            20210225174137
    4   2021-02-19 10:00:00.070181907 2021-02-19 10:00:00.070181907  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:00.070181907              0 2021-02-19 10:00:00.070181907  3,923.2500 2021-02-19 10:00:00.070163533         68  3,923.5000 2021-02-19 10:00:00.070181907         18  3,923.0000 2021-02-19 10:00:00.001075759         88  3,923.7500 2021-02-19 09:59:59.709070689         87            20210225174137
    ...
    55  2021-02-19 10:00:01.069971815 2021-02-19 10:00:01.069971815  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:01.069971815     1000000000 2021-02-19 10:00:01.069854931  3,923.5000 2021-02-19 10:00:01.069852165         58  3,923.7500 2021-02-19 10:00:01.069854931         36  3,923.2500 2021-02-19 10:00:01.068062901         64  3,924.0000 2021-02-19 10:00:01.000484697        119            20210225174137
    56  2021-02-19 10:00:01.070087827 2021-02-19 10:00:01.070087827  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:01.070087827     1000000000 2021-02-19 10:00:01.070026353  3,923.5000 2021-02-19 10:00:01.069852165         58  3,923.7500 2021-02-19 10:00:01.070026353         34  3,923.2500 2021-02-19 10:00:01.068062901         64  3,924.0000 2021-02-19 10:00:01.000484697        119            20210225174137
    57  2021-02-19 10:00:01.070164703 2021-02-19 10:00:01.070164703  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:01.070164703     1000000000 2021-02-19 10:00:01.070026353  3,923.5000 2021-02-19 10:00:01.069852165         58  3,923.7500 2021-02-19 10:00:01.070026353         34  3,923.2500 2021-02-19 10:00:01.068062901         64  3,924.0000 2021-02-19 10:00:01.000484697        119            20210225174137
    58  2021-02-19 10:00:01.070181907 2021-02-19 10:00:01.070181907  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:01.070181907     1000000000 2021-02-19 10:00:01.070026353  3,923.5000 2021-02-19 10:00:01.069852165         58  3,923.7500 2021-02-19 10:00:01.070026353         34  3,923.2500 2021-02-19 10:00:01.068062901         64  3,924.0000 2021-02-19 10:00:01.000484697        119            20210225174137
    59  2021-02-19 10:00:01.070185251 2021-02-19 10:00:01.070185251  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:01.070185251     1000000000 2021-02-19 10:00:01.070026353  3,923.5000 2021-02-19 10:00:01.069852165         58  3,923.7500 2021-02-19 10:00:01.070026353         34  3,923.2500 2021-02-19 10:00:01.068062901         64  3,924.0000 2021-02-19 10:00:01.000484697        119            20210225174137
    ...
    563 2021-02-19 10:00:09.770420805 2021-02-19 10:00:09.770420805  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:09.770420805     1000000000 2021-02-19 10:00:09.769801379  3,924.2500 2021-02-19 10:00:09.759265811        168  3,924.5000 2021-02-19 10:00:09.769801379         39  3,924.0000 2021-02-19 10:00:09.623219207         72  3,924.7500 2021-02-19 10:00:09.760393315         73            20210225174138
    564 2021-02-19 10:00:09.836228863 2021-02-19 10:00:09.836228863  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:09.836228863              0 2021-02-19 10:00:09.836228863  3,924.2500 2021-02-19 10:00:09.772658213        163  3,924.5000 2021-02-19 10:00:09.836228863         38  3,924.0000 2021-02-19 10:00:09.623219207         72  3,924.7500 2021-02-19 10:00:09.760393315         73            20210225174138
    565 2021-02-19 10:00:09.945518217 2021-02-19 10:00:09.945518217  CME::ES\H21       TRD              1_TICKS 2021-02-19 10:00:09.945518217              0 2021-02-19 10:00:09.945518217  3,924.2500 2021-02-19 10:00:09.897994935        171  3,924.5000 2021-02-19 10:00:09.945518217         25  3,924.0000 2021-02-19 10:00:09.910730005         73  3,924.7500 2021-02-19 10:00:09.922013395         75            20210225174138
    '''


def build_query_test_01( # this is just a test query
    tick_type='PRL_FULL',

    bucket_interval='1',
    bucket_interval_units='TICKS',
    order_book_levels='2'):

    query_prefix = otq.Chainlet(
        otq.ObSnapshot(bucket_interval=bucket_interval, bucket_interval_units=bucket_interval_units, max_levels=order_book_levels).tick_type(tick_type), # generate order book snapshots from order book price level ticks
        otq.AddFields(fields='TIMESTAMP_ORIGINAL = TIMESTAMP')) # keep track of original tick timestamps

    query = otq.Graph(otq.Chainlet(
        otq.attach( # attach() funnels multiple branches into a MERGE or JOIN
            [otq.Chainlet(
                query_prefix,
                otq.FirstTick(), # get first tick in time series. OneTick puts the original tick timestamp into TICK_TIME field
                otq.UpdateFields(set='TIMESTAMP_ORIGINAL = TICK_TIME')),

            otq.Chainlet(
                query_prefix,
                otq.WhereClause(where=f'TIMESTAMP_ORIGINAL = UPDATE_TIME')), 

            otq.Chainlet(
                query_prefix,
                otq.LastTick(), # get last tick in time series. OneTick puts the original tick timestamp into TICK_TIME field
                otq.UpdateFields(set='TIMESTAMP_ORIGINAL = TICK_TIME'))
            ],

        otq.Merge(identify_input_ts=False)), # merge the input branches together
        otq.AddFields(fields=f'SYMBOL_NAME = _SYMBOL_NAME, TICK_TYPE = "{tick_type}", OB_SNAPSHOT_INTERVAL = "{bucket_interval}_{bucket_interval_units}", QUERY_EXECUTION_TIME_GMT=AS_YYYYMMDDHHMMSS(NOW(), "GMT")'),
        otq.Table(fields='TIMESTAMP_ORIGINAL, SYMBOL_NAME, TICK_TYPE, OB_SNAPSHOT_INTERVAL', keep_input_fields=True), # rearrange column names
        otq.Passthrough(fields='TICK_TIME', drop_fields=True), # drop these fields
        otq.OrderBy('TIMESTAMP_ORIGINAL asc, UPDATE_TIME asc')))

    return query


