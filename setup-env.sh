#!/bin/bash
# Setup script for secure environment variables
set -e
echo "🔒 Setting up secure environment variables..."
if [ ! -f .env ]; then
    cp  .env.example .env
    echo "✓ .env created"
else
    echo ".env already exists"
fi
