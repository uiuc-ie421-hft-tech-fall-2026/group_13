"""Build the unified command market.pyz.

market.pyz is self-contained: market.py is the entry point (the `run` and
`strategies` subcommands), and it bundles everything iex-session.pyz carries so
that when it is invoked per-day (`market.pyz <YYYYMMDD> <SYMBOL> --exchange ...`)
it runs the proven single-day session itself. iex_week.py drives that per-day
loop over the expanded timeline and all tickers.
"""
import os
from pathlib import Path
import zipfile
import vm

HERE = Path(__file__).resolve().parent
SERVER = Path(os.environ.get('IE421_REPO', Path.home() / 'Documents/group_02_project-fork')) / 'server'
W3 = HERE.parent / 'AAPL Tape Replay/Competition/w3'


def build(dest):
    loaders = SERVER / 'dataloaders'
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(HERE / 'market.py', '__main__.py')
        for name in ['market.py', 'session.py', 'iex_week.py', 'exchanges.py',
                     'vm.py', 'feed.py', 'book.py', 'reports.py', 'example_strategy.py']:
            z.write(HERE / name, name)
        z.write(HERE / 'STRATEGY_GUIDE.md', 'STRATEGY_GUIDE.md')
        z.write(HERE / 'binary_db_loader.cpp', 'binary_db_loader.cpp')
        for name in ('common/mt_common.h', 'NASDAQ_ITCH/src/nasdaq_parser_mt.cpp', 'CME/src/cme_parser_mt.cpp'):
            z.write(HERE / 'pr37' / name, 'pr37/' + name)
        for name in ['engine', 'config', 'order_book', 'strategy', 'profit_target_extension']:
            z.write(W3 / (name + '.py'), name + '.py')
        z.writestr('generic', vm.schema(loaders))
        for name in ['format.cfg', 'example_locator.server']:
            z.write(loaders / name, name)
        for name in ['utils/logger.cpp', 'utils/logger.h'] + [
                'parsers/IEX/src/' + n for n in ('iex_parser_mt.cpp', 'decode_messages.cpp', 'decode_messages.h')]:
            data = (SERVER / name).read_text()
            if name.endswith('iex_parser_mt.cpp'):
                data = data.replace('#else\n    cpu_set_t set;',
                                    '#elif defined(__APPLE__)\n    return false;\n#else\n    cpu_set_t set;')
            z.writestr(name, data)


if __name__ == '__main__':
    out = HERE.parent / 'output/market.pyz'
    out.parent.mkdir(exist_ok=True)
    build(out)
    print(out)
