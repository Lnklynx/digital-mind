# Deployment Scripts and Configuration

This directory contains deployment configurations for production environments.

## Contents

- `systemd/` - Systemd service files
- `docker/` - Docker compose and configurations
- `nginx/` - Nginx reverse proxy configs (if needed)
- `monitoring/` - Monitoring and alerting configs

## Quick Deployment

### 1. Install Service

```bash
# Copy files to production location
sudo mkdir -p /opt/cowork
sudo cp -r /path/to/project/* /opt/cowork/
sudo chown -R cowork:cowork /opt/cowork

# Install systemd service
sudo cp deployment/systemd/cowork-sandbox.service /etc/systemd/system/
sudo systemctl daemon-reload

# Create required directories
sudo mkdir -p /var/lib/cowork/workspaces
sudo mkdir -p /var/log/cowork
sudo chown -R cowork:cowork /var/lib/cowork
sudo chown -R cowork:cowork /var/log/cowork
```

### 2. Build Docker Image

```bash
cd /opt/cowork
docker build -f docker/Dockerfile.sandbox -t cowork-sandbox:latest .
```

### 3. Start Service

```bash
sudo systemctl start cowork-sandbox
sudo systemctl status cowork-sandbox
sudo systemctl enable cowork-sandbox
```

### 4. Check Logs

```bash
# Systemd journal
sudo journalctl -u cowork-sandbox -f

# Or file logs if configured
tail -f /var/log/cowork/sandbox.log
```

## User Setup

Create dedicated user for service:

```bash
sudo useradd -r -s /bin/bash -d /opt/cowork -m cowork
sudo usermod -aG docker cowork
```

## Security Checklist

- [ ] Service runs as non-root user
- [ ] Docker socket permissions correct
- [ ] Workspace directories isolated
- [ ] Resource limits configured
- [ ] Firewall rules applied
- [ ] Audit logging enabled
- [ ] TLS certificates installed (if HTTP API)
- [ ] Secrets management configured

## Monitoring

### Health Check

```bash
# Check service status
systemctl status cowork-sandbox

# Check Docker containers
docker ps -a --filter ancestor=cowork-sandbox

# Check resource usage
docker stats
```

### Metrics

Access metrics via service stats:

```bash
# Using CLI (when implemented)
python3 /opt/cowork/src/security/sandbox_cli.py stats

# Or via API (when implemented)
curl http://localhost:8080/stats
```

## Troubleshooting

### Service won't start

```bash
# Check Docker
sudo systemctl status docker
docker info

# Check permissions
ls -la /var/lib/cowork
ls -la /var/log/cowork

# Check logs
sudo journalctl -u cowork-sandbox -n 100
```

### High resource usage

```bash
# Check system resources
top
free -h
df -h

# Check Docker stats
docker stats

# Adjust limits in config
vim /opt/cowork/config/app.yaml
sudo systemctl restart cowork-sandbox
```

## Backup and Recovery

### Backup

```bash
# Backup workspaces
tar -czf workspaces-backup-$(date +%Y%m%d).tar.gz /var/lib/cowork/workspaces

# Backup config
tar -czf config-backup-$(date +%Y%m%d).tar.gz /opt/cowork/config

# Backup audit logs
tar -czf logs-backup-$(date +%Y%m%d).tar.gz /var/log/cowork
```

### Restore

```bash
# Restore workspaces
tar -xzf workspaces-backup-YYYYMMDD.tar.gz -C /

# Restore config
tar -xzf config-backup-YYYYMMDD.tar.gz -C /opt/cowork
```

## Upgrading

```bash
# Stop service
sudo systemctl stop cowork-sandbox

# Backup current version
sudo cp -r /opt/cowork /opt/cowork.backup

# Update code
cd /opt/cowork
git pull origin main

# Rebuild Docker image
docker build -f docker/Dockerfile.sandbox -t cowork-sandbox:latest .

# Start service
sudo systemctl start cowork-sandbox

# Check status
sudo systemctl status cowork-sandbox
```

## Support

For issues or questions:
1. Check logs: `journalctl -u cowork-sandbox`
2. Review SANDBOX_SERVICE.md documentation
3. Check GitHub issues
