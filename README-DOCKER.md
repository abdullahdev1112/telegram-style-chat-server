# Synapse Local Docker Setup

This folder contains everything you need to run Synapse locally with Docker, including PostgreSQL and Redis.

## Quick Start

### Prerequisites

- Docker Desktop installed and running
- PowerShell (Windows) or Bash (Linux/Mac)

### Setup Steps

1. **Run the setup script:**

```powershell
# Windows PowerShell
.\setup.ps1
```

This will:
- ✅ Generate Synapse configuration
- ✅ Configure PostgreSQL database
- ✅ Configure Redis cache
- ✅ Start all services
- ✅ Wait for everything to be ready

2. **Create your first user:**

```powershell
docker compose -f docker-compose.dev.yml exec synapse register_new_matrix_user -c /data/homeserver.yaml http://localhost:8008
```

Follow the prompts to create an admin user.

3. **Access Synapse:**

- Client API: http://localhost:8008
- Health check: http://localhost:8008/health

## What's Running?

| Service | Port | Purpose |
|---------|------|---------|
| Synapse | 8008 | Matrix homeserver (Client API) |
| Synapse | 8448 | Federation API |
| PostgreSQL | 5432 | Database |
| Redis | 6379 | Cache & Stories |

## Useful Commands

### View logs
```powershell
# All services
docker compose -f docker-compose.dev.yml logs -f

# Just Synapse
docker compose -f docker-compose.dev.yml logs -f synapse

# Just database
docker compose -f docker-compose.dev.yml logs -f postgres
```

### Stop services
```powershell
docker compose -f docker-compose.dev.yml down
```

### Restart services
```powershell
docker compose -f docker-compose.dev.yml restart
```

### Access Synapse shell
```powershell
docker compose -f docker-compose.dev.yml exec synapse /bin/bash
```

### Access PostgreSQL
```powershell
docker compose -f docker-compose.dev.yml exec postgres psql -U synapse_user -d synapse
```

### Access Redis CLI
```powershell
docker compose -f docker-compose.dev.yml exec redis redis-cli
```

## Database Info

If you need to connect to the database directly:

- **Host:** localhost
- **Port:** 5432
- **Database:** synapse
- **User:** synapse_user
- **Password:** synapse_password

## Redis Info

- **Host:** localhost
- **Port:** 6379
- **No password** (for local dev only)

## Troubleshooting

### Services won't start

Check Docker logs:
```powershell
docker compose -f docker-compose.dev.yml logs
```

### Port already in use

If ports 8008, 5432, or 6379 are already in use, you can either:
1. Stop the conflicting service
2. Edit `docker-compose.dev.yml` to use different ports

### Reset everything

To completely reset (will delete all data):
```powershell
docker compose -f docker-compose.dev.yml down -v
Remove-Item -Recurse -Force ./data
.\setup.ps1
```

## File Structure

```
synapse/
├── docker-compose.dev.yml    # Docker Compose configuration
├── setup.ps1                 # Automated setup script
├── README-DOCKER.md          # This file
├── data/                     # Synapse configuration (auto-generated)
│   └── homeserver.yaml
├── media_store/              # Uploaded media files
└── logs/                     # Log files
```

## Next Steps

1. ✅ Setup complete - Services are running
2. ✅ Create user - Use the command above
3. 📱 Connect a client - Element, FluffyChat, etc.
4. 🚀 Start coding - Implement the stories feature!

For implementing stories, refer to:
- `story_implementation_plan.md` - Full implementation plan
- `background_cleanup_explained.md` - Cleanup mechanism details

## Important Notes

⚠️ **This is for local development only!**
- Default passwords are used (not secure)
- No HTTPS/TLS configured
- Redis has no authentication
- Not suitable for production

🎯 **Ready for story implementation!**
- PostgreSQL is configured and running
- Redis is ready for stories metadata
- Media storage is set up
- Background cleanup will work with `looping_call`
