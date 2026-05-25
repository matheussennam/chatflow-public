# Security Guide - Chatflow Backend

## 🔐 Audit Complete - March 4, 2026

### Summary
✅ 7 Critical/High Security Issues Fixed

## CRITICAL Fixes
1. Hardcoded credentials removed (docker-compose.yml)
2. GitHub Secrets for CI (JWT_SECRET_KEY)
3. Secure .env.example with CHANGE_ME placeholders

## HIGH Fixes
4. Pre-commit hooks configured (detect-secrets)
5. Generic error messages (prevent timing attacks)
6. CORS validation enhanced
7. Security headers added (HSTS, X-Frame-Options, CSP)

## Setup
./setup-env.sh
pre-commit install
docker-compose up

## Production
Set DOMAIN, DB_PASSWORD, JWT_SECRET env vars
docker-compose -f docker-compose.prod.yml up -d

See individual files for implementation details.
