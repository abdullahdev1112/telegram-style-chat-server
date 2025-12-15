# Quick Start for Synapse
# This script will generate the initial configuration

Write-Host "Generating Synapse configuration..." -ForegroundColor Cyan
Write-Host ""

# Make sure data directory exists
if (-not (Test-Path "./data")) {
    New-Item -ItemType Directory -Path "./data" | Out-Null
    Write-Host "Created ./data directory" -ForegroundColor Green
}

# Generate configuration using the Synapse Docker image
Write-Host "Generating configuration with server name 'localhost'..." -ForegroundColor Yellow
Write-Host ""

docker run -it --rm `
    -v "${PWD}/data:/data" `
    -e SYNAPSE_SERVER_NAME=localhost `
    -e SYNAPSE_REPORT_STATS=no `
    matrixdotorg/synapse:v1.138.0 `
    generate

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Configuration generation failed!" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Configuration generated successfully!" -ForegroundColor Green
Write-Host ""

# Now configure the database
Write-Host "Configuring PostgreSQL database..." -ForegroundColor Yellow

$configFile = "./data/homeserver.yaml"
$config = Get-Content $configFile -Raw

# Replace SQLite with PostgreSQL
$config = $config -replace "(?ms)database:.*?(?=#)", @"
database:
  name: psycopg2
  args:
    user: synapse_user
    password: synapse_password
    database: synapse
    host: postgres
    port: 5432
    cp_min: 5
    cp_max: 10

#"@

# Add Redis configuration at the end
$config = $config + @"


# Redis configuration for caching and stories
redis:
  enabled: true
  host: redis
  port: 6379
"@

# Save the updated config
Set-Content $configFile $config

Write-Host "  PostgreSQL configured" -ForegroundColor Green
Write-Host "  Redis configured" -ForegroundColor Green
Write-Host ""

Write-Host "Configuration complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Now start Synapse with:" -ForegroundColor Cyan
Write-Host "  docker compose -f docker-compose.dev.yml up -d" -ForegroundColor White
Write-Host ""
