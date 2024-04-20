#!/usr/bin/perl

use strict;
use warnings;

#use FindBin;
#use English;
#use File::Path;

#use lib 'C:/omd/one_market_data/one_tick/script';
#use OMD::ProcessUtils;

my $ONE_TICK_DIR = $ENV{OMD_DIR}."/one_market_data/one_tick";
print $ENV{OMD_DIR}," ",$ENV{OMD_CLIENT_DIR},"\n";
$ENV{ONE_TICK_CONFIG} = $ENV{OMD_CLIENT_DIR}."/config/one_tick_config.txt";
$ENV{PATH} = "$ONE_TICK_DIR/bin;$ENV{PATH}";

my $cmd = "$ONE_TICK_DIR/bin/tickdb_query.exe ".join(' ',@ARGV);
print $ENV{ONE_TICK_CONFIG},' ',$cmd,"\n";
system($cmd);
