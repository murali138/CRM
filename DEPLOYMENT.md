# Production Deployment Guide: Free & Open-Source Cloud Hosting

This guide provides simple, step-by-step instructions to deploy **SquareFeet CRM** to production for **free**, with automatic HTTPS encryption, global 24/7 access, and persistent database storage.

---

## 🚀 Option 1: Render.com (Active Primary Server — 100% Free)

Live URL: `https://squarefeet-crm.onrender.com`

- Auto-deploys from GitHub `https://github.com/murali138/CRM.git` branch `main`.
- Automatic SSL HTTPS certificate.
- Configured via [`render.yaml`](render.yaml).

---

## ⚡ Option 2: Koyeb Cloud (Recommended Free Backup Server — Zero Cold Starts)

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

## 🤗 Option 3: Hugging Face Spaces (100% Free Docker Container — No Credit Card Needed)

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

## 🪂 Option 4: Fly.io (Free with Persistent Volume)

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

## 🐳 Option 3: Deploy on Any Free Linux VPS (Docker Compose)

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

### (Optional) Free Automatic SSL with Caddy:
Create `/etc/caddy/Caddyfile`:
```caddy
crm.yourdomain.com {
    reverse_proxy localhost:8050
}
```
Caddy automatically provisions and renews free Let's Encrypt SSL certificates.

---

## 📱 Connecting Your Android APK to Production

Once your CRM is live on the public internet (e.g. `https://squarefeet-crm.onrender.com`):

### In-App 1-Click Update:
1. Open the **SquareFeet CRM** Android APK on any smartphone.
2. Tap the **⚙️** icon in the top header.
3. Enter your production URL (e.g. `https://squarefeet-crm.onrender.com`).
4. Tap **Save & Connect**. The app will connect to your live production cloud server!

### Or Rebuild APK with Production Default:
In [`build_apk.py`](build_apk.py), change line 173:
```java
private static final String DEFAULT_SERVER_URL = "https://your-crm-name.onrender.com";
```
Run `python build_apk.py` to produce an APK pre-configured to your cloud server.
