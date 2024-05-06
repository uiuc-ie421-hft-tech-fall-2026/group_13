import os
import struct
import sys

import datetime as dt

from sbedecoder import SBESchema, SBEMessage


def get_all_msgs(store_dir, schema):
    '''
    Read all iLink SBE messages into single data structure

    Best run in ipython console to manipulate return
    '''
    r = {}
    for fn in os.listdir(store_dir):
        if not fn.endswith('.uuid'):
            continue
        session = fn.split('_')[0]
        session_channel_id = fn[:fn.find('.')]
        uuid = open(store_dir + fn, 'r').read().strip().split()[-1]

        r.setdefault(session, []).extend(parse_file('{}{}_{}/body'.format(store_dir, session_channel_id, uuid), schema))

    return r


def parse_file(fp, schema):
    '''
    Parse a single iLink SBE body file
    '''

    with open(fp, 'rb') as f:
        b = f.read()

    all_msgs = []
    k = 0
    while k < len(b):
        io, seqnum, m, k = parse_message(b, k, schema)
        all_msgs.append(m)

    return all_msgs


def parse_message(b, k, schema):
    '''
    Parse a single iLink SBE message within body file
    '''

    header_len = 13
    io, seqnum, msglen, bl, templateid, schemaid, version = struct.unpack('<cIQHHHH', b[k:k + header_len + 8])
    k += header_len
    m = SBEMessage.parse_message(schema, b[k:k + msglen])
    k += msglen
    return io, seqnum, m, k


def convert_message_format(m):
    '''
    Convert sbedecoder message object to human readable string
    '''
    r = [m.name]
    message_version = 0
    for field in m.fields:
        if field.since_version > message_version > 0:
            continue
        if field.name == 'version':  # as we're iterating fields, save the version, which comes early as part of header
            message_version = field.value

        if field.name == 'sending_time_epoch':
            ts = dt.datetime.utcfromtimestamp(field.value / 1e9).strftime('%Y%m%d-%H:%M:%S.%f')
            r.append('sending_time={}'.format(ts))
            r = ['{}:'.format(ts)] + r
            continue
        r.append('{}={}'.format(field.name, field.value))

    for g in m.groups:
        if g.since_version <= message_version:
            for rg in g.repeating_groups:
                r.append('GROUP')
                for f in rg.fields:
                    r.append('{}={}'.format(f.name, f.value))
    return ' | '.join(r)


def get_all_converted_ilinkv3_messages(store_dir, schema, session_id=None, channel_ids=[]):
    '''
    Convert all sbedecoder msgs to strings

    By default, reads all files in store based on .uuid files
    If session_id is not None, will match all channels for session_id
    If channel_ids, only matches channel_ids
    '''
    r = []
    for fn in os.listdir(store_dir):
        if not fn.endswith('.uuid'):
            continue
        session = fn.split('_')[0]
        session_channel_id = fn[:fn.find('.')]
        if session_id is not None:
            if session != session_id:
                continue
        elif channel_ids:
            if session_channel_id not in channel_ids:
                continue
        uuid = open(store_dir + fn, 'r').read().strip().split()[-1]

        b = open('{}{}_{}/body'.format(store_dir, session_channel_id, uuid), 'rb').read()

        k = 0
        while k < len(b):
            io, seqnum, m, k = parse_message(b, k, schema)
            r.append(convert_message_format(m))
    return r



if __name__ == '__main__':
    '''
    Prints human-readable conversion of iLink SBE messages to stdout

    By default prints all msgs in store/
    python read_sbe.py

    To print all msgs for single session_id:
    python read_sbe.py session_id=<session_id>

    To print all msgs for select session_channel_ids:
    python read_sbe.py <session_channel_id> [<session_channel_id> ...]
    '''

    args = [x for x in sys.argv[1:] if '=' not in x]
    kwargs = {x[:x.find('=')]: x[x.find('=') + 1:] for x in sys.argv[1:] if '=' in x}

    session_id = kwargs['session_id'] if 'session_id' in kwargs else None

    schema = SBESchema()
    schema.parse('cme_ilink_binary_schema.xml')

    r = get_all_converted_ilinkv3_messages('store/', schema, session_id=session_id, channel_ids=args)
    print('\n'.join(r))
