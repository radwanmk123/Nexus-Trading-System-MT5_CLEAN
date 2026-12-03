Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'run_backtest' } |
  Select-Object ProcessId, CommandLine | Format-List
