# Restart the local app on port 8501 (QA screenshots need fresh modules).
$p = Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
if ($p) { Stop-Process -Id $p -Force -Confirm:$false }
Start-Process -WindowStyle Hidden -FilePath python -ArgumentList @(
    "-m", "streamlit", "run", "streamlit_app.py", "--server.port", "8501",
    "--server.headless", "true", "--server.fileWatcherType", "none"
)
for ($i = 0; $i -lt 30; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8501/_stcore/health -TimeoutSec 2
        if ($r.Content -eq "ok") { "ready"; break }
    } catch { Start-Sleep -Milliseconds 700 }
}
