$urls = @(
    'http://100.114.154.50:9001/api/data/ticks/XAUUSDs?count=5&source=cache',
    'http://100.114.154.50:9001/api/data/ticks/XAUUSDs?count=5&source=db',
    'http://100.114.154.50:9001/api/data/ticks/XAUUSD?count=5&source=db'
)
foreach ($u in $urls) {
    "=== $u"
    try {
        $r = Invoke-WebRequest -Uri $u -TimeoutSec 15 -UseBasicParsing
        $r.Content.Substring(0, [Math]::Min(500, $r.Content.Length))
    } catch {
        "ERR: $($_.Exception.Message)"
        if ($_.Exception.Response) {
            $sr = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
            $sr.ReadToEnd()
        }
    }
}
