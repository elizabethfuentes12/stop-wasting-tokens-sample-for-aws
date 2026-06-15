#!/bin/bash
# Build deployment package for AgentCore Runtime (ARM64 / Python 3.11)

set -e

cd "$(dirname "$0")/agent_files"

echo "Cleaning previous build..."
rm -rf deployment_package deployment_package.zip

echo "Installing dependencies for ARM64..."
uv pip install \
  --python-platform aarch64-manylinux2014 \
  --python-version 3.11 \
  --target=deployment_package \
  --only-binary=:all: \
  -r requirements.txt

echo "Creating zip from dependencies..."
cd deployment_package
zip -r ../deployment_package.zip . -x "*.pyc" "__pycache__/*"

echo "Adding application source files..."
cd ..
zip deployment_package.zip travel_agent.py hooks.py requirements.txt

echo "Done: agent_files/deployment_package.zip ($(du -h deployment_package.zip | cut -f1))"
