#!/usr/bin/env python3
"""Reference NASDAQ TotalView-ITCH 5.0 decoder: a slow, simple re-implementation of
nasdaq_parser_mt's output, used to check the C++ parser byte for byte
(server/tests/check_cme_nasdaq.py).

It keeps the order book in plain dicts and walks the packets one by one, with none of the
C++ parser's sharding, merging or hash tables.

Usage: python ref_nasdaq_decoder.py <capture.pcap | directory | @list.txt> <output_prefix> <ALL | symbols.txt>
(plain .pcap input only; decompress .zst files first with zstd -d.)
"""
import calendar
import datetime
import os
import struct
import sys

MIN_LEN = {'S': 12, 'R': 39, 'H': 25, 'Y': 20, 'L': 26, 'V': 35, 'W': 12, 'K': 28, 'J': 35, 'h': 21,
           'A': 36, 'F': 40, 'E': 31, 'C': 36, 'X': 23, 'D': 19, 'U': 35, 'P': 44, 'Q': 40, 'B': 19,
           'I': 50, 'N': 20, 'O': 48}
CROSS = {'O': 'CROSS_OPENING', 'C': 'CROSS_CLOSING', 'H': 'CROSS_HALT_IPO', 'I': 'CROSS_INTRADAY',
         'A': 'CROSS_EXTENDED_CLOSE'}


def inputs(arg):
    if arg.startswith('@'):
        return [l.strip() for l in open(arg[1:]) if l.strip() and not l.startswith('#')]
    if os.path.isdir(arg):
        return [os.path.join(arg, n) for n in sorted(os.listdir(arg)) if n.endswith('.pcap')]
    return [arg]


def records(paths):
    for path in paths:
        with open(path, 'rb') as f:
            magic = struct.unpack('<I', f.read(24)[:4])[0]
            nsec = {0xa1b2c3d4: False, 0xa1b23c4d: True}[magic]
            while True:
                h = f.read(16)
                if len(h) < 16:
                    break
                sec, frac, incl, _ = struct.unpack('<IIII', h)
                data = f.read(incl)
                if len(data) < incl:
                    break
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
    dst = frame[off + 16:off + 20]
    off += (frame[off] & 0x0F) * 4
    dport, ulen = struct.unpack('>HH', frame[off + 2:off + 6])
    if ulen < 8 or off + ulen > len(frame):
        return None
    return frame[off + 8:off + ulen], (dst, dport)


def mold_messages(p):
    """Messages of a MoldUDP64 packet, or None if it isn't one."""
    if len(p) < 20 or any(b < 0x20 or b > 0x7e for b in p[:10]):
        return None
    count = struct.unpack('>H', p[18:20])[0]
    if count in (0, 0xFFFF):
        return [] if len(p) == 20 else None
    out, off = [], 20
    for _ in range(count):
        if off + 2 > len(p):
            return None
        n = struct.unpack('>H', p[off:off + 2])[0]
        if off + 2 + n > len(p):
            return None
        out.append(p[off + 2:off + 2 + n])
        off += 2 + n
    return out if off == len(p) else None


def eastern_midnight_utc_ns(utc_ns):
    sec = utc_ns // 10**9
    y = datetime.datetime.fromtimestamp(sec, datetime.timezone.utc).year

    def first_sunday(month):
        d = datetime.date(y, month, 1)
        return d + datetime.timedelta(days=(6 - d.weekday()) % 7)
    start = calendar.timegm((first_sunday(3) + datetime.timedelta(days=7)).timetuple()) + 7 * 3600
    end = calendar.timegm(first_sunday(11).timetuple()) + 6 * 3600
    off = 4 * 3600 if start <= sec < end else 5 * 3600
    day = (sec - off) // 86400
    return (day * 86400 + off) * 10**9


def px(v):
    return f'{v // 10000}.{v % 10000:04d}'


