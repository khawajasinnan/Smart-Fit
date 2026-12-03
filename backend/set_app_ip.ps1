# Point the phone app at this PC's CURRENT Wi-Fi address (24 Nov 2026: the IP changes with every
# network). Finds the IPv4 of the adapter that has internet (a default gateway) and writes
#   "API_BASE_URL": "http://<that IP>:8000/api/v1"
# into frontend/env/dev.json. Then rebuild the app (flutter run) so it uses the new address.
# Run it with set_app_ip.bat (Windows blocks .ps1 files by default).
$ErrorActionPreference = 'Stop'
$devJson = Join-Path $PSScriptRoot '..\frontend\env\dev.json'
if (-not (Test-Path $devJson)) { throw "Missing $devJson" }

# With a fixed web address (NGROK_DOMAIN in the repo-root .env), the app uses that on every network.
$envFile = Join-Path $PSScriptRoot '..\.env'
$domain = $null
if (Test-Path $envFile) {
  $server = $null
  foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*NGROK_DOMAIN\s*=\s*(.+?)\s*$') { $domain = $Matches[1].Trim('"', "'") }
    # 29 Nov 2026: the AWS server (deploy/aws-ec2/README.md) comes first when it is set
    if ($line -match '^\s*SMARTFIT_SERVER_DOMAIN\s*=\s*(.+?)\s*$') { $server = $Matches[1].Trim('"', "'") }
  }
  if ($server) { $domain = $server }
}
if ($domain) {
  $text = [IO.File]::ReadAllText($devJson)
  $new = [regex]::Replace($text, '"API_BASE_URL"\s*:\s*"[^"]*"', "`"API_BASE_URL`": `"https://${domain}/api/v1`"")
  [IO.File]::WriteAllText($devJson, $new, (New-Object Text.UTF8Encoding $false))
  "The app will use the fixed address: https://${domain}/api/v1 (works on any network, also mobile data)"
  "Next: run the app again (flutter run ...). You never need to run this again."
  return
}

$ip = Get-NetIPConfiguration |
  Where-Object { $_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up' } |
  ForEach-Object { $_.IPv4Address.IPAddress } |
  Where-Object { $_ -notlike '169.254.*' } |
  Select-Object -First 1
if (-not $ip) { throw "No network found. Connect to Wi-Fi first." }

$text = [IO.File]::ReadAllText($devJson)
$new = [regex]::Replace($text, '"API_BASE_URL"\s*:\s*"[^"]*"', "`"API_BASE_URL`": `"http://${ip}:8000/api/v1`"")
[IO.File]::WriteAllText($devJson, $new, (New-Object Text.UTF8Encoding $false))
"This PC is now $ip"
"The app will use: http://${ip}:8000/api/v1"
"Next: run the app again (flutter run ...), with the phone on the same Wi-Fi as this PC."
