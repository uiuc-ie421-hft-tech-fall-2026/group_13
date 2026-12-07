# OneTick Runbook — getting a live load + query-back validated

**Audience:** future-me on another machine (esp. the Windows rig), or a fresh Claude
Code session that needs full context without the Mac's chat history.
**Goal:** run the OneTick loader against a *working* license, validate OneTick's book
against ours (0 mismatches), then mark the OneTick board cards Done.

---

## TL;DR

The OneTick license was never actually dead, and we don't need a new one from the prof.
It's a **node-locked** Fall-2022 POC license: it activates if the VM matches what it's
locked to. Prof confirmed the fix (Discord, Dec 4 2026): **spoof the MAC + roll the VM
clock back before expiry.** The only real remaining obstacle is CPU architecture — and
that's solved by running on an **x86_64 host** (the Windows rig), not the arm64 Mac.

Everything in code is already done and merged. This is now pure execution:
1. On the Windows rig: `vagrant up` the repo VM, with MAC + clock set (below).
2. Inside the VM: `setup.sh` → add IEX db to locator → `load_iex.sh` → `query_back.py`.
3. 0 mismatches → mark the board OneTick cards Done.

---

## Background — why this was stuck, and what unblocked it

Station 2–3 (the OneTick load) looked blocked for weeks. The real reasons, in order of
discovery:

1. **Wrong filename.** Old notes/`setup.sh` pointed at `onetickdb.zip`, which 404s. The
   real license file is **`onetick.zip`** at `davidl.web.illinois.edu/dropbox/downloads/onetick/`
   (fixed in `setup.sh`). The server software is a separate ~521 MB file there:
   `one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz`.
2. **NetID/Shibboleth gating** on those downloads (web SSO — *not* bypassed by the UIUC
   VPN; the VPN was always a red herring). Download them in an authenticated browser.
3. **The license is the Fall-2022 POC license**, with three enforced node-locks:
   - **Expired** `20221008` (Oct 8 2022)
   - **MAC-locked** to `02:FE:C0:34:C3:ED` (repo VM defaults to `5CA1AB1E0001`)
   - **4-CPU cap** (repo VM uses 2 → already under the cap, nothing to do)

   We first assumed "expired = dead, need a new one." **Wrong.** The prof clarified it's
   node-locked, not dead: make the VM *look like* the node the license expects.

