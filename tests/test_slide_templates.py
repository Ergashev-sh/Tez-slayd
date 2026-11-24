import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "slide_templates"


class SlideTemplatePrototypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.css = (ROOT / "styles.css").read_text(encoding="utf-8")
        cls.js = (ROOT / "app.js").read_text(encoding="utf-8")
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_all_assets_are_linked(self):
        self.assertIn('href="styles.css"', self.html)
        self.assertIn('src="app.js"', self.html)

    def test_single_maximalism_theme_definition(self):
        match = re.search(r"const themes=\[(.*?)\];", self.js, re.S)
        self.assertIsNotNone(match)
        theme_entries = re.findall(r'\["[a-z]+","[^"]+"', match.group(1))
        self.assertEqual(len(theme_entries), 1)
        self.assertIn('["academic","Maximalism"', match.group(1))
        for theme_id in re.findall(r'\["([a-z]+)","', match.group(1)):
            self.assertIn(f".theme-{theme_id}", self.css)

    def test_twenty_slide_content_structure(self):
        topics = re.search(r"const topics=\[(.*?)\];", self.js, re.S)
        self.assertIsNotNone(topics)
        self.assertEqual(len(re.findall(r'"[^"]+"', topics.group(1))), 14)
        self.assertIn('content.push(["Xulosa"', self.js)
        self.assertIn('["Manbalar"', self.js)
        self.assertIn('["Rahmat"', self.js)
        self.assertIn("20 slayd tarkibi", self.readme)
        self.assertIn("4–17 asosiy mazmun", self.readme)

    def test_navigation_and_responsive_layout_exist(self):
        for selector in ('id="prev"', 'id="next"', 'id="track"', 'id="full"'):
            self.assertIn(selector, self.html)
        self.assertIn("@media(max-width:850px)", self.css)
        self.assertIn("ArrowRight", self.js)
        self.assertIn("ArrowLeft", self.js)


if __name__ == "__main__":
    unittest.main()
