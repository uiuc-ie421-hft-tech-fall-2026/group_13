<#
.SYNOPSIS
  Time the IEX parser on a pcap and append the results to baseline.csv.

.DESCRIPTION
  Runs the parser -Runs times (plus an optional discarded warm-up run) and records, per run:
    wall time   - Stopwatch around the whole process
    CPU time    - Process.TotalProcessorTime (user + kernel)
    peak memory - Process.PeakWorkingSet64, polled every ~10 ms while it runs
    output rows - lines in <prefix>_trd.csv + <prefix>_prl.csv minus the 2 header lines
  and derives MB/s (input bytes / wall, MB = 10^6 bytes), msgs/s (output rows / wall),
  packets/s (if -Packets is given, e.g. from `capinfos -c`), and CPU% (CPU / wall).

  The parser's own timer uses time() (1-second resolution), so it is not used.
  Windows has no /usr/bin/time -v or perf, hence the .NET process APIs.

.EXAMPLE
  .\run_baseline.ps1 -Exe ..\parsers\IEX\src\iex_parser.exe -Build O2 `
      -InputPcap C:\data\slice_1gb.pcap -Symbols ALL -Packets 9500000 -Runs 3 -Warmup

.EXAMPLE
  # Multithreaded parser: extra flags go in -ExtraArgs and are recorded in the note column
  .\run_baseline.ps1 -Exe ..\parsers\IEX\src\iex_parser_mt.exe -Build MT-O2 `
      -InputPcap C:\data\slice_1gb.pcap -Symbols ALL -ExtraArgs "--threads 8" -Csv .\mt_prototype.csv -Runs 3 -Warmup
#>
param(
    [Parameter(Mandatory)] [string] $Exe,
    [Parameter(Mandatory)] [string] $InputPcap,
    [Parameter(Mandatory)] [string] $Build,            # label only, e.g. O2 / O0
    [string] $Symbols = "ALL",                          # "ALL" or path to a symbols .txt
    [long]   $Packets = 0,                              # packet count from capinfos (optional)
    [int]    $Runs = 3,
    [switch] $Warmup,                                   # do one extra run first and discard it
    [string] $OutDir = (Join-Path $env:TEMP "iex_bench_out"),
    [string] $Csv = (Join-Path $PSScriptRoot "baseline.csv"),
    [string] $Note = "",
    [switch] $KeepOutput,                               # keep the parsed CSVs of the last run
    [string] $MsysBin = "C:\msys64\ucrt64\bin",         # parser needs MSYS2 runtime DLLs
    [string] $ExtraArgs = ""                            # appended to the parser command line, e.g. "--threads 8"
)

$ErrorActionPreference = "Stop"

if (Test-Path $MsysBin) { $env:PATH = "$MsysBin;$env:PATH" }
$Exe       = (Resolve-Path $Exe).Path
$InputPcap = (Resolve-Path $InputPcap).Path
if ($Symbols -ne "ALL") { $Symbols = (Resolve-Path $Symbols).Path }
New-Item -ItemType Directory -Force $OutDir | Out-Null

# Fast newline counter (PowerShell byte loops are far too slow for multi-GB CSVs).
if (-not ("LineCounter" -as [type])) {
    Add-Type -TypeDefinition @"
public static class LineCounter {
    public static long Count(string path) {
        long n = 0; var buf = new byte[1 << 22];
        using (var fs = new System.IO.FileStream(path, System.IO.FileMode.Open, System.IO.FileAccess.Read, System.IO.FileShare.Read, 1 << 22)) {
            int r; while ((r = fs.Read(buf, 0, buf.Length)) > 0) for (int i = 0; i < r; i++) if (buf[i] == 10) n++;
        }
        return n;
    }
}
"@
}

$gitSha = (git -C $PSScriptRoot rev-parse --short HEAD 2>$null)
if (-not $gitSha) { $gitSha = "unknown" }
$dirty = (git -C $PSScriptRoot status --porcelain 2>$null)
if ($dirty) { $gitSha = "$gitSha+dirty" }

$inputBytes = (Get-Item $InputPcap).Length
$prefix     = Join-Path $OutDir "bench"

