import json
import unittest

from app.adapters.cninfo_announcement_adapter import board_for_code, parse_announcements, parse_stock_map


class CninfoAdapterTests(unittest.TestCase):
    def test_board_mapping_and_dynamic_org_id(self):
        self.assertEqual((board_for_code("600519").column, board_for_code("600519").plate), ("sse", "sh"))
        self.assertEqual((board_for_code("000001").column, board_for_code("000001").plate), ("szse", "sz"))
        self.assertEqual((board_for_code("830799").column, board_for_code("830799").plate), ("szse", "bj"))
        mapping = parse_stock_map(json.dumps({"stockList": [{"code": "600519", "orgId": "gssh0600519", "zwjc": "贵州茅台"}]}))
        self.assertEqual(mapping["600519"]["org_id"], "gssh0600519")

    def test_announcement_rows_map_to_feed_records_with_pdf_url(self):
        rows = [{
            "secCode": "600519", "secName": "贵州茅台", "announcementTitle": "股东大会决议公告",
            "announcementTime": 1795795200000, "adjunctUrl": "finalpage/2026-11-28/123.PDF",
        }, {
            "secCode": "000001", "secName": "平安银行", "announcementTitle": "other",
            "announcementTime": 1795795200000, "adjunctUrl": "finalpage/other.PDF",
        }]
        items = parse_announcements({"announcements": rows}, "600519", limit=15)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source, "cninfo_announcement")
        self.assertEqual(items[0].url, "https://static.cninfo.com.cn/finalpage/2026-11-28/123.PDF")
        self.assertIn("公司：贵州茅台", items[0].raw_content)


if __name__ == "__main__":
    unittest.main()