def main():
    src, prefix, sym_arg = sys.argv[1:4]
    want = None if sym_arg == 'ALL' else {l.strip() for l in open(sym_arg) if l.strip()}
    trd = open(prefix + '_trd.csv', 'w', newline='\n')
    prl = open(prefix + '_prl.csv', 'w', newline='\n')
    trd.write('Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,'
              'Sale Condition,Side\n')
    prl.write('Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,'
              'Flag,ASK,Num Orders\n')
    feed = None
    session = None
    names, orders, levels = {}, {}, {}
    midnight_lo = None

    def wanted(loc):
        if want is None:
            return True
        return loc in names and names[loc] in want

    def sym(loc, stock=None):
        if loc in names:
            return names[loc]
        return stock.decode('latin-1').rstrip(' ') if stock is not None else ''

    def level(loc, side, price, dshares, dorders):
        k = (loc, side, price)
        s, o = levels.get(k, (0, 0))
        s, o = max(s + dshares, 0), max(o + dorders, 0)
        if o == 0:
            levels.pop(k, None)
            return 0, 0
        levels[k] = (s, o)
        return s, o

    for cap_ns, frame in records(inputs(src)):
        u = udp(frame)
        if not u or len(u[0]) < 20:
            continue
        p, addr = u
        if feed is not None and addr != feed:
            continue
        msgs = mold_messages(p)
        if msgs is None:
            continue
        feed = addr
        if p[:10] != session:
            if session is not None:
                names, orders, levels = {}, {}, {}
            session = p[:10]
        if not msgs:
            continue
        seq = struct.unpack('>Q', p[10:18])[0]
        if midnight_lo is None or not (midnight_lo <= cap_ns < midnight_lo + 86400 * 10**9):
            midnight_lo = eastern_midnight_utc_ns(cap_ns)
        for i, m in enumerate(msgs):
            if len(m) < 11:
                continue
            t = chr(m[0])
            if len(m) < MIN_LEN.get(t, 11):
                continue
            loc = struct.unpack('>H', m[1:3])[0]
            if t == 'R':
                names[loc] = m[11:19].decode('latin-1').rstrip(' ')
                continue
            if not wanted(loc):
                continue
            ts = int.from_bytes(m[5:11], 'big')
            pre = f'{cap_ns},{midnight_lo + ts},{seq + i},{ts},'

            def prl_row(price, side, s_o, flag, stock=None):
                s, o = s_o
                prl.write(f'{pre}{t},{sym(loc, stock)},{px(price)},{s},{"Z" if s == 0 else "R"},{flag},{side},{o}\n')

            def trd_row(shares, price, match, cond, side, stock=None):
                trd.write(f'{pre}{t},{sym(loc, stock)},{shares},{px(price)},{match},{cond},{side}\n')

            if t in 'AF':
                ref, side_c, shares, price = struct.unpack('>QcI8xI', m[11:36])
                side = 1 if side_c == b'S' else 0
                if ref in orders:
                    o_loc, o_side, o_price, o_sh = orders[ref]
                    prl_row(o_price, o_side, level(o_loc, o_side, o_price, -o_sh, -1), 0)
                orders[ref] = (loc, side, price, shares)
                prl_row(price, side, level(loc, side, price, shares, 1), 1, m[24:32])
            elif t in 'EC':
                ref, shares, match = struct.unpack('>QIQ', m[11:31])
                if ref not in orders:
                    continue
                o_loc, side, price, o_sh = orders[ref]
                if t == 'E':
                    trd_row(shares, price, match, 'EXECUTED', 'SB'[side == 0])
                else:
                    cond = 'EXECUTED_WITH_PRICE|' + ('PRINTABLE' if m[31:32] == b'Y' else 'NON_PRINTABLE')
                    trd_row(shares, struct.unpack('>I', m[32:36])[0], match, cond, 'SB'[side == 0])
                shares = min(shares, o_sh)
                left = o_sh - shares
                if left:
                    orders[ref] = (o_loc, side, price, left)
                else:
                    del orders[ref]
                prl_row(price, side, level(o_loc, side, price, -shares, 0 if left else -1), 1)
            elif t == 'X':
                ref, shares = struct.unpack('>QI', m[11:23])
                if ref not in orders:
                    continue
                o_loc, side, price, o_sh = orders[ref]
                shares = min(shares, o_sh)
                left = o_sh - shares
                if left:
                    orders[ref] = (o_loc, side, price, left)
                else:
                    del orders[ref]
                prl_row(price, side, level(o_loc, side, price, -shares, 0 if left else -1), 1)
            elif t == 'D':
                ref = struct.unpack('>Q', m[11:19])[0]
                if ref not in orders:
                    continue
                o_loc, side, price, o_sh = orders.pop(ref)
                prl_row(price, side, level(o_loc, side, price, -o_sh, -1), 1)
            elif t == 'U':
                ref, new_ref, shares, price = struct.unpack('>QQII', m[11:35])
                if ref not in orders:
                    continue
                o_loc, side, o_price, o_sh = orders.pop(ref)
                prl_row(o_price, side, level(o_loc, side, o_price, -o_sh, -1), 0)
                orders[new_ref] = (o_loc, side, price, shares)
                prl_row(price, side, level(o_loc, side, price, shares, 1), 1)
            elif t == 'P':
                ref, side_c, shares, stock, price, match = struct.unpack('>QcI8sIQ', m[11:44])
                trd_row(shares, price, match, 'NON_DISPLAYED', 'S' if side_c == b'S' else 'B', stock)
            elif t == 'Q':
                shares, stock, price, match, ct = struct.unpack('>Q8sIQc', m[11:40])
                ct = ct.decode('latin-1')
                trd_row(shares, price, match, CROSS.get(ct, 'CROSS_' + ct), '', stock)
    trd.close()
    prl.close()


if __name__ == '__main__':
    main()
