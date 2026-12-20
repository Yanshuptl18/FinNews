# Infrastructure

Contains optional local and container definitions for FinNews:

- `docker-compose.yml`: Local PostgreSQL 16 database with the `pgvector` extension preinstalled.
- `Dockerfile.backend`: Production-minded, non-root container image for deploying the FastAPI backend (e.g., on Render Free Web Service).

Start the local database with:

```powershell
docker compose -f infra/docker-compose.yml up -d
```

Stop the local database without deleting data:

```powershell
docker compose -f infra/docker-compose.yml down
```
