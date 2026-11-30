#!/bin/bash
# ==============================================================================
# SquareFeet CRM - Automated Hostinger VPS Deployment Script
# Operating System: Ubuntu 20.04 / 22.04 / 24.04 / Debian 11 / 12
# ==============================================================================

set -e

# Terminal Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}============================================================${NC}"
echo -e "${GREEN}   SquareFeet CRM - Hostinger VPS Automated Installer${NC}"
echo -e "${BLUE}============================================================${NC}"

# Check for root privileges
if [ "$EUID" -ne 0 ]; then
  echo -e "${RED}[!] Please run as root (use: sudo bash deploy.sh)${NC}"
  exit 1
fi

DOMAIN=$1
if [ -z "$DOMAIN" ]; then
    read -p "Enter your Hostinger Domain or Server IP (e.g. crm.yourdomain.com): " DOMAIN
fi

if [ -z "$DOMAIN" ]; then
    echo -e "${RED}[!] Domain or IP cannot be empty.${NC}"
    exit 1
fi

echo -e "\n${YELLOW}[1/7] Updating system packages...${NC}"
apt-get update -y
apt-get install -y python3 python3-pip python3-venv git nginx certbot python3-certbot-nginx curl ufw

echo -e "\n${YELLOW}[2/7] Creating application user and directories...${NC}"
id -u crmuser &>/dev/null || useradd -m -s /bin/bash crmuser
APP_DIR="/var/www/squarefeet-crm"
mkdir -p "$APP_DIR"

echo -e "\n${YELLOW}[3/7] Setting up SquareFeet CRM codebase...${NC}"
# If running inside cloned repository directory, copy files
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d "$SCRIPT_DIR/crm_app" ]; then
    cp -r "$SCRIPT_DIR"/* "$APP_DIR/"
else
    if [ ! -d "$APP_DIR/.git" ]; then
        git clone https://github.com/murali138/CRM.git "$APP_DIR"
    else
        cd "$APP_DIR" && git pull origin main
    fi
fi

chown -R crmuser:crmuser "$APP_DIR"

echo -e "\n${YELLOW}[4/7] Setting up Python virtual environment...${NC}"
su - crmuser -c "python3 -m venv $APP_DIR/venv"
su - crmuser -c "$APP_DIR/venv/bin/pip install --upgrade pip"
if [ -f "$APP_DIR/requirements.txt" ]; then
    su - crmuser -c "$APP_DIR/venv/bin/pip install -r $APP_DIR/requirements.txt"
fi

echo -e "\n${YELLOW}[5/7] Configuring systemd background service...${NC}"
SERVICE_FILE="/etc/systemd/system/squarefeet-crm.service"
cp "$APP_DIR/hostinger/squarefeet-crm.service" "$SERVICE_FILE"
systemctl daemon-reload
systemctl enable squarefeet-crm
systemctl restart squarefeet-crm

echo -e "\n${YELLOW}[6/7] Configuring Nginx reverse proxy...${NC}"
NGINX_CONF="/etc/nginx/sites-available/squarefeet-crm"
sed "s/YOUR_DOMAIN_OR_IP/$DOMAIN/g" "$APP_DIR/hostinger/nginx.conf" > "$NGINX_CONF"

# Enable site
ln -sf "$NGINX_CONF" /etc/nginx/sites-enabled/squarefeet-crm
rm -f /etc/nginx/sites-enabled/default

# Test Nginx syntax
nginx -t
systemctl restart nginx

# Firewall configuration
echo -e "\n${YELLOW}[7/7] Configuring UFW Firewall...${NC}"
ufw allow 'OpenSSH' || true
ufw allow 'Nginx Full' || true
ufw --force enable || true

# Check local backend health
echo -e "\n${YELLOW}[*] Testing backend response...${NC}"
sleep 3
if curl -s http://127.0.0.1:8050/api/health | grep -q "ok"; then
    echo -e "${GREEN}[✔] SquareFeet CRM backend is healthy and responding!${NC}"
else
    echo -e "${RED}[!] Backend check failed. Check logs: journalctl -u squarefeet-crm -e${NC}"
fi

# SSL Configuration prompt
if [[ "$DOMAIN" != *"localhost"* && "$DOMAIN" != *"127.0.0.1"* && "$DOMAIN" =~ \. ]]; then
    echo -e "\n${BLUE}============================================================${NC}"
    read -p "Do you want to install a free Let's Encrypt SSL certificate for $DOMAIN now? (y/n): " INSTALL_SSL
    if [[ "$INSTALL_SSL" =~ ^[Yy]$ ]]; then
        certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email || {
            echo -e "${YELLOW}[!] Certbot DNS check failed. Make sure your domain's A record points to this Hostinger VPS IP.${NC}"
        }
    fi
fi

echo -e "\n${BLUE}============================================================${NC}"
echo -e "${GREEN}   DEPLOYMENT COMPLETED SUCCESSFULLY!${NC}"
echo -e "${BLUE}============================================================${NC}"
echo -e " Web Portal URL     : http://$DOMAIN (or https://$DOMAIN if SSL enabled)"
echo -e " Database           : Turso Cloud SQL (aws-ap-south-1)"
echo -e " Service Status     : systemctl status squarefeet-crm"
echo -e " Service Logs       : journalctl -u squarefeet-crm -f"
echo -e " Restart Service    : systemctl restart squarefeet-crm"
echo -e "${BLUE}============================================================${NC}\n"
