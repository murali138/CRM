"""End-to-end tests for GigBridge Freelancing Platform."""
import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from freelance_hub.server import create_server


class GigBridgeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["FREELANCE_QUIET_LOGS"] = "1"
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmp_dir.name, "test_gigbridge.db")
        cls.uploads_dir = os.path.join(cls.tmp_dir.name, "uploads")
        cls.server = create_server(
            host="127.0.0.1",
            port=0,
            db_path=cls.db_path,
            uploads_dir=cls.uploads_dir,
        )
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp_dir.cleanup()

    def _req(self, path: str, method: str = "GET", body=None, token: str = ""):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw.startswith("{") else raw
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw)

    def test_01_split_entry_page_and_health(self):
        status, health = self._req("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")

        with urllib.request.urlopen(f"{self.base_url}/") as resp:
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("Hire Freelancer", html)
            self.assertIn("Work as Freelancer", html)
            self.assertIn("Messages", html)
            self.assertIn("Budget (INR", html)
            self.assertIn("AutoCAD 2D", html)
            self.assertIn("Revit", html)
            self.assertIn("3ds Max", html)
            self.assertNotIn("Admin Sign In", html)

    def test_03_admin_profile_only_visible_to_admin(self):
        _, client_auth = self._req("/api/auth/demo", "POST", {"role": "client"})
        _, free_auth = self._req("/api/auth/demo", "POST", {"role": "freelancer"})
        _, admin_auth = self._req("/api/auth/demo", "POST", {"role": "admin"})

        for tok in (client_auth["token"], free_auth["token"]):
            st, res = self._req("/api/users", token=tok)
            self.assertEqual(st, 200)
            self.assertFalse(any(u["role"] == "admin" for u in res["users"]))

            st_adm, _ = self._req("/api/users?role=admin", token=tok)
            self.assertEqual(st_adm, 403)

        st_a, res_a = self._req("/api/users", token=admin_auth["token"])
        self.assertEqual(st_a, 200)
        self.assertTrue(any(u["role"] == "admin" for u in res_a["users"]))

        reg_st, _ = self._req(
            "/api/auth/register",
            "POST",
            {"name": "Fake Admin", "email": "fakeadmin@example.com", "password": "secret", "role": "admin"},
        )
        self.assertEqual(reg_st, 400)

    def test_02_client_admin_upload_freelancer_accept_complete_and_chat(self):
        # Demo logins for client, freelancer, admin
        _, client_auth = self._req("/api/auth/demo", "POST", {"role": "client"})
        _, free_auth = self._req("/api/auth/demo", "POST", {"role": "freelancer"})
        _, admin_auth = self._req("/api/auth/demo", "POST", {"role": "admin"})

        c_tok = client_auth["token"]
        f_tok = free_auth["token"]
        a_tok = admin_auth["token"]

        # Upload a specification file
        spec_b64 = base64.b64encode(b"Detailed spec: build hero + pricing table.").decode("ascii")
        up_status, up_res = self._req(
            "/api/upload",
            "POST",
            {"filename": "brief.txt", "content_base64": spec_b64},
            token=c_tok,
        )
        self.assertEqual(up_status, 201)
        self.assertTrue(up_res["attachment_path"].startswith("/uploads/"))

        # Verify uploaded file is downloadable
        with urllib.request.urlopen(f"{self.base_url}{up_res['attachment_path']}") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn(b"Detailed spec", resp.read())

        # Freelancer cannot upload a gig
        forb_status, _ = self._req(
            "/api/gigs",
            "POST",
            {"title": "Illegal Gig", "description": "desc", "work_details": "details", "budget": 100},
            token=f_tok,
        )
        self.assertEqual(forb_status, 403)

        # Client uploads a gig with work details and attachment
        c_gig_status, c_gig_res = self._req(
            "/api/gigs",
            "POST",
            {
                "title": "Marketing Microsite Build",
                "category": "Web Development",
                "description": "Responsive 4-section launch page",
                "work_details": "Implement hero, features, pricing, and contact modal.",
                "deliverables": "HTML/CSS/JS bundle",
                "skills_required": "HTML, CSS, JS",
                "budget": 450,
                "attachment_name": up_res["attachment_name"],
                "attachment_path": up_res["attachment_path"],
            },
            token=c_tok,
        )
        self.assertEqual(c_gig_status, 201)
        gig_id = c_gig_res["gig"]["id"]
        self.assertEqual(c_gig_res["gig"]["status"], "open")

        # Admin also uploads a gig
        a_gig_status, a_gig_res = self._req(
            "/api/gigs",
            "POST",
            {
                "title": "Admin Curated Security Audit",
                "category": "Automation & Python",
                "description": "Audit API endpoints and headers",
                "work_details": "Review auth checks and write verification report.",
                "budget": 600,
            },
            token=a_tok,
        )
        self.assertEqual(a_gig_status, 201)
        self.assertEqual(a_gig_res["gig"]["posted_by_role"], "admin")

        # Freelancer accepts the client's gig
        acc_status, acc_res = self._req(f"/api/gigs/{gig_id}/accept", "POST", {}, token=f_tok)
        self.assertEqual(acc_status, 200)
        self.assertEqual(acc_res["gig"]["status"], "in_progress")
        conv_id = acc_res["gig"]["conversation_id"]
        self.assertIsNotNone(conv_id)

        # Freelancer and client chat in that gig conversation
        msg1_status, msg1 = self._req(
            f"/api/conversations/{conv_id}/messages",
            "POST",
            {"content": "Hi! Starting on the marketing microsite now."},
            token=f_tok,
        )
        self.assertEqual(msg1_status, 201)

        msg2_status, msg2 = self._req(
            f"/api/conversations/{conv_id}/messages",
            "POST",
            {"content": "Awesome, ping me if you need the brand icons."},
            token=c_tok,
        )
        self.assertEqual(msg2_status, 201)

        # Poll messages after msg1 id -> should return msg2
        poll_status, poll_res = self._req(
            f"/api/conversations/{conv_id}/messages?after_id={msg1['message']['id']}",
            token=f_tok,
        )
        self.assertEqual(poll_status, 200)
        self.assertEqual(len(poll_res["messages"]), 1)
        self.assertEqual(poll_res["messages"][0]["id"], msg2["message"]["id"])

        # Freelancer marks task complete
        comp_status, comp_res = self._req(
            f"/api/gigs/{gig_id}/complete",
            "POST",
            {
                "submission_notes": "All 4 sections implemented and tested on mobile.",
                "submission_url": "https://example.com/preview",
            },
            token=f_tok,
        )
        self.assertEqual(comp_status, 200)
        self.assertEqual(comp_res["gig"]["status"], "completed")

        # Client approves the completed gig
        rev_status, rev_res = self._req(
            f"/api/gigs/{gig_id}/review",
            "POST",
            {"decision": "approve"},
            token=c_tok,
        )
        self.assertEqual(rev_status, 200)
        self.assertEqual(rev_res["gig"]["status"], "approved")


if __name__ == "__main__":
    unittest.main()
