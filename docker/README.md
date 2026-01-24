# Docker Sandbox Environment

This directory contains the Docker image definition for the cowork sandbox environment.

## Building the Image

```bash
# From the project root
docker build -f docker/Dockerfile.sandbox -t cowork-sandbox:latest .
```

## Security Features

- **Non-root user**: All commands run as the `sandbox` user (UID 1000)
- **Minimal base**: Based on python:3.10-slim to reduce attack surface
- **Pre-installed tools**: Git, Node.js, Python development tools
- **No sensitive data**: No credentials or secrets baked into the image

## Pre-installed Tools

- **Version Control**: git
- **Languages**: Python 3.10, Node.js/npm
- **Python Tools**: pytest, black, flake8, mypy, ipython
- **Build Tools**: gcc, g++, make, cmake
- **Utilities**: curl, wget, jq, tree, nano, vim

## Usage

The image is automatically pulled/built by the sandbox executor when needed.

### Manual Testing

```bash
# Run interactively
docker run -it --rm \
  -v "$(pwd):/workspace" \
  -u sandbox \
  --memory="1g" \
  --cpus="0.5" \
  --network=none \
  cowork-sandbox:latest \
  /bin/bash

# Execute a command
docker run --rm \
  -v "$(pwd):/workspace" \
  -u sandbox \
  --memory="1g" \
  --cpus="0.5" \
  cowork-sandbox:latest \
  bash -c "python --version"
```

## Security Configuration

When used by the sandbox executor:

- Memory limit: 512MB - 2GB (configurable)
- CPU quota: 30-100% of one core
- Network: Disabled by default (can be enabled with `bridge` mode)
- Capabilities: All dropped (`cap_drop=ALL`)
- Security options: `no-new-privileges`, `seccomp=default`
- Read-only root filesystem: Optional (strict mode)
- Tmpfs: `/tmp` with 100MB limit (when read-only root)

## Updating the Image

After modifying the Dockerfile:

```bash
# Rebuild
docker build -f docker/Dockerfile.sandbox -t cowork-sandbox:latest .

# Push to registry (if using)
docker tag cowork-sandbox:latest your-registry/cowork-sandbox:latest
docker push your-registry/cowork-sandbox:latest
```
