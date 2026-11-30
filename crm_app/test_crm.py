"""
Automated unit & integration tests for Telecalling CRM.
Tests user authentication, lead assignment, one-tap call status, follow-up scheduling, and REST APIs.
"""
import os
import sys
import json
import time
import urllib.request
import urllib.error
import threading
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from crm_app.database import init_db, reset_database
from crm_app.repository import CRMRepository
from crm_app.server import run_server

class TestTelecallRepository(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_telecall.db")
        init_db(self.db_path, seed_if_empty=True)
        self.repo = CRMRepository(self.db_path)
        self.test_agent_id = self.repo.create_agent("agent_unit", "agent123", "Test Unit Agent")
        self.test_agent2_id = self.repo.create_agent("agent_unit2", "agent123", "Test Unit Agent 2")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_authentication_flow(self):
        # Admin login
        admin_res = self.repo.authenticate_user("admin", "admin123")
        self.assertIsNotNone(admin_res)
        self.assertEqual(admin_res["user"]["role"], "admin")
        self.assertTrue(bool(admin_res["token"]))

        # Agent login
        agent_res = self.repo.authenticate_user("agent_unit", "agent123")
        self.assertIsNotNone(agent_res)
        self.assertEqual(agent_res["user"]["role"], "agent")

        # Invalid password
        bad_res = self.repo.authenticate_user("admin", "wrong_password")
        self.assertIsNone(bad_res)

        # Token lookup
        user = self.repo.get_user_by_token(agent_res["token"])
        self.assertIsNotNone(user)
        self.assertEqual(user["username"], "agent_unit")

        # Logout
        self.repo.logout_user(agent_res["token"])
        self.assertIsNone(self.repo.get_user_by_token(agent_res["token"]))

    def test_agent_creation_and_deletion(self):
        aid = self.repo.create_agent("agent_test", "pass123", "Test Telecaller")
        self.assertIsInstance(aid, int)

        agents = self.repo.list_agents()
        usernames = [a["username"] for a in agents]
        self.assertIn("agent_test", usernames)

        # Delete agent
        del_ok = self.repo.delete_agent(aid)
        self.assertTrue(del_ok)
        agents_after = self.repo.list_agents()
        self.assertNotIn("agent_test", [a["username"] for a in agents_after])

        # Cannot delete admin
        self.assertFalse(self.repo.delete_agent(1))

    def test_lead_creation_and_assignment(self):
        # Create lead with Name, Mobile No, Email ID, assigned to agent_unit
        lid = self.repo.create_lead({
            "name": "Manish Sharma",
            "phone": "+91 98888 77777",
            "email": "manish@example.com",
            "assigned_agent_id": self.test_agent_id,
            "status": "New"
        })
        self.assertIsInstance(lid, int)

        # Agent 1 should see this lead
        agent_leads = self.repo.list_leads(agent_id=self.test_agent_id)
        lead_ids = [l["id"] for l in agent_leads]
        self.assertIn(lid, lead_ids)

        # Agent 2 should NOT see this lead
        agent2_leads = self.repo.list_leads(agent_id=self.test_agent2_id)
        self.assertNotIn(lid, [l["id"] for l in agent2_leads])

    def test_one_tap_call_status_and_followup(self):
        lid = self.repo.create_lead({
            "name": "Geeta Patel",
            "phone": "+91 97777 66666",
            "email": "geeta@example.com",
            "assigned_agent_id": self.test_agent_id,
            "status": "New"
        })

        # Agent calls lead and marks status 'Interested' with a scheduled follow-up
        followup_time = "2026-11-18 14:00"
        res = self.repo.update_call_status(
            lead_id=lid,
            agent_id=self.test_agent_id,
            status="Interested",
            followup_datetime=followup_time,
            notes="Customer wants commercial proposal before calling."
        )

        self.assertEqual(res["status"], "Interested")
        self.assertEqual(res["call_count"], 1)

        # Check lead in DB
        lead = self.repo.get_lead(lid)
        self.assertEqual(lead["status"], "Interested")
        self.assertEqual(lead["followup_datetime"], followup_time)
        self.assertIn("Customer wants commercial proposal", lead["notes"])

        # Check follow-ups listing
        followups = self.repo.list_leads(agent_id=self.test_agent_id, only_followups=True)
        self.assertTrue(any(f["id"] == lid for f in followups))

    def test_telecalling_stats(self):
        self.repo.create_lead({"name": "Stats Lead", "phone": "+91 99999 11111", "status": "New"})
        stats = self.repo.get_telecalling_stats()
        self.assertIn("total_leads", stats)
        self.assertIn("new_leads", stats)
        self.assertIn("connected_leads", stats)
        self.assertIn("interested_leads", stats)
        self.assertIn("not_interested_leads", stats)
        self.assertGreater(stats["total_leads"], 0)


class TestTelecallRestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.temp_dir.name, "api_telecall.db")
        cls.port = 8299
        cls.server = run_server(host="127.0.0.1", port=cls.port, db_path=cls.db_path)
        cls.repo = CRMRepository(cls.db_path)
        cls.test_agent_id = cls.repo.create_agent("testagent", "agent123", "Test Agent 1")
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        time.sleep(0.3)
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.temp_dir.cleanup()

    def _request(self, method, path, data=None, token=None):
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url, method=method)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            req.add_header("Content-Type", "application/json")
            req.data = body
        with urllib.request.urlopen(req) as resp:
            content = resp.read().decode("utf-8")
            return resp.status, json.loads(content)

    def test_api_login_and_auth_me(self):
        # Login as Test Agent
        status, res = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        self.assertEqual(status, 200)
        self.assertTrue(res["success"])
        token = res["token"]

        # Auth me
        status, me = self._request("GET", "/api/auth/me", token=token)
        self.assertEqual(status, 200)
        self.assertTrue(me["authenticated"])
        self.assertEqual(me["user"]["username"], "testagent")

    def test_api_agent_create_and_delete(self):
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        admin_token = admin_auth["token"]

        _, agent_auth = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        agent_token = agent_auth["token"]

        # Non-admin cannot create agent (403)
        try:
            self._request("POST", "/api/agents", {"username": "hacker", "password": "123", "full_name": "Hacker"}, token=agent_token)
            self.fail("Non-admin should not create agents")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # Admin creates agent
        status, c_res = self._request("POST", "/api/agents", {
            "username": "customagent",
            "password": "pass12345",
            "full_name": "Custom Telecaller"
        }, token=admin_token)
        self.assertEqual(status, 201)
        created_id = c_res["agent_id"]

        # Non-admin cannot delete agent (403)
        try:
            self._request("DELETE", f"/api/agents/{created_id}", token=agent_token)
            self.fail("Non-admin should not delete agents")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # Admin deletes agent
        status, d_res = self._request("DELETE", f"/api/agents/{created_id}", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(d_res["success"])

    def test_api_lead_entry_and_call_status(self):
        # Admin login
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        admin_token = admin_auth["token"]

        # Admin enters lead
        status, lead_res = self._request("POST", "/api/telecalling/leads", {
            "name": "Sunil Narine",
            "phone": "+91 99999 88888",
            "email": "sunil@cricket.in",
            "assigned_agent_id": self.test_agent_id
        }, token=admin_token)
        self.assertEqual(status, 201)
        lead_id = lead_res["id"]

        # Agent updates status to Interested with follow-up date and time
        _, agent_auth = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        agent_token = agent_auth["token"]

        status, update_res = self._request("POST", f"/api/telecalling/leads/{lead_id}/call-status", {
            "status": "Interested",
            "followup_datetime": "2026-11-19 16:30",
            "notes": "Discussed package, requested follow-up on Thursday 4:30 PM."
        }, token=agent_token)
        self.assertEqual(status, 200)
        self.assertTrue(update_res["success"])
        self.assertEqual(update_res["data"]["status"], "Interested")


    def test_auto_assignment_when_unassigned(self):
        # Admin creates lead without specifying assigned_agent_id
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        status, lead_res = self._request("POST", "/api/telecalling/leads", {
            "name": "Auto Assigned Customer",
            "phone": "+91 91234 56789",
            "email": "auto@example.com"
            # No assigned_agent_id provided!
        }, token=admin_auth["token"])
        self.assertEqual(status, 201)
        lead_id = lead_res["id"]

        # Check lead in DB
        lead = self.repo.get_lead(lead_id)
        self.assertIsNotNone(lead["assigned_agent_id"])
        self.assertEqual(lead["assigned_agent_id"], self.test_agent_id)

    def test_admin_only_lead_identity_update(self):
        # 1. Create a lead
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        _, lead_res = self._request("POST", "/api/telecalling/leads", {
            "name": "Original Name",
            "phone": "+91 90000 11111",
            "email": "orig@example.com",
            "assigned_agent_id": self.test_agent_id
        }, token=admin_auth["token"])
        lid = lead_res["id"]

        # 2. Agent attempts to change lead name/phone/email -> MUST BE 403 FORBIDDEN
        _, agent_auth = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        try:
            self._request("PUT", f"/api/telecalling/leads/{lid}", {
                "name": "Hacked Name by Agent",
                "phone": "+91 99999 99999",
                "email": "hacked@example.com"
            }, token=agent_auth["token"])
            self.fail("Agent should NOT be allowed to update lead name, phone, or email!")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # 3. Admin updates lead name/phone/email -> MUST SUCCEED (200)
        status, res = self._request("PUT", f"/api/telecalling/leads/{lid}", {
            "name": "Admin Corrected Name",
            "phone": "+91 98888 22222",
            "email": "corrected@example.com"
        }, token=admin_auth["token"])
        self.assertEqual(status, 200)
        self.assertTrue(res["success"])

        updated_lead = self.repo.get_lead(lid)
        self.assertEqual(updated_lead["name"], "Admin Corrected Name")
        self.assertEqual(updated_lead["phone"], "+91 98888 22222")
        self.assertEqual(updated_lead["email"], "corrected@example.com")

        # 4. Admin updates lead using /api/telecalling/leads with ID in JSON body
        status, res = self._request("PUT", "/api/telecalling/leads", {
            "id": lid,
            "name": "Second Update Via Base Route",
            "phone": "+91 91111 22222",
            "email": "base@example.com"
        }, token=admin_auth["token"])
        self.assertEqual(status, 200)
        self.assertTrue(res["success"])
        re_updated = self.repo.get_lead(lid)
        self.assertEqual(re_updated["name"], "Second Update Via Base Route")

    def test_api_import_and_export(self):
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        admin_token = admin_auth["token"]

        _, agent_auth = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        agent_token = agent_auth["token"]

        # 1. Agent forbidden from exporting (403)
        try:
            self._request("GET", "/api/telecalling/export", token=agent_token)
            self.fail("Agent should NOT be allowed to export leads")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # 2. Admin can export leads
        url = f"{self.base_url}/api/telecalling/export"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {admin_token}"})
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/csv", resp.headers.get("Content-Type"))
            content = resp.read().decode("utf-8")
            self.assertIn("Customer Name", content)

        # 3. Admin can download sample template
        url = f"{self.base_url}/api/telecalling/template"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {admin_token}"})
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            content = resp.read().decode("utf-8")
            self.assertIn("Property Inquiry", content)

        # 4. Agent forbidden from importing (403)
        try:
            self._request("POST", "/api/telecalling/import", {"csv_content": "Name,Phone\nTest,999"}, token=agent_token)
            self.fail("Agent should NOT be allowed to import leads")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # 5. Admin imports leads via CSV
        sample_csv = "Customer Name,Mobile Number,Email Address,Property Inquiry,Priority,Call Status\nKishore Reddy,+91 94444 33333,kishore@example.com,Villa Plot,High,New\nDeepa Menon,+91 92222 11111,deepa@example.com,2BHK Flat,Medium,Connected"
        status, import_res = self._request("POST", "/api/telecalling/import", {
            "csv_content": sample_csv
        }, token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(import_res["success"])
        self.assertEqual(import_res["imported"], 2)

    def test_admin_lead_deletion(self):
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        admin_token = admin_auth["token"]

        _, agent_auth = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        agent_token = agent_auth["token"]

        # 1. Admin creates a lead to be deleted
        status, lead_res = self._request("POST", "/api/telecalling/leads", {
            "name": "Lead To Delete",
            "phone": "+91 91122 33445",
            "email": "delete_me@example.com",
            "assigned_agent_id": self.test_agent_id
        }, token=admin_token)
        self.assertEqual(status, 201)
        lid = lead_res["id"]

        # 2. Agent attempts to delete the lead -> MUST BE 403 FORBIDDEN
        try:
            self._request("DELETE", f"/api/telecalling/leads/{lid}", token=agent_token)
            self.fail("Agent should NOT be allowed to delete leads")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # Also test /api/leads/ route
        try:
            self._request("DELETE", f"/api/leads/{lid}", token=agent_token)
            self.fail("Agent should NOT be allowed to delete leads")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # 3. Admin deletes the lead -> MUST SUCCEED (200)
        status, del_res = self._request("DELETE", f"/api/telecalling/leads/{lid}", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(del_res["success"])

        # 4. Verify lead is deleted from database
        self.assertIsNone(self.repo.get_lead(lid))

        # 5. Deleting a non-existent lead -> 404
        try:
            self._request("DELETE", f"/api/telecalling/leads/{lid}", token=admin_token)
            self.fail("Deleting non-existent lead should return 404")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)

    def test_avoid_duplicate_leads(self):
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        admin_token = admin_auth["token"]

        # 1. Create first unique lead
        status, l1 = self._request("POST", "/api/telecalling/leads", {
            "name": "Original Customer",
            "phone": "+91 98888 11111",
            "email": "customer1@example.com"
        }, token=admin_token)
        self.assertEqual(status, 201)
        l1_id = l1["id"]

        # 2. Try to create duplicate with same 10 digits -> MUST BE 409 CONFLICT
        try:
            self._request("POST", "/api/telecalling/leads", {
                "name": "Duplicate Attempt",
                "phone": "9888811111",  # Same digits without +91
                "email": "diff@example.com"
            }, token=admin_token)
            self.fail("Duplicate phone number should return 409 Conflict!")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 409)

        # 3. Try to create duplicate with same email -> MUST BE 409 CONFLICT
        try:
            self._request("POST", "/api/telecalling/leads", {
                "name": "Duplicate Email Attempt",
                "phone": "9777700000",
                "email": "CUSTOMER1@example.com"  # Case-insensitive match
            }, token=admin_token)
            self.fail("Duplicate email should return 409 Conflict!")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 409)

        # 4. Bulk CSV import skips duplicate rows
        csv_with_dups = """Customer Name,Mobile Number,Email Address
Duplicate Person,+91 98888 11111,cust@test.com
Brand New Person,+91 93333 44444,brandnew@test.com
Brand New Person Repeated,+91 93333 44444,repeated@test.com
"""
        status, imp_res = self._request("POST", "/api/telecalling/import", {
            "csv_content": csv_with_dups
        }, token=admin_token)
        self.assertEqual(status, 200)
        self.assertEqual(imp_res["imported"], 1)  # Only Brand New Person imported
        self.assertEqual(imp_res["duplicates"], 2)  # 2 duplicates skipped (1 existing in DB, 1 repeated in file)

    def test_delete_all_leads_and_agents(self):
        _, admin_auth = self._request("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
        admin_token = admin_auth["token"]

        _, agent_auth = self._request("POST", "/api/auth/login", {"username": "testagent", "password": "agent123"})
        agent_token = agent_auth["token"]

        # 1. Non-admin agent cannot delete all leads -> 403
        try:
            self._request("POST", "/api/telecalling/leads/delete-all", token=agent_token)
            self.fail("Agent should NOT be allowed to delete all leads")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 403)

        # 2. Admin creates leads
        self._request("POST", "/api/telecalling/leads", {"name": "Purge Lead 1", "phone": "9111100001"}, token=admin_token)
        self._request("POST", "/api/telecalling/leads", {"name": "Purge Lead 2", "phone": "9111100002"}, token=admin_token)

        # 3. Admin deletes all leads
        status, del_res = self._request("POST", "/api/telecalling/leads/delete-all", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(del_res["success"])
        self.assertEqual(len(self.repo.list_leads()), 0)

        # 4. Create an agent and assigned lead
        _, new_ag = self._request("POST", "/api/agents", {"username": "agent_to_del", "password": "pwd", "full_name": "Del Agent"}, token=admin_token)
        new_ag_id = new_ag["agent_id"]
        _, l_res = self._request("POST", "/api/telecalling/leads", {"name": "Lead With Agent", "phone": "9222200001", "assigned_agent_id": new_ag_id}, token=admin_token)
        l_id = l_res["id"]

        # 5. Delete agent via POST alias
        status, ag_del = self._request("POST", f"/api/agents/{new_ag_id}/delete", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(ag_del["success"])
        # Verify lead assigned agent is now None
        lead = self.repo.get_lead(l_id)
        self.assertIsNone(lead["assigned_agent_id"])

        # 6. Admin resets all data and agents
        status, reset_res = self._request("POST", "/api/telecalling/reset-all-data", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(reset_res["success"])
        self.assertEqual(len(self.repo.list_leads()), 0)

        # 7. Admin token is STILL valid and authenticated!
        status, me_res = self._request("GET", "/api/auth/me", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(me_res["authenticated"])
        self.assertEqual(me_res["user"]["username"], "admin")


if __name__ == "__main__":
    unittest.main()
