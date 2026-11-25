import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


class BackgroundSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.home = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.home.cleanup)
        with patch.dict(os.environ, {"HOME": cls.home.name}), patch("nicegui.ui.run"):
            cls.app = runpy.run_path(str(Path(__file__).with_name("nicebiwi.py")))

    def test_existing_settings_default_to_yellow(self) -> None:
        settings = self.app["normalize_gui_settings"]({})
        self.assertEqual(settings["background_color"], "yellow")

    def test_selected_color_survives_save_reload_and_runtime_defaults(self) -> None:
        for color in ("blue", "grey", "yellow"):
            with self.subTest(color=color):
                settings = self.app["normalize_gui_settings"]({"background_color": color})
                self.app["save_gui_settings"](settings)
                self.app["initialize_gui_settings"]()
                self.assertEqual(self.app["state"]["params"]["background_color"], color)
                self.assertEqual(self.app["collect_persisted_settings_from_state"]()["background_color"], color)

    def test_unknown_color_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Invalid background color"):
            self.app["normalize_gui_settings"]({"background_color": "purple"})


if __name__ == "__main__":
    unittest.main()
