import tempfile
from pathlib import Path
import unittest
from app.config import ConfigManager, DEFAULT_CONFIG


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.json"
        self.cfg = ConfigManager(self.config_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_default_values(self):
        self.assertEqual(self.cfg.get("language"), "fa-IR")
        self.assertEqual(self.cfg.get("hotkey"), "ctrl+alt+v")
        self.assertTrue(self.cfg.get("enable_persian_punctuation"))
        self.assertTrue(self.cfg.get("enable_half_space"))

    def test_set_and_get(self):
        self.cfg.set("language", "en-US")
        self.assertEqual(self.cfg.get("language"), "en-US")
        # Ensure it persists to disk
        reloaded = ConfigManager(self.config_path)
        self.assertEqual(reloaded.get("language"), "en-US")


if __name__ == "__main__":
    unittest.main()
