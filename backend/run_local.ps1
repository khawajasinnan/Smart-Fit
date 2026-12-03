# Start the whole SmartFit backend locally, without Docker (Windows PowerShell).
#
#   cd backend
#   .\run_local.bat            # all services, each in its own window
#   .\run_local.bat -Stop      # stop them again
#
# Use the .bat: Windows blocks .ps1 files by default ("running scripts is
# disabled on this system"). The .bat runs this script with -ExecutionPolicy
# Bypass for that one run and changes nothing on the PC.
#
# Uses backend\.venv-cpu and the repo-root .env. Each service runs on its own
# port; the gateway (http://localhost:8000) is the only one the app and the
# admin panel talk to. API docs: http://localhost:8000/docs
param([switch]$Stop)

$ErrorActionPreference = 'Stop'
$backend = $PSScriptRoot
$python = Join-Path $backend '.venv-cpu\Scripts\python.exe'

# module -> port (same ports as docker-compose.yml)
$services = [ordered]@{
  'gateway.main:app'                    = 8000
  'services.cv_analysis.main:app'       = 8001
  'services.recommendation.main:app'    = 8002
  'services.scraper.main:app'           = 8003
  'services.chat_orchestrator.main:app' = 8004
  'services.tryon.main:app'             = 8005
  'services.hairstyle.main:app'         = 8006
  'services.scoring.main:app'           = 8007
}

if ($Stop) {
  # first the windows that restart a crashed service (23 Nov 2026), then the services themselves
  Get-CimInstance Win32_Process -Filter "Name = 'cmd.exe'" |
    Where-Object { $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match '--port 800[0-7]' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
  Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match '--port 800[0-7]' } |
    ForEach-Object {
      # the venv launcher and its child Python both match; one may already be gone
      Stop-Process -Id $_.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue
    }
  # the fixed web address (ngrok), and its restart window
  Get-CimInstance Win32_Process -Filter "Name = 'cmd.exe'" |
    Where-Object { $_.CommandLine -match 'SmartFit tunnel' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
  Get-Process ngrok -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  "SmartFit backend stopped."
  return
}

if (-not (Test-Path $python)) { throw "Missing $python. Create the venv first (see README)." }

# Inside Docker the services find each other by name; here they are all on this PC.
# 127.0.0.1, not "localhost": on Windows "localhost" tries IPv6 first and Python
# waits ~2 s for that to fail on every call between services.
$env:CV_ANALYSIS_URL       = 'http://127.0.0.1:8001'
$env:RECOMMENDATION_URL    = 'http://127.0.0.1:8002'
$env:SCRAPER_URL           = 'http://127.0.0.1:8003'
$env:CHAT_ORCHESTRATOR_URL = 'http://127.0.0.1:8004'
$env:TRYON_URL             = 'http://127.0.0.1:8005'
$env:HAIRSTYLE_URL         = 'http://127.0.0.1:8006'
$env:SCORING_URL           = 'http://127.0.0.1:8007'

foreach ($module in $services.Keys) {
  $port = $services[$module]
  # each service in its own minimised window that starts it again if it ever stops (23 Nov 2026: the
  # hairstyle service crashed when the disk failed to read, and the app got "502 Bad Gateway" until
  # someone restarted the backend by hand)
  $loop = "title SmartFit $port & for /l %i in () do (`"$python`" -m uvicorn $module --host 0.0.0.0 --port $port & echo restarting in 3 s & timeout /t 3 /nobreak >nul)"
  Start-Process -FilePath 'cmd.exe' -WorkingDirectory $backend -WindowStyle Minimized -ArgumentList '/c', $loop
  "started $module on http://localhost:$port"
}

# One fixed web address for the gateway, whatever network this PC is on (24 Nov 2026: the Wi-Fi IP
# changes with every network). ngrok's free static domain, from the repo-root .env:
#   NGROK_AUTHTOKEN=...            (ngrok dashboard -> Your Authtoken)
#   NGROK_DOMAIN=xxxx.ngrok-free.app   (ngrok dashboard -> Domains)
# and ngrok.exe in D:\Smart-Fit\tools\ngrok\. Only the gateway (port 8000) is reachable through it,
# and it keeps its own login checks and rate limits. Without these, the backend runs on Wi-Fi only.
$ngrok = Join-Path $backend '..\tools\ngrok\ngrok.exe'
$envFile = Join-Path $backend '..\.env'
$cfg = @{}
if (Test-Path $envFile) {
  foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*(NGROK_AUTHTOKEN|NGROK_DOMAIN)\s*=\s*(.+?)\s*$') { $cfg[$Matches[1]] = $Matches[2].Trim('"', "'") }
  }
}
if ((Test-Path $ngrok) -and $cfg.NGROK_AUTHTOKEN -and $cfg.NGROK_DOMAIN) {
  $env:NGROK_AUTHTOKEN = $cfg.NGROK_AUTHTOKEN  # passed to ngrok only, never printed
  $ngrokCfg = Join-Path $backend '..\tools\ngrok\ngrok.yml'  # ngrok's own settings stay on D:
  if (-not (Test-Path $ngrokCfg)) { Set-Content -Path $ngrokCfg -Value 'version: "3"' -Encoding ascii }
  # 127.0.0.1, not "8000" alone: ngrok then tried localhost over IPv6 ([::1]), where the gateway
  # does not listen ("failed to open private leg ... refused", 1 Dec 2026)
  $tunnel = "title SmartFit tunnel & for /l %i in () do (`"$ngrok`" http --url=$($cfg.NGROK_DOMAIN) 127.0.0.1:8000 --config `"$ngrokCfg`" --log=stdout --log-level=warn & echo tunnel stopped, restarting in 5 s & timeout /t 5 /nobreak >nul)"
  Start-Process -FilePath 'cmd.exe' -WorkingDirectory $backend -WindowStyle Minimized -ArgumentList '/c', $tunnel
  "fixed address: https://$($cfg.NGROK_DOMAIN)  (the app uses https://$($cfg.NGROK_DOMAIN)/api/v1)"
} else {
  "fixed address: off (add NGROK_AUTHTOKEN and NGROK_DOMAIN to .env and ngrok.exe to tools\ngrok to turn it on)"
}
"Recommendations need ~1 minute to load FashionCLIP on first start. Stop everything with: .\run_local.bat -Stop"
