# Synapse Docker Setup Script
# Simplified version that just starts the services

Write-Host "========================================"  -ForegroundColor Cyan
Write-Host "Synapse Local Development Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check if Docker is running
Write-Host "[1/3] Checking Docker..." -ForegroundColor Yellow
$dockerRunning = $true
try {
    docker info | Out-Null 2>&1
    if ($LASTEXITCODE -ne 0) {
        $dockerRunning = $false
    }
} catch {
    $dockerRunning = $false
}

if (-not $dockerRunning) {
    Write-Host "X Docker is not running. Please start Docker Desktop first." -ForegroundColor Red
    exit 1
}
Write-Host "OK Docker is running" -ForegroundColor Green

# Build and start services
Write-Host ""
Write-Host "[2/3] Building and starting services..." -ForegroundColor Yellow
Write-Host "  This may take several minutes on first run..." -ForegroundColor Cyan

docker compose -f docker-compose.dev.yml up -d --build

if ($LASTEXITCODE -ne 0) {
    Write-Host "X Failed to start services" -ForegroundColor Red
    Write-Host "  Check logs with: docker compose -f docker-compose.dev.yml logs" -ForegroundColor Yellow
    exit 1
}

Write-Host "OK Services started" -ForegroundColor Green

# Wait a bit for services to initialize
Write-Host ""
Write-Host "[3/3] Waiting for services to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 15

Write-Host "OK Setup complete!" -ForegroundColor Green

# Show status
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "Synapse is ready!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""

# Check if homeserver.yaml exists
if (Test-Path "./data/homeserver.yaml") {
    Write-Host "Configuration found at: ./data/homeserver.yaml" -ForegroundColor Cyan
} else {
    Write-Host "IMPORTANT: You need to generate configuration first!" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Run this command:" -ForegroundColor Cyan
    Write-Host "  docker compose -f docker-compose.dev.yml run --rm synapse generate" -ForegroundColor White
    Write-Host ""
    Write-Host "Then edit ./data/homeserver.yaml and replace the database section with:" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "database:" -ForegroundColor White
    Write-Host "  name: psycopg2" -ForegroundColor White
    Write-Host "  args:" -ForegroundColor White
    Write-Host "    user: synapse_user" -ForegroundColor White
    Write-Host "    password: synapse_password" -ForegroundColor White
    Write-Host "    database: synapse" -ForegroundColor White
    Write-Host "    host: postgres" -ForegroundColor White
    Write-Host "    port: 5432" -ForegroundColor White
    Write-Host "    cp_min: 5" -ForegroundColor White
    Write-Host "    cp_max: 10" -ForegroundColor White
    Write-Host ""
    Write-Host "And add Redis configuration:" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "redis:" -ForegroundColor White
    Write-Host "  enabled: true" -ForegroundColor White
    Write-Host "  host: redis" -ForegroundColor White
    Write-Host "  port: 6379" -ForegroundColor White
    Write-Host ""
    Write-Host "Then restart with:" -ForegroundColor Cyan
    Write-Host "  docker compose -f docker-compose.dev.yml restart synapse" -ForegroundColor White
    Write-Host ""
}

Write-Host "Access points:" -ForegroundColor Cyan
Write-Host "  - Synapse API:  http://localhost:8008" -ForegroundColor White
Write-Host "  - Health check: http://localhost:8008/health" -ForegroundColor White
Write-Host "  - PostgreSQL:   localhost:5432" -ForegroundColor White
Write-Host "  - Redis:        localhost:6379" -ForegroundColor White
Write-Host ""

Write-Host "Useful commands:" -ForegroundColor Cyan
Write-Host "  - View logs:    docker compose -f docker-compose.dev.yml logs -f" -ForegroundColor White
Write-Host "  - Stop:         docker compose -f docker-compose.dev.yml down" -ForegroundColor White
Write-Host "  - Restart:      docker compose -f docker-compose.dev.yml restart" -ForegroundColor White
Write-Host "  - Check status: docker compose -f docker-compose.dev.yml ps" -ForegroundColor White
Write-Host ""

Write-Host "Create a user with:" -ForegroundColor Cyan
Write-Host "  docker compose -f docker-compose.dev.yml exec synapse register_new_matrix_user -c /data/homeserver.yaml http://localhost:8008" -ForegroundColor White
Write-Host ""
