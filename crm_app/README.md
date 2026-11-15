# 🏢 SquareFeet CRM — Real Estate Leads & Telecalling Portal

A streamlined, high-speed Real Estate & Telecalling CRM built with Python and a modern Single-Page Application (SPA) web frontend. Zero external pip or npm dependencies required.

---

## 🚀 Quick Launch

### Option 1: Double-Click Launcher (Windows)
Double-click `run_crm.bat` in the project root folder.

### Option 2: Python Command Line
```powershell
python crm_app\app.py
```
This automatically initializes the database, starts the local server, and opens your browser at:
**`http://localhost:8050`**

---

## 🔑 Default Login Credentials

| Role | Username / ID | Password | Access & Capabilities |
| :--- | :--- | :--- | :--- |
| **👑 Superuser / Admin** | `admin` | `admin123` | Enter new leads, assign to agents, view all leads, manage agents, pipeline & reports. |
| **🎧 Agent 1** | `agent1` | `agent123` | Priya Sharma: Views assigned leads, 1-tap call, update call status, schedule follow-ups. |
| **🎧 Agent 2** | `agent2` | `agent123` | Rahul Verma: Views assigned leads, 1-tap call, update call status, schedule follow-ups. |

*(Admins can create unlimited additional agent accounts directly from the UI)*

---

## ✨ Features & Core Workflow

### 1. 👑 Admin / Superuser Lead Entry
- Prominent quick-entry bar at the top of the screen:
  - **Full Name** (e.g. *Ramesh Kumar*)
  - **Mobile Number** (e.g. *+91 98765 43210*)
  - **Email ID** (e.g. *ramesh@example.com*)
  - **Assign to Agent** (Dropdown: *Auto/Unassigned*, *Priya Sharma*, *Rahul Verma*, etc.)
  - **+ Add & Assign Lead** button.
- Live overview of all leads across all agents with status badges and upcoming follow-ups.

### 2. 🎧 Agent Telecaller Portal
- Clean, focused, mobile-friendly calling queue.
- **📞 One-Tap Call**:
  - Tapping **"📞 Call Now"** triggers the native phone dialer (`tel:+91...`) on mobile devices or softphone app on desktop.
- **⚡ Instant Status Updates**:
  - ⚪ `New`
  - 🔵 `Connected`
  - 🟢 `Interested`
  - 🔴 `Not Interested`
- **📅 Schedule Follow-up Date and Time**:
  - Select exact callback Date & Time (`datetime-local`).
  - One-click quick presets: *Today 4 PM*, *Tomorrow 10 AM*, *Tomorrow 3 PM*, *Next Monday*.
  - Log discussion notes / client requirements.

### 3. 📅 Follow-ups Schedule Tab
- Chronological list of all leads scheduled for callback with date and time.
- Direct **"📞 Call"** button right next to scheduled time for zero-delay dialing.

### 4. 👥 Agent Management (Admin Only)
- View agent call performance: assigned leads, calls completed, interested leads count.
- 1-click **+ Create New Agent Login** modal.

---

## 🧪 Testing

Run the automated test suite anytime:
```powershell
python crm_app\test_crm.py
```
```text
Ran 7 tests in 1.278s — OK
```
