# ACCESS SOLVED (Dec 18) — how to reach the FIN556 VM

The VM is NOT reached by raw SSH to its IP. It's behind **Apache Guacamole**
(the prof's method, posted in the grp03 channel 12/14):
1. UIUC Cisco VPN, **profile = Tunnel All** (not Split Tunnel).
2. Browser → **https://vpn2.fintech.illinois.edu/guacamole** → log in (NetID + Duo).
3. Open the **`rdp_fin556vm`** connection → full XFCE desktop ON `fin556btvmcli`.
4. Open a terminal → you're `astew24@fin556btvmcli`, inside the lab network.

Confirmed on the VM (Dec 18, read-only recon): hostname `fin556btvmcli`; OneTick
tick server LISTENING on `0.0.0.0:40001`; `astew24` is in groups `fa26-ie421-onl`,
`fin556vm-ssh`, `fa26-ie421-grp13`; home dir is writable.

**LOAD IS BLOCKED for the student account** (so the ask below is still needed):
- license.dat = `LIC_NO_READ`, license_repository/global = `GLOBAL_NO_READ`
  → can't read the license → can't run the loader or a personal OneTick instance.
- `/onetick/data` = `DATA_RO`, locator.server = not writable (both `onetick:onetick`).
- `sudo` = password required (no passwordless path to the `onetick` user).
Loader binary `ascii_loader_daily.exe` IS present; config + locator are readable.

---

# Message to send the prof (OneTick VM access)

**Ready to paste into Discord.** Both asks are specific because I already did the
diagnosis on my end (Dec 18, ~midnight): our load/query-back pipeline is validated
locally (301 snapshots, 0 mismatches), and the VPN routing is sorted — the only
things left are firewall access and a writable place to load.

---

> Hey Professor — thank you again for the OneTick server! I got onto the VM through
> Guacamole (the `rdp_fin556vm` desktop) and I can see the tick server running on
> :40001 — awesome. I've got our IEX AAPL data + loader ready to go.
>
> Two quick things so I can do the load myself:
>  1. What's the **password for my `astew24` account**? My NetID password doesn't work
>     for `sudo`, so I think the account has its own local one that I don't have.
>  2. Am I set up to run things as the `onetick` user (e.g. `sudo -iu onetick`)? The
>     license + `/onetick/data` are `onetick`-only, so I'd need that to run the loader.
>
> If it's easier on your end, you could also just run our one loader script as `onetick`
> and I'll handle the query-back + validation. Either way — no rush, thanks!

---

## Context for us (not for the message)
- Diagnosis evidence: `route -n get` shows both lab IPs via `utun6` under Tunnel All;
  `ping`/`nc` to `10.30.200.59` get zero response on 22/80/443/2049/40001 → firewall drop.
- What's staged on our side: `fin556_run.sh`, `FIN556_RUN.md` (path map + locator block),
  the validated `load_iex.sh` / `format.cfg` / `generic` / `query_back.py`.
- Local proof the pipeline is correct: `python3 query_back.py 20261103 AAPL` →
  "checked 301 book snapshots, 0 top-of-book mismatches", 16/16 tests pass.
- When access + a writable DB exist: scp this dir to the VM, `./fin556_run.sh 20261103 <datadir>`,
  confirm 0 mismatches, mark OneTick cards Done, write up for the report.
