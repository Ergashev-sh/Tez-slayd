"""Unit tests for the AI presentation content contract."""
import unittest

from src.ai.content_contract import ContractError, LAYOUT_ARCHETYPES, validate_presentation
from universal_layout_engine import ARCHETYPES


def make_payload(count=10):
    slides = []
    for index in range(count):
        fixed_roles = {
            0: "cover", 1: "agenda", 2: "introduction",
            count - 3: "conclusion", count - 2: "references", count - 1: "thanks",
        }
        role = fixed_roles.get(index, "concept")
        slides.append({
            "slide_id": f"slide-{index + 1}",
            "role": role,
            "title": f"Slayd mavzusi {index + 1}",
            "key_message": f"{index + 1}-slaydning asosiy fikri.",
            "body_blocks": [{"type": "paragraph", "text": "Tekshiruv uchun namunaviy matn."}],
            "visual_intent": "none",
            "visual_data": None,
            "layout_intent": {"semantic_archetype": "title" if index == 0 else "single_focus"},
            "speaker_notes": "",
        })
    return {
        "schema_version": "1.0",
        "language": "uz-Latn",
        "topic": "Axborot tizimlari",
        "slide_count": count,
        "title": "Axborot tizimlari asoslari",
        "audience_level": "Talabalar",
        "slides": slides,
        "sources": [{
            "title": "Python documentation",
            "url": "https://docs.python.org/3/",
            "publisher": "Python Software Foundation",
        }],
    }


