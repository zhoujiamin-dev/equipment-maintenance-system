param([string]$Maven = 'mvn', [switch]$Offline)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (!(Test-Path .env)) {
    $lines = Get-Content .env.example | ForEach-Object {
        if ($_ -match '^(DB_PASSWORD|DB_ROOT_PASSWORD|PGVECTOR_PASSWORD|JWT_SECRET|AGENT_SECRET)=$') {
            $_ + [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
        } else { $_ }
    }
    [IO.File]::WriteAllLines((Join-Path $PWD '.env'), [string[]]$lines, [Text.UTF8Encoding]::new($false))
}
docker compose config --quiet
if ($LASTEXITCODE) { throw 'Invalid Compose settings' }
$buildArgs = @('-f','backend/equipment-server/pom.xml','package')
if ($Offline) { $buildArgs += '-o' }
& $Maven @buildArgs
if ($LASTEXITCODE) { throw 'Java build failed' }
# First boot initializes all tables. Existing V2 demo volumes skip initdb scripts.
docker compose up -d --wait mysql
if ($LASTEXITCODE) { throw 'Demo database unavailable' }
docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_PASSWORD mysql --default-character-set=utf8mb4 -u equipment equipment_db < /docker-entrypoint-initdb.d/04.sql'
if ($LASTEXITCODE) { throw 'V2.5 additive migration failed' }
docker compose up -d --build --wait
if ($LASTEXITCODE) { throw 'Check docker compose ps and logs' }
Write-Host 'http://localhost:5173'
