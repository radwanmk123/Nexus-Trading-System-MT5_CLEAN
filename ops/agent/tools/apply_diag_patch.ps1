$base = '\\100.114.154.50\NexusTrader'

# ---------- PATCH 1+2: mt5_connector.py stream_ticks instrumentation ----------
$f1 = "$base\services\nexus_data\mt5_connector.py"
try { Copy-Item $f1 "$f1.diag-bk" -Force; "backup1 ok" } catch { "backup1 FAILED: $($_.Exception.Message)" }
$lines = [System.IO.File]::ReadAllLines($f1)
$out = New-Object System.Collections.Generic.List[string]
$i = 0
while ($i -lt $lines.Count) {
    $line = $lines[$i]
    if ($line -match '^\s*last_times: dict\[str, int\] = \{\}\s*$') {
        $out.Add($line)
        $out.Add('        _polls = 0  # diag: poll counter for tick_poll heartbeat')
        $i++
        continue
    }
    if ($line -match '^\s*consecutive_errors = 0\s*$' -and $i + 1 -lt $lines.Count -and $lines[$i + 1] -match '^\s*got_data = True\s*$') {
        $out.Add($line)
        $out.Add($lines[$i + 1])
        $out.Add('                    _polls += 1')
        $out.Add('                    if _polls == 1 or _polls % 120 == 0:')
        $out.Add('                        await log.ainfo(')
        $out.Add('                            "mt5.tick_poll",')
        $out.Add('                            symbol=symbol, bid=tick.bid, ask=tick.ask,')
        $out.Add('                            ts=str(tick.timestamp), n=_polls,')
        $out.Add('                        )')
        $i += 2
        continue
    }
    if ($line -match '^\s*return parse_mt5_symbol_aliases\(\)\.get\(s, s\)\s*$') {
        $out.Add('        aliases = parse_mt5_symbol_aliases()')
        $out.Add('        if s in aliases:')
        $out.Add('            return aliases[s]')
        $out.Add('        # case-insensitive fallback: "XAUUSDS" (uppercased by a caller)')
        $out.Add('        # must still resolve to the broker symbol "XAUUSDs".')
        $out.Add('        for k, v in aliases.items():')
        $out.Add('            if v.upper() == s:')
        $out.Add('                return v')
        $out.Add('        return s')
        $i++
        continue
    }
    $out.Add($line)
    $i++
}
[System.IO.File]::WriteAllLines($f1, $out)
"connector patched"

# ---------- PATCH 3: main.py _on_tick instrumentation ----------
$f2 = "$base\services\nexus_data\main.py"
try { Copy-Item $f2 "$f2.diag-bk" -Force; "backup2 ok" } catch { "backup2 FAILED: $($_.Exception.Message)" }
$lines2 = [System.IO.File]::ReadAllLines($f2)
$out2 = New-Object System.Collections.Generic.List[string]
$j = 0
while ($j -lt $lines2.Count) {
    $line = $lines2[$j]
    if ($line -match '^async def _on_tick\(tick: Tick\) -> None:\s*$') {
        $out2.Add('_TICK_INGEST_N = 0  # diag: ingest counter')
        $out2.Add('')
        $out2.Add($line)
    } elseif ($line -match '^\s*"""Fan-out every incoming tick to cache, DuckDB, and Redis Stream\."""\s*$') {
        $out2.Add($line)
        $out2.Add('    global _TICK_INGEST_N')
        $out2.Add('    _TICK_INGEST_N += 1')
        $out2.Add('    if _TICK_INGEST_N == 1 or _TICK_INGEST_N % 100 == 0:')
        $out2.Add('        await log.ainfo("tick.ingest", symbol=tick.symbol, bid=tick.bid, n=_TICK_INGEST_N)')
    } else {
        $out2.Add($line)
    }
    $j++
}
[System.IO.File]::WriteAllLines($f2, $out2)
"main patched"

"=== verify connector: resolve_symbol + stream_ticks ==="
$chk = [System.IO.File]::ReadAllLines($f1)
$si = -1
for ($k = 0; $k -lt $chk.Count; $k++) { if ($chk[$k] -match 'def resolve_symbol') { $si = $k } }
$chk[$si..($si+10)]
"---"
$ti = -1
for ($k = 0; $k -lt $chk.Count; $k++) { if ($chk[$k] -match '_polls = 0') { $ti = $k; break } }
$chk[$ti..($ti+2)]
