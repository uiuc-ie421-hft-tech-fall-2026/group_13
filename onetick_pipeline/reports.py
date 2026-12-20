"""Run W3 in its own interpreter to isolate W3 imports from the week-one engine."""
import csv
import json
from pathlib import Path
import sys
def write(folder, name, fields, rows):
    with (folder/name).open("w", newline="") as out:
        writer = csv.DictWriter(out, fields)
        writer.writeheader()
        writer.writerows(rows)

def report(folder,e,clock):
    folder.mkdir(parents=True)
    summary = dict(fills=len(e.fills), net_pnl=e.net()/10000, costs=e.costs/10000,
                   final_inventory=e.inventory)
    (folder/"summary.json").write_text(json.dumps(summary, indent=2))
    write(folder, "fills.csv", "fill_id ts side kind price qty order_id trade_print inventory_after mid time_et".split(),
          (dict(f, time_et=clock(f["ts"])) for f in e.fills))
    write(folder, "orders.csv", ["ts","time_et","event","order_id","kind","side","price","qty","note"],
          (dict(ts=t,time_et=clock(t),event=ev,order_id=i,kind=k,side=s,
                price=p/100 if p!="" else "",qty=n,note=note)
           for t,ev,i,k,s,p,n,note in e.log))
    write(folder, "inventory_pnl.csv", ["ts","inventory","net_pnl_mid"],
          (dict(ts=t,inventory=i,net_pnl_mid=net/10000) for t,i,net,*_ in e.history))
    return summary

if __name__=="__main__":
    sys.path.insert(0, str(Path("Competition").resolve()))
    from market import events, reference
    from contest import clock

    for name, e in zip(("baseline", "profit_target"), reference(events())):
        report(Path("reports")/name,e,clock)
