Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.ProcessId -in 1848,1200 } |
  Select-Object ProcessId, ParentProcessId, CreationDate, CommandLine | Format-List