function Invoke-OneRun([int] $i, [bool] $record) {
    Remove-Item "$prefix*" -ErrorAction SilentlyContinue
    $stdout = Join-Path $OutDir "stdout.txt"
    $stderr = Join-Path $OutDir "stderr.txt"

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $argList = @("`"$InputPcap`"", "`"$prefix`"", "`"$Symbols`"")
    if ($ExtraArgs) { $argList += $ExtraArgs }
    $p = Start-Process -FilePath $Exe -ArgumentList $argList `
            -NoNewWindow -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    $null = $p.Handle            # keep the handle open so CPU time / exit code survive exit
    $peak = 0L
    while (-not $p.HasExited) {
        try { $p.Refresh(); if ($p.PeakWorkingSet64 -gt $peak) { $peak = $p.PeakWorkingSet64 } } catch {}
        # Wait on the process itself instead of sleeping: returns as soon as it exits, so the
        # stopwatch isn't inflated by up to one poll interval. A fixed 100 ms sleep added up to
        # 0.1 s, which is noise for a 10 s run but up to 30% of a 0.35 s MT run.
        [void]$p.WaitForExit(10)
    }
    $p.WaitForExit()
    $sw.Stop()

    $wall = $sw.Elapsed.TotalSeconds
    $cpu  = $p.TotalProcessorTime.TotalSeconds
    $trdRows = if (Test-Path "${prefix}_trd.csv") { [LineCounter]::Count("${prefix}_trd.csv") - 1 } else { 0 }
    $prlRows = if (Test-Path "${prefix}_prl.csv") { [LineCounter]::Count("${prefix}_prl.csv") - 1 } else { 0 }
    $outBytes = 0L; Get-ChildItem "${prefix}_*.csv" -ErrorAction SilentlyContinue | ForEach-Object { $outBytes += $_.Length }
    $rows = $trdRows + $prlRows

    $row = [pscustomobject]@{
        timestamp    = (Get-Date).ToString("s")
        git_sha      = $gitSha
        build        = $Build
        exe          = Split-Path $Exe -Leaf
        input        = Split-Path $InputPcap -Leaf
        input_bytes  = $inputBytes
        packets      = $Packets
        symbols      = if ($Symbols -eq "ALL") { "ALL" } else { Split-Path $Symbols -Leaf }
        run          = if ($record) { $i } else { "warmup" }
        exit_code    = $p.ExitCode
        wall_s       = [math]::Round($wall, 3)
        cpu_s        = [math]::Round($cpu, 3)
        cpu_pct      = [math]::Round(100 * $cpu / $wall, 1)
        peak_mb      = [math]::Round($peak / 1e6, 1)
        trd_rows     = $trdRows
        prl_rows     = $prlRows
        out_mb       = [math]::Round($outBytes / 1e6, 1)
        mb_per_s     = [math]::Round(($inputBytes / 1e6) / $wall, 1)
        msgs_per_s   = [math]::Round($rows / $wall, 0)
        pkts_per_s   = if ($Packets -gt 0) { [math]::Round($Packets / $wall, 0) } else { "" }
        note         = ("$Note $ExtraArgs").Trim()
    }
    if ($p.ExitCode -ne 0) { Write-Warning "Parser exited with $($p.ExitCode); see $stderr" }
    return $row
}

if ($Warmup) {
    Write-Host "Warm-up run (discarded)..."
    $w = Invoke-OneRun 0 $false
    Write-Host ("  warmup: wall {0}s  cpu {1}%  peak {2} MB" -f $w.wall_s, $w.cpu_pct, $w.peak_mb)
}

$results = @()
for ($i = 1; $i -le $Runs; $i++) {
    Write-Host "Run $i of $Runs..."
    $r = Invoke-OneRun $i $true
    $results += $r
    $r | Export-Csv -Path $Csv -Append -NoTypeInformation -Encoding UTF8
    Write-Host ("  wall {0}s  cpu {1}%  peak {2} MB  {3} MB/s  {4} msgs/s" -f $r.wall_s, $r.cpu_pct, $r.peak_mb, $r.mb_per_s, $r.msgs_per_s)
}

$med = ($results | Sort-Object wall_s)[[int][math]::Floor(($results.Count - 1) / 2)]
Write-Host ""
Write-Host "Median run ($Build, $(Split-Path $InputPcap -Leaf), symbols=$($med.symbols)):"
$med | Format-List wall_s, cpu_s, cpu_pct, peak_mb, mb_per_s, msgs_per_s, pkts_per_s, trd_rows, prl_rows, out_mb

if (-not $KeepOutput) { Remove-Item "$prefix*" -ErrorAction SilentlyContinue }
