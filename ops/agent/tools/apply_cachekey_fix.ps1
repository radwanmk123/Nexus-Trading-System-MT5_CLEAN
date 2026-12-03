$base = '\\100.114.154.50\NexusTrader'
$f = "$base\services\nexus_data\main.py"
try { Copy-Item $f "$f.cachekey-bk" -Force; "backup ok" } catch { "backup FAILED" }

$lines = [System.IO.File]::ReadAllLines($f)
$out = New-Object System.Collections.Generic.List[string]

$helper = @(
    'def _logical_symbol(symbol: str) -> str:',
    '    """Map a broker symbol (e.g. XAUUSDs) back to the logical stream symbol.',
    '',
    '    Cache/stream keys use the logical name from STREAM_SYMBOLS (alias KEY),',
    '    while API endpoints uppercase URL symbols; an alias VALUE (XAUUSDs)',
    '    uppercased (XAUUSDS) must map back to its KEY (XAUUSD) or cache reads',
    '    always miss.',
    '    """',
    '    try:',
    '        from .mt5_connector import parse_mt5_symbol_aliases',
    '        aliases = parse_mt5_symbol_aliases()',
    '    except Exception:',
    '        return symbol',
    '    if symbol in aliases:',
    '        return symbol',
    '    for k, v in aliases.items():',
    '        if v.upper() == symbol:',
    '            return k',
    '    return symbol',
    '',
    ''
)

$i = 0
while ($i -lt $lines.Count) {
    $line = $lines[$i]

    # insert helper before _synthetic_tick
    if ($line -match '^def _synthetic_tick\(symbol: str\) -> Tick:\s*$') {
        foreach ($h in $helper) { $out.Add($h) }
        $out.Add($line)
        $i++
        continue
    }

    # get_ticks: fix cache key
    if ($line -match '^\s*"""Return the most recent ticks for \*symbol\*\."""\s*$') {
        $out.Add($line)
        $out.Add('    symbol = _logical_symbol(symbol.upper().replace("/", ""))')
        $i++
        # skip the original uppercasing line if it follows
        if ($i -lt $lines.Count -and $lines[$i] -match '^\s*symbol = symbol\.upper\(\)\.replace\("/", ""\)\s*$') { $i++ }
        continue
    }

    # get_order_flow: fix cache key
    if ($line -match '^\s*"""Estimate bid/ask pressure from recent M1 candle direction and volume\."""\s*$') {
        $out.Add($line)
        $out.Add('    symbol = _logical_symbol(symbol.upper().replace("/", ""))')
        $i++
        if ($i -lt $lines.Count -and $lines[$i] -match '^\s*symbol = symbol\.upper\(\)\.replace\("/", ""\)\s*$') { $i++ }
        continue
    }

    $out.Add($line)
    $i++
}

[System.IO.File]::WriteAllLines($f, $out)
"main.py patched"

# verify
$chk = [System.IO.File]::ReadAllLines($f)
$hits = 0
foreach ($c in $chk) { if ($c -match '_logical_symbol') { $hits++; $c } }
"logical_symbol occurrences: $hits"
