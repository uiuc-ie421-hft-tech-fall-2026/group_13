<#
.SYNOPSIS
  Measure how fast a file can simply be read sequentially (no parsing).

.DESCRIPTION
  This is the I/O ceiling for the parser: it can never read a pcap faster than this.
  Compare the parser's MB/s against this number to judge CPU-bound vs I/O-bound.
  Run it once to warm the OS file cache, then again for the warm-cache figure
  (the parser baseline is also measured warm).

.EXAMPLE
  .\measure_disk_read.ps1 -Path C:\data\slice_1gb.pcap -Runs 3
#>
param(
    [Parameter(Mandatory)] [string] $Path,
    [int] $Runs = 3,
    [int] $BufferMB = 8
)
$Path = (Resolve-Path $Path).Path
$buf = New-Object byte[] ($BufferMB * 1MB)
for ($i = 1; $i -le $Runs; $i++) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $fs = [System.IO.FileStream]::new($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read, 1MB)
    $total = 0L
    while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) { $total += $n }
    $fs.Close(); $sw.Stop()
    "{0}: run {1}: {2:N0} bytes in {3:N3}s = {4:N1} MB/s" -f (Split-Path $Path -Leaf), $i, $total, $sw.Elapsed.TotalSeconds, ($total / 1e6 / $sw.Elapsed.TotalSeconds)
}
