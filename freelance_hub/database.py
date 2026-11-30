"""SQLite database initialization and seed data for GigBridge Freelancing Platform."""
import hashlib
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")


def get_db_path() -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.environ.get("FREELANCE_DB_PATH", os.path.join(DATA_DIR, "gigbridge.db"))


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000).hex()
    return f"{salt_val}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt_val, expected = stored_hash.split("$", 1)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000).hex()
    return secrets.compare_digest(actual, expected)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: str | None = None, seed: bool = True) -> str:
    path = db_path or get_db_path()
    os.makedirs(UPLOADS_DIR, exist_ok=True)
    conn = get_connection(path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('client', 'freelancer', 'admin')),
                title TEXT NOT NULL DEFAULT '',
                skills TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                avatar_color TEXT NOT NULL DEFAULT '#4f46e5',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS gigs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                work_details TEXT NOT NULL,
                deliverables TEXT NOT NULL DEFAULT '',
                skills_required TEXT NOT NULL DEFAULT '',
                budget REAL NOT NULL DEFAULT 0,
                deadline TEXT NOT NULL DEFAULT '',
                attachment_name TEXT NOT NULL DEFAULT '',
                attachment_path TEXT NOT NULL DEFAULT '',
                posted_by_id INTEGER NOT NULL,
                posted_by_role TEXT NOT NULL,
                assigned_to_id INTEGER,
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'completed', 'approved')),
                submission_notes TEXT NOT NULL DEFAULT '',
                submission_url TEXT NOT NULL DEFAULT '',
                submission_file_name TEXT NOT NULL DEFAULT '',
                submission_file_path TEXT NOT NULL DEFAULT '',
                revision_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                accepted_at TEXT,
                completed_at TEXT,
                approved_at TEXT,
                FOREIGN KEY(posted_by_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(assigned_to_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gig_id INTEGER,
                title TEXT NOT NULL,
                participant_a_id INTEGER NOT NULL,
                participant_b_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(gig_id) REFERENCES gigs(id) ON DELETE SET NULL,
                FOREIGN KEY(participant_a_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(participant_b_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                sender_id INTEGER NOT NULL,
                message_type TEXT NOT NULL DEFAULT 'text' CHECK(message_type IN ('text', 'system', 'file')),
                content TEXT NOT NULL,
                attachment_name TEXT NOT NULL DEFAULT '',
                attachment_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
                FOREIGN KEY(sender_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
        if seed:
            _seed_initial_data(conn)
    finally:
        conn.close()
    return path


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        return

    now = datetime.now(timezone.utc)
    users = [
        (
            "Platform Admin",
            "admin@gigbridge.io",
            hash_password("admin123"),
            "admin",
            "Marketplace Operations Lead",
            "Operations, Quality Assurance, Project Scoping",
            "Oversees gigs, verifies deliverables, posts curated briefs, and supports clients & freelancers.",
            "#0f172a",
            (now - timedelta(days=15)).isoformat(),
        ),
        (
            "Aarav Mehta",
            "client@gigbridge.io",
            hash_password("client123"),
            "client",
            "Product Lead at Vertex Studio",
            "SaaS, Design Systems, Web Engineering",
            "Hiring skilled freelancers for web apps, UI/UX redesigns, and automation workflows.",
            "#4f46e5",
            (now - timedelta(days=12)).isoformat(),
        ),
        (
            "Priya Nair",
            "freelancer@gigbridge.io",
            hash_password("freelancer123"),
            "freelancer",
            "Senior Full-Stack & UI Developer",
            "React, Python, Figma, Tailwind, REST APIs",
            "Available for product engineering, responsive dashboards, and interactive web experiences.",
            "#059669",
            (now - timedelta(days=10)).isoformat(),
        ),
        (
            "Rohan Verma",
            "rohan@gigbridge.io",
            hash_password("rohan123"),
            "freelancer",
            "Brand Designer & Video Editor",
            "Figma, Branding, Motion Graphics, Copywriting",
            "Crafting brand identities, pitch decks, and conversion-focused landing pages.",
            "#0d9488",
            (now - timedelta(days=8)).isoformat(),
        ),
        (
            "Karthik Subramanian",
            "karthik@gigbridge.io",
            hash_password("karthik123"),
            "freelancer",
            "CAD, BIM & 3D Visualization Specialist",
            "AutoCAD 2D, Revit, 3ds Max, V-Ray, Working Drawings",
            "Delivering precision AutoCAD 2D drafting, Revit BIM models, and photorealistic 3ds Max renders.",
            "#047857",
            (now - timedelta(days=6)).isoformat(),
        ),
    ]
    conn.executemany(
        """
        INSERT INTO users (name, email, password_hash, role, title, skills, bio, avatar_color, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    admin_id = conn.execute("SELECT id FROM users WHERE email = 'admin@gigbridge.io'").fetchone()[0]
    client_id = conn.execute("SELECT id FROM users WHERE email = 'client@gigbridge.io'").fetchone()[0]
    freelancer_id = conn.execute("SELECT id FROM users WHERE email = 'freelancer@gigbridge.io'").fetchone()[0]

    d1 = (now + timedelta(days=7)).strftime("%Y-%m-%d")
    d2 = (now + timedelta(days=5)).strftime("%Y-%m-%d")
    d3 = (now + timedelta(days=10)).strftime("%Y-%m-%d")
    d4 = (now + timedelta(days=3)).strftime("%Y-%m-%d")

    gigs = [
        (
            "2D Residential Floor Plan & Electrical Layout (AutoCAD 2D)",
            "AutoCAD 2D",
            "Draft detailed G+1 residential working drawings including furniture, electrical, and plumbing layers.",
            "1. Create clean layered 2D floor plans (Ground & First Floor) with accurate dimensions.\n2. Include separate layers for electrical points, lighting, and plumbing routing.\n3. Provide DWG source file and print-ready scaled A1/A3 PDF sheets.",
            "AutoCAD .dwg file (2022+ compatible) and plotted PDF sheets.",
            "AutoCAD 2D, Working Drawings, Electrical Layout, Layer Standards",
            12000.0,
            d1,
            "",
            "",
            client_id,
            "client",
            None,
            "open",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(hours=6)).isoformat(),
            None,
            None,
            None,
        ),
        (
            "Commercial Building BIM Model & BOQ Schedules (Revit)",
            "Revit",
            "Build an LOD 300 architectural & structural Revit BIM model from 2D CAD plans with quantity schedules.",
            "1. Model walls, slabs, columns, curtain walls, stairs, and roof in Autodesk Revit.\n2. Generate door/window schedules, room tags, and 2 elevation/section sheets.\n3. Export clean .rvt project file along with NWC/IFC and PDF sheet set.",
            "Revit .rvt file, IFC export, and PDF sheet package.",
            "Revit, BIM Modeling, LOD 300, BOQ Schedules",
            28000.0,
            d2,
            "",
            "",
            admin_id,
            "admin",
            None,
            "open",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(hours=4)).isoformat(),
            None,
            None,
            None,
        ),
        (
            "Photorealistic Living & Villa Exterior Renders (3ds Max)",
            "3ds Max",
            "Create 4 high-resolution 3ds Max + V-Ray/Corona renders for a modern villa exterior and living room.",
            "1. Set up realistic daylight exterior and warm evening interior lighting.\n2. Apply PBR materials, landscaping assets, and camera composition.\n3. Deliver 4K PNG renders plus clean archived 3ds Max scene (.max + textures).",
            "4 high-res 4K renders (PNG/JPG) and archived .max scene package.",
            "3ds Max, V-Ray, Corona Renderer, 3D Visualization",
            24000.0,
            d3,
            "",
            "",
            client_id,
            "client",
            None,
            "open",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(hours=2)).isoformat(),
            None,
            None,
            None,
        ),
        (
            "SaaS Analytics Dashboard UI + Responsive Implementation",
            "Web Development",
            "Build a clean 3-view analytics dashboard with interactive filter pills and exportable summary cards.",
            "1. Implement Overview, Revenue Trends, and Cohort Retention tabs.\n2. Include responsive sidebar navigation and dark/light surface contrast.\n3. Ensure clean semantic HTML, accessible contrast, and smooth state transitions.\n4. Provide modular code with setup README.",
            "Source code zip or repository link, live preview screenshots, and setup notes.",
            "HTML/CSS, JavaScript, Charts, Responsive UI",
            25000.0,
            d1,
            "",
            "",
            client_id,
            "client",
            None,
            "open",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(hours=18)).isoformat(),
            None,
            None,
            None,
        ),
        (
            "Official Brand Kit & Pitch Deck Redesign (Admin Verified)",
            "Design & Creative",
            "Admin-curated brief for modernizing a B2B fintech brand identity and 12-slide investor deck.",
            "1. Refresh color palette, typography pairing, and primary/monochrome logo lockups.\n2. Redesign 12-slide investor pitch deck with clean data callouts and consistent grids.\n3. Deliver editable Figma file plus high-res PDF export.",
            "Figma link, SVG logo pack, 12-slide PDF deck.",
            "Figma, Brand Identity, Presentation Design",
            18000.0,
            d2,
            "",
            "",
            admin_id,
            "admin",
            None,
            "open",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(hours=12)).isoformat(),
            None,
            None,
            None,
        ),
        (
            "Automated Invoice PDF Generator & Webhook Script",
            "Automation & Python",
            "Create a Python microservice that renders branded PDF invoices from JSON payloads and posts webhook callbacks.",
            "1. Accept JSON order payload (line items, tax, currency, client info).\n2. Generate clean single-page PDF with itemized totals.\n3. Add retry logic for webhook delivery and unit tests.",
            "Python package, sample generated PDFs, pytest suite.",
            "Python, REST APIs, PDF Generation, Testing",
            15000.0,
            d3,
            "",
            "",
            admin_id,
            "admin",
            None,
            "open",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(hours=8)).isoformat(),
            None,
            None,
            None,
        ),
        (
            "E-Commerce Product Landing Page & Checkout Flow",
            "Web Development",
            "Conversion-optimized product launch page with variant selector, sticky summary bar, and FAQ accordion.",
            "1. Hero section with product highlights and trust metrics.\n2. Interactive variant & quantity selector updating price dynamically.\n3. Fast mobile layout with crisp micro-interactions.",
            "Production-ready HTML/CSS/JS bundle and Lighthouse checklist.",
            "UI Engineering, JavaScript, Responsive CSS",
            22000.0,
            d4,
            "",
            "",
            client_id,
            "client",
            freelancer_id,
            "in_progress",
            "",
            "",
            "",
            "",
            "",
            (now - timedelta(days=2)).isoformat(),
            (now - timedelta(days=1, hours=10)).isoformat(),
            None,
            None,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO gigs (
            title, category, description, work_details, deliverables, skills_required,
            budget, deadline, attachment_name, attachment_path,
            posted_by_id, posted_by_role, assigned_to_id, status,
            submission_notes, submission_url, submission_file_name, submission_file_path,
            revision_note, created_at, accepted_at, completed_at, approved_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        gigs,
    )

    active_gig_id = conn.execute(
        "SELECT id FROM gigs WHERE status = 'in_progress' LIMIT 1"
    ).fetchone()[0]

    # Seed two conversations: one gig chat (client <-> freelancer) and one support chat (admin <-> freelancer)
    t1 = (now - timedelta(days=1, hours=10)).isoformat()
    t2 = (now - timedelta(hours=6)).isoformat()
    conn.execute(
        """
        INSERT INTO conversations (gig_id, title, participant_a_id, participant_b_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            active_gig_id,
            "Gig: E-Commerce Product Landing Page & Checkout Flow",
            client_id,
            freelancer_id,
            t1,
            t2,
        ),
    )
    conv1_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    conn.executemany(
        """
        INSERT INTO messages (conversation_id, sender_id, message_type, content, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (
                conv1_id,
                freelancer_id,
                "system",
                "Priya Nair accepted this gig and started working on the task.",
                t1,
            ),
            (
                conv1_id,
                client_id,
                "text",
                "Welcome aboard Priya! Let me know if you need the brand font assets or color tokens.",
                (now - timedelta(days=1, hours=8)).isoformat(),
            ),
            (
                conv1_id,
                freelancer_id,
                "text",
                "Thanks Aarav! I have completed the hero and variant selector layout—wrapping up the mobile checkout bar today.",
                t2,
            ),
        ],
    )

    conn.execute(
        """
        INSERT INTO conversations (gig_id, title, participant_a_id, participant_b_id, created_at, updated_at)
        VALUES (NULL, ?, ?, ?, ?, ?)
        """,
        ("Admin Support & Onboarding", admin_id, freelancer_id, t1, t1),
    )
    conv2_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        """
        INSERT INTO messages (conversation_id, sender_id, message_type, content, created_at)
        VALUES (?, ?, 'text', ?, ?)
        """,
        (
            conv2_id,
            admin_id,
            "Hi Priya! Reach out here anytime if you need help with gig briefs, milestones, or client handoffs.",
            t1,
        ),
    )

    conn.commit()
