#!/usr/bin/env python3
"""Reference CME MDP 3.0 decoder: a slow, simple re-implementation of cme_parser_mt's output.

It exists to check the C++ parser: run both on the same capture and compare the CSVs byte
for byte (server/tests/check_cme_nasdaq.py does this). It decodes with struct.unpack straight
from the MDP 3.0 layout, with none of the C++ code's batching, threading or formatting tricks.

Usage: python ref_cme_decoder.py <capture.pcap> <output_prefix> <ALL | symbols.txt>
(plain .pcap only; instrument names come from definitions in the capture, like the parser's
default first pass.)
"""
import struct
import sys

NULL_PRICE = 2**63 - 1
NULL_I32 = 2**31 - 1
DEF_TEMPLATES = {54, 55, 56, 57, 58, 63}


def records(path):
    with open(path, 'rb') as f:
        gh = f.read(24)
        magic = struct.unpack('<I', gh[:4])[0]
        nsec = {0xa1b2c3d4: False, 0xa1b23c4d: True}[magic]
        while True:
            h = f.read(16)
            if len(h) < 16:
                return
            sec, frac, incl, _ = struct.unpack('<IIII', h)
            data = f.read(incl)
            if len(data) < incl:
                return
            yield sec * 10**9 + (frac if nsec else frac * 1000), data


def udp(frame):
    if len(frame) < 14:
        return None
    off, et = 14, struct.unpack('>H', frame[12:14])[0]
    while et in (0x8100, 0x88a8):
        et = struct.unpack('>H', frame[off + 2:off + 4])[0]
        off += 4
    if et != 0x0800 or frame[off] >> 4 != 4 or frame[off + 9] != 17:
        return None
    if struct.unpack('>H', frame[off + 6:off + 8])[0] & 0x3FFF:
        return None
    dst_ip = frame[off + 16:off + 20]
    off += (frame[off] & 0x0F) * 4
    dport, ulen = struct.unpack('>HH', frame[off + 2:off + 6])
    if ulen < 8 or off + ulen > len(frame):
        return None
    return frame[off + 8:off + ulen], (dst_ip, dport)


def messages(p):
    """The SBE messages of an MDP packet, or None if the chain is invalid."""
    if len(p) < 22:
        return None
    out, off = [], 12
    while off + 2 <= len(p):
        sz = struct.unpack('<H', p[off:off + 2])[0]
        if sz < 10 or off + sz > len(p):
            return None
        out.append(p[off:off + sz])
        off += sz
    return out if off == len(p) else None


def dec(v):
    """PRICE9 mantissa -> exact decimal text, trailing zeros trimmed."""
    sign = '-' if v < 0 else ''
    q, r = divmod(abs(v), 10**9)
    if r == 0:
        return f'{sign}{q}'
    return f'{sign}{q}.' + f'{r:09d}'.rstrip('0')


def nul(v):
    return '' if v == NULL_I32 else str(v)


def main():
    cap, prefix, sym_arg = sys.argv[1:4]
    names = {}
    for _, frame in records(cap):
        u = udp(frame)
        msgs = messages(u[0]) if u else None
        for m in msgs or []:
            bl, tid, schema = struct.unpack('<HHH', m[2:8])
            if schema == 1 and tid in DEF_TEMPLATES and bl >= 59:
                body = m[10:]
                sym = body[35:55].split(b'\0')[0].decode('latin-1').rstrip(' ')
                if sym:
                    names[struct.unpack('<i', body[55:59])[0]] = sym
    if sym_arg == 'ALL':
        wanted = None
    else:
        by_name = {}
        for i, s in names.items():
            by_name.setdefault(s, set()).add(i)
        wanted = set()
        for line in open(sym_arg, encoding='latin-1'):
            s = line.strip()
            if s:
                wanted |= by_name.get(s, {int(s)} if s.isdigit() else set())

    def sym(i):
        return names.get(i, str(i))

    trd = open(prefix + '_trd.csv', 'w', newline='\n')
    prl = open(prefix + '_prl.csv', 'w', newline='\n')
    trd.write('Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,'
              'Sale Condition,Security ID,Num Orders,Rpt Seq\n')
    prl.write('Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,'
              'Flag,ASK,Security ID,Price Level,Num Orders,Book,Rpt Seq\n')
    msg_id = 0
    for cap_ns, frame in records(cap):
        u = udp(frame)
        if not u:
            continue
        p = u[0]
        msgs = messages(p)
        if msgs is None:
            continue
        send = struct.unpack('<Q', p[4:12])[0]
        for m in msgs:
            msg_id += 1
            bl, tid, schema = struct.unpack('<HHH', m[2:8])
            if schema != 1 or tid not in (46, 48):
                continue
            body = m[10:]
            if bl < 9 or 10 + bl + 3 > len(m):
                continue
            transact, mei = struct.unpack('<QB', body[:9])
            gbl, num = struct.unpack('<HB', body[bl:bl + 3])
            entries = body[bl + 3:]
            if gbl < (27 if tid == 46 else 30) or gbl * num > len(entries):
                continue
            pre = f'{cap_ns},{send},{msg_id},{transact},'
            for i in range(num):
                e = entries[i * gbl:(i + 1) * gbl]
                px, size, sid, rpt, orders = struct.unpack('<qiiIi', e[:24])
                if wanted is not None and sid not in wanted:
                    continue
                if tid == 46:
                    level, action, etype = e[24], e[25], chr(e[26])
                    flag = '1' if i == num - 1 and mei & 0x80 else '0'
                    if etype == 'J':
                        prl.write(f'{pre}RESET,{sym(sid)},0,0,J,{flag},0,{sid},0,0,O,{rpt}\n')
                        continue
                    ask = '1' if etype in '1F' else '0'
                    book = 'I' if etype in 'EF' else 'O'
                    act = 'NCDTFO'[action] if action < 6 else '?'
                    price = '' if px == NULL_PRICE else dec(px)
                    prl.write(f'{pre}PRL,{sym(sid)},{price},{nul(size)},{act},{flag},{ask},{sid},{level},'
                              f'{nul(orders)},{book},{rpt}\n')
                else:
                    aggr, action = e[24], e[25]
                    trade_id = struct.unpack('<I', e[26:30])[0]
                    cond = {0: 'NO_AGGRESSOR', 1: 'BUY_AGGRESSOR', 2: 'SELL_AGGRESSOR'}.get(aggr, f'AGGRESSOR_{aggr}')
                    if action == 1:
                        cond += '|CHANGE'
                    elif action == 2:
                        cond += '|DELETE'
                    elif action != 0:
                        cond += f'|ACTION_{action}'
                    price = '' if px == NULL_PRICE else dec(px)
                    trd.write(f'{pre}T,{sym(sid)},{size},{price},{trade_id},{cond},{sid},{nul(orders)},{rpt}\n')
    trd.close()
    prl.close()


if __name__ == '__main__':
    main()
