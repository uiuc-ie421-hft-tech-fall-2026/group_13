# Description of Example Queries
test.py -> Example for querying IEX PRL data.

MergeDatabases.py -> Example combining CME and IEX to query both in one query. This is accomplished by getting the symbols from both databases and then combining them using numpy. This i then sent to the query that you want to be run. In the example, this is under "merging two seperate databases" where the combined symbols are bound to Merge. From there you can pass in the corresponding fields from passthrough and execute basic queries using where as the example shows.

VWAPDemo.py -> Example using the builtin otq files. It's worth noting that you can change the parameters of the query in python or the otq file itself. For example, the default parameters compute the VWAP on TRD ticks while the IEX database has PRL ticks.