4. **The actual hard blocker: architecture.** The OneTick server is `x86_64` Linux. The
   dev Mac is an M4 Pro (**arm64**), and VirtualBox on Apple Silicon can't run x86_64
   guests (no cross-arch emulation). → Run it on an **x86_64 host**. The Windows rig is
   native x86_64, so VirtualBox runs at full speed and the prof's `VBoxManage` commands
   apply verbatim. (Mac fallback via QEMU emulation exists — see bottom — but it's slow.)

---

## Environment: use the Windows rig

| | Mac (M4 Pro) | **Windows rig** |
|---|---|---|
| Arch vs. OneTick (x86_64) | arm64 → must emulate | **native x86_64** ✅ |
| Hypervisor | QEMU/UTM workarounds | **VirtualBox native** (what the repo targets) |
| Speed | ~5–15× slower (TCG) | full speed (VT-x/AMD-V) |
| Prof's commands | need translating to QEMU | apply **as-is** |

The repo's `server/Vagrantfile` provisions `ubuntu/focal64` (Ubuntu 20.04 x86_64), 10 GB
RAM, 2 CPU, MAC `5CA1AB1E0001`, host port 40001 → guest 40001. Built for exactly this.

### Windows prerequisites
- **VirtualBox** + **Vagrant** installed.
- **VT-x / AMD-V enabled in BIOS** (required for 64-bit guests).
- If the VM won't boot 64-bit or is weirdly slow, **Hyper-V / WSL2 / Docker Desktop** may
  be grabbing the hypervisor. Disable Hyper-V (`bcdedit /set hypervisorlaunchtype off`,
  reboot) if VirtualBox fights it.

---

## Step-by-step (Windows rig)

### 0. Get the two OneTick files (NetID-gated — download in a browser)
From `https://davidl.web.illinois.edu/dropbox/downloads/onetick/`:
- `one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz`  (~521 MB, server software)
- `onetick.zip`  (~2.3 KB, the license: `global`, `license.dat`, `license.info`, README)

Place **both** in the repo's `server/` folder (that becomes `/vagrant` inside the VM).
**Do not commit them** — they're large/licensed. Add to `.gitignore` if needed.

### 1. Clone/pull the repo on the Windows rig
```
git clone <origin>   # github.com/ast3wart/group_02_project-fork.git
# or: git pull    (main has everything merged)
cd group_02_project-fork/server
```

### 2. Set the MAC + clock in the Vagrantfile (do NOT commit this edit)
The license needs the VM to present MAC `02:FE:C0:34:C3:ED` and a clock before Oct 8 2022.
With Vagrant the clean place is `server/Vagrantfile`, inside the
`config.vm.provider "virtualbox" do |vb|` block:

```ruby
  config.vm.provider "virtualbox" do |vb|
    vb.memory = "10000"
    vb.cpus = 2
    # license is MAC-locked to this address (was 5CA1AB1E0001):
    vb.customize ["modifyvm", :id, "--macaddress1", "02FEC034C3ED"]
    # roll the guest hardware clock back to before the 2022-10-08 expiry.
    # value is HOST-RELATIVE OFFSET IN MILLISECONDS, negative = into the past.
    vb.customize ["modifyvm", :id, "--biossystemtimeoffset", "-134500000000"]
  end
```

**Compute the exact offset** (lands at ~Sep 1 2022; recompute, since "now" drifts).
PowerShell:
```powershell
$target = [datetime]"2022-09-01T12:00:00"
[long](($target - (Get-Date)).TotalMilliseconds)   # paste this negative number above
```
Sanity check: as of early Dec 2026 it's about **-134,500,000,000** ms (~1557 days back).
The offset is host-relative, so the guest stays ~4 years behind forever — it won't creep
back up to Oct 2022 during any run.

### 3. Bring the VM up
```
vagrant up
vagrant ssh
```
Inside the VM, confirm the two locks took:
```
ip link            # the NIC MAC should read 02:fe:c0:34:c3:ed
date               # should read sometime in Sep 2022
```

### 4. Stop the clock from being "corrected" back to today
Ubuntu will try to NTP-sync to real time and re-expire the license instantly. Kill it:
```
sudo timedatectl set-ntp false
sudo systemctl stop systemd-timesyncd
```
Also disable VirtualBox Guest Additions time-sync (belt & suspenders). From the **host**:
```
VBoxManage guestproperty set "<vm-name>" "/VirtualBox/GuestAdd/VBoxService/--timesync-set-threshold" 9999999999999
```
Re-check `date` inside the guest still reads 2022 after a minute.

### 5. Install the OneTick server + license
Inside the VM (`/vagrant` == the host `server/` folder):
```
cd /vagrant
./setup.sh
```
`setup.sh` (already fixed to use `onetick.zip`) untars the server into `/vagrant/OMD`,
runs OneTick's `setup.pl`, unzips the license into `client_data/config`, and moves
`global` into `license_repository/`.

If OneTick still reports an invalid/expired license here, re-verify MAC (`ip link`) and
`date` — those are the two things the license checks.

### 6. Register the IEX database in the locator
Add the `<db ID="IEX" ...>` block from `server/dataloaders/example_locator.server` into
the OneTick `locator.server`. (See `server/dataloaders/README.md` / `W3_LOADER_PREP.md`.)
Set config env:
```
export INSTALL_DIR=/vagrant/OMD
export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt
```

### 7. Load a day
Start with the **bundled AAPL sample** (ships in the repo at
`example_data/iex_20261103/` — no big data download needed, enough to prove the path):
```
cd /vagrant/dataloaders
./load_iex.sh                 # defaults to 20261103 + bundled AAPL slice
```
For a full day, pass a date + a folder holding `<date>_trd.csv` / `<date>_prl.csv`:
```
./load_iex.sh 20261103 /path/to/parsed/full
```
`load_iex.sh` runs `ascii_loader_daily.exe` once for trades and once for price levels
(both via `format.cfg` → `generic`, keyed on the Tick Type column).

### 8. Query back + validate — this is the deliverable
```
python3 query_back.py 20261103 AAPL
```
This queries ticks back out of OneTick, rebuilds top-of-book with `ObSnapshotFlat`, and
reconciles it against the book `backtester/order_book.py` builds from the same source CSV
(the OneTick analogue of the SS feed-replay lossless check). **0 mismatches = load +
query-back verified.** The source side already runs and reports best bid 332.66 / best
ask 333.22; a clean run means OneTick's book matches.

### 9. Mark it done
Once `query_back.py` reports 0 mismatches against a real OneTick load, **then** move the
OneTick board cards to Done. (They were deliberately kept open until a live run — code
being merged was never the same as the loader having actually run.)

---

## Gotchas / troubleshooting
- **License invalid/expired after setup.sh** → MAC or clock didn't take. `ip link` must
  show `02:fe:c0:34:c3:ed`; `date` must read pre-Oct-8-2022. NTP re-syncing is the usual
  culprit (step 4).
- **64-bit guest won't boot / super slow** → VT-x off in BIOS, or Hyper-V/WSL2 stealing
  the hypervisor (prereqs above).
- **Vagrant resets the MAC on `reload`** → it re-applies the Vagrantfile, so keep the
  `02FEC034C3ED` line in the Vagrantfile rather than setting MAC by hand post-up.
- **Stale `onetickdb.zip` strings** → a couple of doc/error strings in `load_iex.sh` and
  `W3_LOADER_PREP.md` still say `onetickdb.zip`; the real file is `onetick.zip`
  (`setup.sh` is already correct). Harmless, just ignore the old name.

---

## Mac (M4) fallback — QEMU/UTM, only if no x86_64 host is available
VirtualBox can't, but **QEMU can emulate x86_64 on Apple Silicon** (software TCG — slow,
~5–15×, but fine for a one-time validation). UTM is a GUI over QEMU.
- Create an **Emulate** (not Virtualize) x86_64 Linux VM.
- MAC: `-device e1000,netdev=n0,mac=02:FE:C0:34:C3:ED` (or set it in UTM's NIC settings).
- Clock: `-rtc base=2022-09-01T12:00:00,clock=vm` (UTM: QEMU → Arguments; UTM won't
  expand `$(date ...)`, so use a static date). Then `timedatectl set-ntp false` in guest.
- Same OneTick steps (5–8) after that.
Use this only if the Windows rig is unavailable or turns out to be ARM.

---

## Context snapshot (what's already done, as of Dec 2026)
- **Merged to `main`:**
  - PR #20 — W3 OneTick loader + query-back prep (this folder). `query_back.py` rewritten
    to single-pass incremental validation, cutting on Packet Capture Time (OneTick's
    bucketing clock); `source_book_at` filters (not breaks) because Message-ID order ≠
    timestamp order.
  - PR #19 — SS feed replay + lossless round-trip validation over a real named FIFO
    (`tools/ss_feed_demo.py`, `tools/text_tick_reader.py`), no vendor adapter.
- **`setup.sh`** fixed: `onetickdb.zip` → `onetick.zip`.
- **The `generic` PRL loader map** was stale (pre-`Message ID` layout, every PRL column
  off by one) — fixed, with `tests/test_format_schema.py` pinning it so it can't drift.
- **Forward link:** `query_back.py`'s OneTick query is the same producer the SS feed path
  needs — swap `tools/ss_feed.py`'s CSV source for this OneTick query and the text-tick
  FIFO feeds live from OneTick. Closes W3 and wires the later SS stretch.
- **Still open:** PR #11 (Will's CME/NASDAQ research) — unrelated, deal with separately.
- **Lane reminder:** this is stations 2–3 (loader) only. Don't edit the parser, strategy,
  or query *source* outside this lane; log cross-lane issues to `KNOWN_ISSUES.md`.
