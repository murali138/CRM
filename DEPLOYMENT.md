# Production Deployment Guide: Free & Open-Source Cloud Hosting

This guide provides simple, step-by-step instructions to deploy **SquareFeet CRM** to production, with automatic HTTPS encryption, global 24/7 access, and persistent Turso Cloud database storage.

---

## 🚀 Option 1: Render.com (Active Primary Server — 100% Free)

Live URL: `https://squarefeet-crm.onrender.com`

- Auto-deploys from GitHub `https://github.com/murali138/CRM.git` branch `main`.
- Automatic SSL HTTPS certificate.
- Configured via [`render.yaml`](render.yaml).

---

## 🌐 Option 2: Hostinger Server (VPS & Cloud / Web Hosting)

SquareFeet CRM includes full out-of-the-box support for both **Hostinger VPS** (Ubuntu/Debian) and **Hostinger Web/Cloud Hosting** (hPanel Python App).

### 🚀 Method A: Hostinger VPS (Recommended — 1-Command Automated Setup)

If you have a Hostinger KVM VPS running Ubuntu 20.04, 22.04, 24.04, or Debian:
1. Connect to your Hostinger VPS via SSH:
   ```bash
   ssh root@YOUR_HOSTINGER_SERVER_IP
   ```
2. Clone the repository and run the automated installer:
   ```bash
   git clone https://github.com/murali138/CRM.git /var/www/squarefeet-crm
   cd /var/www/squarefeet-crm
   sudo bash hostinger/deploy.sh
   ```
3. Enter your domain name (e.g. `crm.yourdomain.com`) or VPS IP when prompted.
4. **What the script automatically configures:**
   - Installs Python 3, venv, Git, Nginx, Certbot, and UFW firewall.
   - Sets up the `squarefeet-crm.service` systemd service for 24/7 background operation.
   - Configures the high-performance Nginx reverse proxy with gzip compression and caching.
   - Connects to your Turso Cloud SQL database.
   - Automatically provisions a **Free Let's Encrypt SSL certificate** with auto-renewal.

---

### 🐳 Method B: Hostinger VPS via Docker Compose

If your Hostinger VPS has Docker installed:
```bash
git clone https://github.com/murali138/CRM.git
cd CRM
docker compose -f hostinger/docker-compose.hostinger.yml up -d
```
The CRM will start on port `8050` with automatic container restart and cloud database synchronization.

---

### 📦 Method C: Hostinger Web / Cloud Hosting (hPanel Python App)

If you are using Hostinger Shared, Cloud, or Business Web Hosting with hPanel:
1. Upload this codebase to your Hostinger website directory (e.g. `public_html/crm` or `domains/yourdomain.com/public_html`).
2. Log in to **Hostinger hPanel**.
3. Navigate to **Websites** -> **Manage** -> **Setup Python App** (or Advanced -> Python Selector).
4. Configure the application:
   - **Python version**: Select `3.10`, `3.11`, or `3.12`
   - **Application root**: Path to your uploaded directory
   - **Application startup file**: `passenger_wsgi.py`
   - **Application entry point**: `application`
5. Click **Create** (or **Restart**).
6. SquareFeet CRM will run natively using Hostinger's Phusion Passenger WSGI engine connected to Turso Cloud SQL.

---

## ⚡ Option 3: Koyeb Cloud (Recommended Free Backup Server — Zero Cold Starts)

Koyeb offers a **100% Free Eco Tier** that runs 24/7 without the spin-down delays of other free tiers:

### Quick 2-Minute Setup:
1. Go to [https://app.koyeb.com](https://app.koyeb.com) and sign up with your GitHub account.
2. Click **Create App**.
3. Choose **GitHub** as the deployment source.
4. Select your repository: `murali138/CRM`.
5. Koyeb automatically reads [`Dockerfile`](Dockerfile) or [`koyeb.yaml`](koyeb.yaml):
   - **Port**: `8050`
   - **Health Check**: `/api/health`
6. Click **Deploy**.
7. In 90 seconds, your backup CRM is live at: `https://<your-app-name>.koyeb.app`!
8. Any `git push origin main` will automatically re-deploy both Render and Koyeb simultaneously.

---

## 🤗 Option 4: Hugging Face Spaces (100% Free Docker Container — No Credit Card Needed)

Hugging Face Spaces provides **2 vCPU, 16 GB RAM, and 50 GB storage** 100% free with no credit card required:

### Quick 1-Minute Setup:
1. Go to [https://huggingface.co/new-space](https://huggingface.co/new-space).
2. Space Name: `squarefeet-crm` (License: Apache 2.0).
3. Select SDK: **Docker** -> **Blank**.
4. Privacy: **Public**.
5. Connect your GitHub repository or push:
   ```bash
   git remote add hf https://huggingface.co/spaces/<your-username>/squarefeet-crm
   git push hf main
   ```
6. Your CRM runs 24/7 at: `https://<your-username>-squarefeet-crm.hf.space`!

---

## 🪂 Option 5: Fly.io (Free with Persistent Volume)

Fly.io provides a free tier that supports persistent disk volumes so your SQLite database is saved even if the server restarts.

### Steps:
1. Install Fly CLI:
   - **Windows (PowerShell)**: `pwsh -c "iwr https://fly.io/install.ps1 -useb | iex"`
   - **Mac/Linux**: `curl -L https://fly.io/install.sh | sh`
2. Authenticate:
   ```bash
   fly auth signup
   ```
3. Create persistent storage volume for SQLite:
   ```bash
   fly volumes create crm_data --size 1 --region iad
   ```
4. Deploy:
   ```bash
   fly deploy
   ```
5. Your CRM is live at `https://telecall-crm.fly.dev`!

---

## 🐳 Option 6: Deploy on Any Free Linux VPS (Docker Compose)

If you have a free VPS (e.g. **Oracle Cloud Always Free**, AWS Free Tier EC2, or a private Linux server):

### Steps:
1. Clone or copy your code to the server.
2. Ensure Docker & Docker Compose are installed:
   ```bash
   sudo apt update && sudo apt install -y docker.io docker-compose
   ```
3. Start the CRM container:
   ```bash
   docker-compose up -d
   ```
4. The server runs on port 8050. Data is safely stored in Docker volume `crm_storage`.

---

## 📱 Connecting Your Android APK to Production

Once your CRM is live on Render or Hostinger (e.g. `https://squarefeet-crm.onrender.com` or `https://crm.yourdomain.com`):

### In-App 1-Click Update:
1. Open the **SquareFeet CRM** Android APK on any smartphone.
2. Tap the **⚙️** icon in the top header or on the login screen.
3. Select a preset (Render Cloud, Hostinger VPS, Local Wi-Fi) or enter your custom domain URL.
4. Tap **Save & Connect**. The app will immediately connect to your live production server!
