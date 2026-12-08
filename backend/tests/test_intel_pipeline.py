import json
import tempfile
import unittest
from pathlib import Path

from app.adapters.eastmoney_news_adapter import parse_response
from app.services.intel_cleaner import clean_text, make_content_hash, prepare_items
from app.services.intel_store import IntelStore


class IntelPipelineTests(unittest.TestCase):
    def test_cleaner_strips_markup_boilerplate_and_collapses_whitespace(self):
        self.assertEqual(
            clean_text("<p>正文&nbsp;内容</p><script>bad()</script><p>（文章来源：测试站）</p>免责声明：不构成投资建议"),
            "正文 内容",
        )

    def test_hash_uses_normalized_code_title_and_publication_day(self):
        first = make_content_hash("SH600519", " 贵州茅台 ", "2026-12-04 09:31:01")
        second = make_content_hash("600519.SH", "贵州茅台", "2026-12-04 18:00")
        self.assertEqual(first, second)

    def test_snapshot_import_preserves_raw_and_clean_content_and_is_idempotent(self):
        snapshot = Path(__file__).resolve().parents[1] / "data" / "sample_raw.json"
        text = snapshot.read_text(encoding="utf-8")
        payload = text[text.index("(") + 1:text.rindex(")")]
        records = json.loads(payload)["result"]["cmsArticleWebOld"]
        items = parse_response(text, "600519", limit=15)
        prepared = prepare_items(items)
        self.assertGreaterEqual(len(prepared), 10)
        self.assertEqual(prepared[0]["raw_content"], records[0]["content"])
        self.assertTrue(prepared[0]["clean_content"])
        self.assertNotIn("<", prepared[0]["clean_content"])
        with tempfile.TemporaryDirectory() as temp_dir:
            store = IntelStore(Path(temp_dir) / "intel.db")
            self.assertEqual(store.insert_items(prepared), (len(prepared), 0))
            self.assertEqual(store.insert_items(prepared), (0, len(prepared)))
            stored = store.list_items("600519")
            self.assertEqual(len(stored), len(prepared))
            self.assertEqual(stored[0]["raw_content"], prepared[0]["raw_content"])
            self.assertEqual(stored[0]["clean_content"], prepared[0]["clean_content"])


if __name__ == "__main__":
    unittest.main()
