# Packs everything the SmartFit server needs into ONE file to upload (run on your PC):
#   powershell -ExecutionPolicy Bypass -File D:\Smart-Fit\deploy\aws-ec2\make_package.ps1
# -> D:\Smart-Fit\deploy-out\smartfit-backend.tar.gz
#
# It contains the backend code WITH its model files (git leaves these out: pose models, hairstyle
# reference photos, learned rankers), docker-compose.yml and this deploy folder. It never contains:
# .env or any secret, the Python virtual environments, datasets (backend/data), tests or caches.
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$out = Join-Path $repo 'deploy-out'
New-Item -ItemType Directory -Force $out | Out-Null
$archive = Join-Path $out 'smartfit-backend.tar.gz'
if (Test-Path $archive) { Remove-Item $archive }

Push-Location $repo
try {
  # Windows' built-in tar (bsdtar)
  tar -czf $archive `
    --exclude='backend/.venv*' --exclude='backend/venv' --exclude='backend/data' --exclude='backend/tests' `
    --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' --exclude='.ruff_cache' `
    --exclude='backend/.env' --exclude='backend/.env.*' --exclude='*.zip' --exclude='*.npz' `
    --exclude='backend/services/tryon/lora/checkpoints' `
    backend docker-compose.yml deploy/aws-ec2
} finally { Pop-Location }

# a last check: no secrets inside
$names = tar -tzf $archive
$bad = $names | Where-Object { $_ -match '(^|/)\.env($|\.)' -or $_ -match 'Client\.txt|New Text Document' }
if ($bad) { Remove-Item $archive; throw "Stopped: the package would contain secrets: $($bad -join ', ')" }

"{0} files, {1:N0} MB -> {2}" -f $names.Count, ((Get-Item $archive).Length / 1MB), $archive
