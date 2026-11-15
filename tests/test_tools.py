"""
Unit tests for the AI Assistant tools and execution engine.
"""
import unittest
import os
import shutil
import tempfile
from assistant.tools.file_tools import list_files, read_file, write_file, search_files
from assistant.tools.code_runner import execute_python_code
from assistant.tools.notes_tools import add_note, list_notes, search_notes, delete_note
from assistant.tools.system_tools import get_system_info
from assistant.tools import execute_tool

class TestAssistantTools(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_file_tools(self):
        test_file = os.path.join(self.test_dir, "sample.txt")
        # Write
        res = write_file(test_file, "Hello AI Assistant!\nLine 2")
        self.assertTrue(res.get("success"))

        # Read
        read_res = read_file(test_file)
        self.assertIn("Hello AI Assistant!", read_res.get("content", ""))
        self.assertEqual(read_res.get("total_lines"), 2)

        # List
        list_res = list_files(self.test_dir)
        self.assertEqual(len(list_res.get("entries", [])), 1)
        self.assertEqual(list_res["entries"][0]["name"], "sample.txt")

    def test_code_runner(self):
        # Expression test
        res = execute_python_code("2 ** 10")
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("stdout"), "1024")

        # Multi-line statement test
        script = """
total = sum([i for i in range(1, 11)])
print(f"Total: {total}")
"""
        res2 = execute_python_code(script)
        self.assertTrue(res2.get("success"))
        self.assertEqual(res2.get("stdout"), "Total: 55")

        # Error handling
        res3 = execute_python_code("1 / 0")
        self.assertFalse(res3.get("success"))
        self.assertIn("ZeroDivisionError", res3.get("stderr", ""))

    def test_notes_tools(self):
        # Add note
        add_res = add_note(title="Meeting Notes", content="Discuss architecture with team", tags=["work"])
        self.assertTrue(add_res.get("success"))
        note_id = add_res["note"]["id"]

        # Search note
        search_res = search_notes("architecture")
        self.assertGreaterEqual(search_res["count"], 1)

        # List notes with tag
        list_res = list_notes(tag="work")
        self.assertGreaterEqual(list_res["count"], 1)

        # Delete note
        del_res = delete_note(note_id)
        self.assertTrue(del_res.get("success"))

    def test_system_info(self):
        info = get_system_info()
        self.assertIn("os", info)
        self.assertIn("current_time", info)
        self.assertIn("python_version", info)

    def test_tool_registry_dispatch(self):
        res = execute_tool("execute_python_code", {"code": "100 + 200"})
        self.assertEqual(res.get("stdout"), "300")

if __name__ == "__main__":
    unittest.main()
