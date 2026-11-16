<#
.SYNOPSIS
  Check that two IEX parser outputs are byte-identical.

.DESCRIPTION
  Compares <A>_trd.csv / <A>_prl.csv with <B>_trd.csv / <B>_prl.csv. For each pair it prints
  the SHA-256, size and line count, and on a mismatch the first differing line number and both
  lines. Exits 0 if everything matches and 1 otherwise, so it can be used in loops and scripts.

  The <prefix>.txt index files list the output file names, so they only match when both runs
  used the same prefix string. Use -IncludeIndex to compare them too.

.EXAMPLE
  .\compare_outputs.ps1 -A C:\tmp\base\out_all -B C:\tmp\mt\out_all
#>
param(
    [Parameter(Mandatory)] [string] $A,
    [Parameter(Mandatory)] [string] $B,
    [switch] $IncludeIndex,
    [switch] $Quiet
)

$ErrorActionPreference = "Stop"

function Get-FirstDiff([string] $pa, [string] $pb) {
    # Streams both files line by line, so it works on multi-GB CSVs
    $ra = [System.IO.StreamReader]::new($pa); $rb = [System.IO.StreamReader]::new($pb)
    try {
        $n = 0
        while ($true) {
            $la = $ra.ReadLine(); $lb = $rb.ReadLine(); $n++
            if ($null -eq $la -and $null -eq $lb) { return $null }
            if ($la -cne $lb) { return [pscustomobject]@{ Line = $n; A = $la; B = $lb } }
        }
    } finally { $ra.Dispose(); $rb.Dispose() }
}

function Count-Lines([string] $p) {
    $n = 0L; $buf = New-Object byte[] (1 -shl 22)
    $fs = [System.IO.File]::OpenRead($p)
    try { while (($r = $fs.Read($buf, 0, $buf.Length)) -gt 0) { for ($i = 0; $i -lt $r; $i++) { if ($buf[$i] -eq 10) { $n++ } } } }
    finally { $fs.Dispose() }
    return $n
}

$suffixes = @("_trd.csv", "_prl.csv")
if ($IncludeIndex) { $suffixes += ".txt" }

$allOk = $true
foreach ($s in $suffixes) {
    $pa = "$A$s"; $pb = "$B$s"
    if (-not (Test-Path $pa) -or -not (Test-Path $pb)) {
        Write-Host "MISSING  $s  (A exists: $(Test-Path $pa), B exists: $(Test-Path $pb))" -ForegroundColor Red
        $allOk = $false; continue
    }
    $ha = (Get-FileHash $pa -Algorithm SHA256).Hash
    $hb = (Get-FileHash $pb -Algorithm SHA256).Hash
    $sa = (Get-Item $pa).Length; $sb = (Get-Item $pb).Length
    if ($ha -eq $hb) {
        if (-not $Quiet) { Write-Host ("SAME     {0,-9} {1} bytes  sha256 {2}" -f $s, $sa, $ha.Substring(0, 16)) -ForegroundColor Green }
    } else {
        $allOk = $false
        Write-Host ("DIFF     {0,-9} A: {1} bytes, {2} lines   B: {3} bytes, {4} lines" -f $s, $sa, (Count-Lines $pa), $sb, (Count-Lines $pb)) -ForegroundColor Red
        $d = Get-FirstDiff $pa $pb
        if ($d) { Write-Host "         first difference at line $($d.Line):`n         A: $($d.A)`n         B: $($d.B)" }
    }
}

if ($allOk) { if (-not $Quiet) { Write-Host "All outputs identical." -ForegroundColor Green }; exit 0 }
else { exit 1 }
