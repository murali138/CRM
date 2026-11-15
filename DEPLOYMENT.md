# Production Deployment Guide: Free & Open-Source Cloud Hosting

This guide provides simple, step-by-step instructions to deploy **SquareFeet CRM** to production for **free**, with automatic HTTPS encryption, global 24/7 access, and persistent database storage.

---

## 🚀 Option 1: Deploy on Render.com (Recommended — 100% Free & Easiest)

Render offers a **Free Web Service** tier with free automatic SSL certificates (`https://...`), continuous deployment from GitHub, and zero server maintenance.

### Steps:
1. **Push your code to GitHub**:
   ```bash
   git init
   git add .
   git commit -m "Initial commit for production"
   git branch -M main
   git remote add origin https://github.com/<your-username>/squarefeet-crm.git
   git push -u origin main
   ```

2. **Deploy on Render**:
   - Go to [https://render.com](https://render.com) and sign up (Free).
   - In your Render Dashboard, click **New +** -> **Blueprint**.
   - Connect your GitHub repository.
   - Render will automatically detect [`render.yaml`](render.yaml) and configure:
     - **Runtime**: Python 3.11
     - **Plan**: Free
     - **Start Command**: `python -u crm_app/app.py --no-browser`
     - **Health Check**: `/api/health`
   - Click **Apply**.
   - In 2 minutes, your CRM is live at: `https://squarefeet-crm.onrender.com` (or your chosen name)!

---

## 🪂 Option 2: Deploy on Fly.io (Free with Persistent Volume)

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
