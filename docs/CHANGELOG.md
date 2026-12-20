# Changelog

All notable changes to FinNews are documented in this file.

## [0.1.0] - 2026-12-20 — Phase 1 Foundation

### Added
- Created independent FinNews project structure (`backend/`, `frontend/`, `docs/`, `infra/`, `tests/`, `.github/workflows/`).
- Verified zero-cost cloud deployment options (Neon Postgres + `pgvector`, Render Free Web Service, Vercel Hobby, GitHub Actions public cron, Google Gemini API free tier, Groq free tier).
- Added engineering documentation: `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_DOCUMENTATION.md`, `DEVELOPMENT_PLAN.md`, `TESTING_STRATEGY.md`, `DEPLOYMENT_GUIDE.md`, and `CHANGELOG.md`.
- Implemented FastAPI backend foundation with typed settings, structured logging, global exception handling, CORS configuration, and in-memory IP rate limiting.
- Implemented health endpoints (`/`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health`).
- Configured SQLAlchemy 2.0 engine/session factory and Alembic migration environment (no business tables yet).
- Implemented React + Vite + TypeScript + Tailwind CSS responsive application shell with full navigation and clearly marked planned module views (no login screen, no fake data).
- Added local Docker Compose configuration for PostgreSQL 16 + `pgvector` and backend Dockerfile.
- Added GitHub Actions CI workflow, Pytest unit/integration tests, and Vitest smoke test.