class ContentContractTests(unittest.TestCase):
    def test_valid_payload_for_supported_boundaries(self):
        for count in (10, 12, 17, 20, 25, 30):
            with self.subTest(slide_count=count):
                result = validate_presentation(make_payload(count), expected_slide_count=count)
                self.assertEqual(result["slide_count"], count)
                self.assertEqual(len(result["slides"]), count)
                self.assertEqual(result["language"], "uz-Latn")

    def test_rejects_slide_count_mismatch(self):
        with self.assertRaises(ContractError):
            validate_presentation(make_payload(10), expected_slide_count=12)

    def test_rejects_missing_fixed_slide_role(self):
        payload = make_payload()
        payload["slides"][-2]["role"] = "concept"
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_duplicate_slide_ids(self):
        payload = make_payload()
        payload["slides"][1]["slide_id"] = payload["slides"][0]["slide_id"]
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_duplicate_titles(self):
        payload = make_payload()
        payload["slides"][1]["title"] = payload["slides"][0]["title"]
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_unsupported_layout_archetype(self):
        payload = make_payload()
        payload["slides"][0]["layout_intent"]["semantic_archetype"] = "invented-layout"
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_invalid_reference_url(self):
        payload = make_payload()
        payload["sources"][0]["url"] = "javascript:alert(1)"
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_non_rectangular_table(self):
        payload = make_payload()
        payload["slides"][1]["body_blocks"] = [{
            "type": "table",
            "headers": ["A", "B"],
            "rows": [["faqat bitta ustun"]],
        }]
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_malformed_enum_types_without_crashing(self):
        for field, value in (("role", []), ("visual_intent", {})):
            payload = make_payload()
            payload["slides"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ContractError):
                validate_presentation(payload)
        payload = make_payload()
        payload["slides"][0]["layout_intent"]["semantic_archetype"] = []
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_rejects_boolean_slide_count(self):
        payload = make_payload()
        payload["slide_count"] = True
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_drops_unknown_top_level_fields(self):
        payload = make_payload()
        payload["untrusted_extra"] = "<script>alert(1)</script>"
        result = validate_presentation(payload)
        self.assertNotIn("untrusted_extra", result)

    def test_layout_archetypes_match_the_production_planner(self):
        self.assertEqual(LAYOUT_ARCHETYPES, frozenset(ARCHETYPES))

    def test_validates_chart_data_and_rejects_boolean_values(self):
        payload = make_payload()
        payload["slides"][3]["visual_intent"] = "chart"
        payload["slides"][3]["visual_data"] = {
            "values": [{"label": "A", "value": 10}, {"label": "B", "value": 20}]
        }
        self.assertEqual(
            validate_presentation(payload)["slides"][3]["visual_data"]["values"][1]["value"],
            20,
        )
        payload["slides"][3]["visual_data"]["values"][0]["value"] = True
        with self.assertRaises(ContractError):
            validate_presentation(payload)
        payload["slides"][3]["visual_data"]["values"][0]["value"] = 10 ** 400
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_validates_comparison_requires_exactly_two_sides(self):
        payload = make_payload()
        payload["slides"][3]["visual_intent"] = "comparison"
        payload["slides"][3]["visual_data"] = {
            "comparison_sides": [{"title": "A"}, {"title": "B"}]
        }
        validate_presentation(payload)
        payload["slides"][3]["visual_data"]["comparison_sides"].append({"title": "C"})
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_validates_table_rows_against_headers(self):
        payload = make_payload()
        payload["slides"][3]["visual_intent"] = "table"
        payload["slides"][3]["visual_data"] = {
            "headers": ["Yil", "Qiymat"],
            "rows": [["2024", "10"], ["2025", "12"]],
        }
        validate_presentation(payload)
        payload["slides"][3]["visual_data"]["rows"][1] = ["2025"]
        with self.assertRaises(ContractError):
            validate_presentation(payload)

    def test_visual_data_is_normalized_and_unknown_nested_fields_are_dropped(self):
        payload = make_payload()
        payload["slides"][3]["visual_intent"] = "image"
        payload["slides"][3]["visual_data"] = {
            "image_alt": "Talabalar laboratoriyada ishlamoqda",
            "untrusted": "<script>bad()</script>",
        }
        result = validate_presentation(payload)
        self.assertEqual(
            result["slides"][3]["visual_data"],
            {"image_alt": "Talabalar laboratoriyada ishlamoqda"},
        )



    def test_gamma_semantic_layouts_normalize_to_renderable_catalog_archetypes(self):
        mapping = {
            "cover": "title", "split_image": "visual_story",
            "bento_3": "single_focus", "bento_4": "two_column",
            "timeline_steps": "timeline", "big_stats": "chart",
            "comparison": "comparison", "chart_insight": "chart",
        }
        for semantic, expected in mapping.items():
            payload = make_payload()
            payload["slides"][3]["layout_intent"]["semantic_archetype"] = semantic
            if semantic == "split_image":
                payload["slides"][3]["visual_intent"] = "image"
                payload["slides"][3]["visual_data"] = {"image_alt": "Taqdimot rasmi"}
            elif semantic == "timeline_steps":
                payload["slides"][3]["visual_intent"] = "timeline"
                payload["slides"][3]["visual_data"] = {
                    "events": [{"title": "Birinchi bosqich"}, {"title": "Ikkinchi bosqich"}]
                }
            elif semantic == "comparison":
                payload["slides"][3]["visual_intent"] = "comparison"
                payload["slides"][3]["visual_data"] = {
                    "comparison_sides": [{"title": "A"}, {"title": "B"}]
                }
            elif semantic in {"big_stats", "chart_insight"}:
                payload["slides"][3]["visual_intent"] = "chart"
                payload["slides"][3]["visual_data"] = {
                    "values": [{"label": "A", "value": 10}, {"label": "B", "value": 12}]
                }
            result = validate_presentation(payload)
            self.assertEqual(
                result["slides"][3]["layout_intent"]["semantic_archetype"], expected
            )

    def test_unknown_or_unrenderable_archetype_fails_closed(self):
        for archetype in ("hero", "kpi_stats", "case_study", "conclusion_cta", "unknown"):
            payload = make_payload()
            payload["slides"][3]["layout_intent"]["semantic_archetype"] = archetype
            with self.subTest(archetype=archetype), self.assertRaises(ContractError):
                validate_presentation(payload)

    def test_image_contract_keeps_only_alt_descriptor(self):
        payload = make_payload()
        payload["slides"][3]["visual_intent"] = "image"
        payload["slides"][3]["visual_data"] = {
            "image_alt": "Laboratoriyada tajriba",
            "image_url": "https://example.com/image.jpg",
            "url": "https://example.com/image.jpg",
        }
        result = validate_presentation(payload)
        self.assertEqual(
            result["slides"][3]["visual_data"],
            {"image_alt": "Laboratoriyada tajriba"},
        )

    def test_gamma_layout_cards_and_image_query_are_optional_and_normalized(self):
        payload = make_payload()
        slide = payload["slides"][3]
        slide["layout_type"] = "bento_grid"
        slide["layout_intent"] = {"semantic_archetype": "bento_grid"}
        slide["cards"] = [
            {"icon": "📊", "heading": "Ma’lumotlar bazasi", "body": "Ma’lumotlar bazasi foydalanuvchi so‘rovlarini tartiblaydi, saqlaydi va indekslar yordamida kerakli yozuvlarni tez topishga imkon beradi."},
            {"icon": "⚙️", "heading": "Qayta ishlash", "body": "Server so‘rovni qabul qiladi, biznes qoidalarini tekshiradi va natijani foydalanuvchiga yagona formatda xavfsiz tarzda qaytaradi."},
            {"icon": "🔒", "heading": "Kirish nazorati", "body": "Ruxsatlar foydalanuvchining rolini tekshiradi, maxfiy yozuvlarni himoyalaydi va ruxsatsiz amallarni bajarilishidan oldin har bir so‘rov uchun to‘xtatadi."},
        ]
        result = validate_presentation(payload)
        self.assertEqual(result["slides"][3]["layout_type"], "bento_grid")
        self.assertEqual(len(result["slides"][3]["cards"]), 3)
        self.assertEqual(result["slides"][3]["layout_intent"]["semantic_archetype"], "two_column")

    def test_gamma_image_layout_accepts_english_two_to_four_word_query(self):
        payload = make_payload()
        slide = payload["slides"][3]
        slide["layout_type"] = "split_image_text"
        slide["layout_intent"] = {"semantic_archetype": "split_image_text"}
        slide["visual_intent"] = "image"
        slide["visual_data"] = {"image_alt": "Laboratoriya tajribasi"}
        slide["body_blocks"] = [{
            "type": "bullets",
            "items": [
                "Namuna steril idishga olinadi va laboratoriya tekshiruviga tayyorlanadi.",
                "Asboblar kimyoviy tarkibni o‘lchab, natijalarni standart ko‘rsatkichlar bilan solishtiradi.",
                "Mutaxassis aniqlangan og‘ishlarni izohlab, xavfsiz amaliy tavsiyalarni shakllantiradi.",
            ],
        }]
        slide["image_query"] = "modern chemistry laboratory"
        result = validate_presentation(payload)
        self.assertEqual(result["slides"][3]["image_query"], "modern chemistry laboratory")
        self.assertEqual(result["slides"][3]["layout_intent"]["semantic_archetype"], "visual_story")

    def test_gamma_image_query_rejects_invalid_word_count_or_non_english(self):
        for query in ("success", "sun’iy intellekt laboratoriyasi"):
            payload = make_payload()
            payload["slides"][3]["image_query"] = query
            with self.subTest(query=query), self.assertRaises(ContractError):
                validate_presentation(payload)


if __name__ == "__main__":
    unittest.main()
