"""Template catalog: manifest schema, asset safety, hashing and admin lifecycle."""
from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from src.templates import builtin, catalog
from src.templates.slide_renderer import THEMES as RENDERER_THEMES

REPO_ROOT = Path(__file__).resolve().parents[1]


def _valid_manifest() -> dict:
    return builtin.build_manifest("academic-blue")


class TemplateCatalogSchemaTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_telegram_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        catalog.ensure_template_catalog_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_schema_creation_is_idempotent(self):
        catalog.ensure_template_catalog_schema(self.conn)
        catalog.ensure_template_catalog_schema(self.conn)
        self.conn.execute("SELECT * FROM template_packages").fetchall()


class ValidateManifestTests(unittest.TestCase):
    def test_well_formed_builtin_manifest_is_valid(self):
        errors = catalog.validate_manifest(_valid_manifest(), REPO_ROOT)
        self.assertEqual(errors, [])

    def test_builtin_theme_tokens_share_versioned_schema_and_fail_closed(self):
        required = {
            "schema_version", "bg_canvas", "bg_card", "bg_card_alt",
            "text_primary", "text_muted", "accent", "border",
            "font_family", "radius",
        }
        self.assertEqual(set(builtin._THEMES), {
            "academic-blue", "business-pro", "minimalist-light",
            "tech-cyan", "emerald-edu", "royal-indigo",
        })
        for theme_id in builtin._THEMES:
            with self.subTest(theme=theme_id):
                tokens = builtin.get_theme(theme_id)
                self.assertEqual(set(tokens), required)
                self.assertEqual(tokens["schema_version"], "1.0.0")
                self.assertEqual(catalog.get_theme(theme_id), tokens)
                self.assertEqual(len(tokens["bg_canvas"]), 6)
        with self.assertRaisesRegex(ValueError, "Noma"):
            builtin.get_theme("unknown-theme")
        with self.assertRaisesRegex(ValueError, "Noma"):
            catalog.get_theme("unknown-theme")

    def test_manifest_exports_complete_theme_tokens(self):
        manifest = builtin.build_manifest("academic-blue")
        tokens = manifest["theme_tokens"]
        self.assertEqual(tokens["schema_version"], "1.0.0")
        self.assertEqual(tokens["bg_canvas"], "1E3A8A")
        self.assertEqual(tokens["css_class"], "theme-academic-blue")
        for key in (
            "bg_canvas", "bg_card", "bg_card_alt", "text_primary",
            "text_muted", "accent", "border", "font_family", "radius",
        ):
            self.assertIn(key, tokens)

    def test_manifest_rejects_missing_or_invalid_theme_tokens(self):
        manifest = _valid_manifest()
        del manifest["theme_tokens"]["accent"]
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("accent" in error for error in errors))
        manifest = _valid_manifest()
        manifest["theme_tokens"]["bg_canvas"] = "#12"
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("bg_canvas" in error for error in errors))

    def test_every_builtin_theme_manifest_is_valid(self):
        for template_id in builtin._THEMES:
            manifest = builtin.build_manifest(template_id)
            errors = catalog.validate_manifest(manifest, REPO_ROOT)
            self.assertEqual(errors, [], msg=f"{template_id}: {errors}")

    def test_rejects_bad_template_id_and_version(self):
        manifest = _valid_manifest()
        manifest["template_id"] = "Not Valid!"
        manifest["version"] = "v1"
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("template_id" in e for e in errors))
        self.assertTrue(any("version" in e for e in errors))

    def test_rejects_path_traversal_asset(self):
        manifest = _valid_manifest()
        manifest["assets"]["evil"] = "../../../etc/passwd"
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("xavfli" in e or "noto'g'ri" in e for e in errors))

    def test_rejects_absolute_asset_path(self):
        manifest = _valid_manifest()
        manifest["assets"]["evil"] = "/etc/passwd"
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("evil" in e for e in errors))

    def test_rejects_missing_asset_file(self):
        manifest = _valid_manifest()
        manifest["assets"]["ghost"] = "New dizayn/src/static/css/does-not-exist.css"
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("topilmadi" in e for e in errors))

    def test_rejects_unknown_archetype(self):
        manifest = _valid_manifest()
        manifest["layout_catalog"] = [dict(manifest["layout_catalog"][0])]
        manifest["layout_catalog"][0]["archetype"] = "not-a-real-archetype"
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("archetype" in e for e in errors))

    def test_rejects_layout_without_repeat_policy_fields(self):
        manifest = _valid_manifest()
        manifest["layout_catalog"] = [dict(manifest["layout_catalog"][0])]
        manifest["layout_catalog"][0]["repeat_policy"] = {"min_gap": 1}
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("variant_group" in e for e in errors))

    def test_requires_coverage_or_explicit_fallback(self):
        manifest = _valid_manifest()
        manifest["layout_catalog"] = [
            entry for entry in manifest["layout_catalog"] if entry["archetype"] != "thanks"
        ]
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("thanks" in e for e in errors))
        manifest["fallbacks"] = {"thanks": "conclusion"}
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertEqual(errors, [])


class LayoutCompatibilityTests(unittest.TestCase):
    def test_builtin_manifest_has_stable_layout_ids_and_region_metadata(self):
        manifest = _valid_manifest()
        self.assertEqual(manifest["version"], "1.2.0")
        ids = [entry["layout_id"] for entry in manifest["layout_catalog"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(entry["regions"] for entry in manifest["layout_catalog"]))

    def test_resolves_semantic_archetype_to_manifest_layout_id(self):
        manifest = _valid_manifest()
        plans = [{
            "output_slide": 4,
            "selected_archetype": "comparison",
            "content_metrics": {"word_count": 40},
        }]
        resolved = catalog.resolve_layout_compatibility(manifest, plans)
        self.assertEqual(resolved[0]["layout_id"], "academic-blue:comparison:v1")
        self.assertEqual(resolved[0]["archetype"], "comparison")
        self.assertEqual(resolved[0]["overflow"], False)
        self.assertEqual(len(resolved[0]["regions"]), 2)

    def test_reports_capacity_overflow_without_silently_changing_layout(self):
        manifest = _valid_manifest()
        plans = [{
            "output_slide": 4,
            "selected_archetype": "comparison",
            "content_metrics": {"word_count": 90},
        }]
        resolved = catalog.resolve_layout_compatibility(manifest, plans)
        self.assertTrue(resolved[0]["overflow"])
        self.assertEqual(resolved[0]["layout_id"], "academic-blue:comparison:v1")
        self.assertEqual(resolved[0]["overflow_policy"], "report")

    def test_rejects_archetype_without_declared_template_layout(self):
        manifest = _valid_manifest()
        manifest["layout_catalog"] = [
            entry for entry in manifest["layout_catalog"]
            if entry["archetype"] != "comparison"
        ]
        plans = [{"output_slide": 4, "selected_archetype": "comparison"}]
        with self.assertRaisesRegex(ValueError, "mos template layout"):
            catalog.resolve_layout_compatibility(manifest, plans)

    def test_manifest_rejects_duplicate_layout_ids_and_invalid_capacity(self):
        manifest = _valid_manifest()
        manifest["layout_catalog"][1]["layout_id"] = manifest["layout_catalog"][0]["layout_id"]
        manifest["layout_catalog"][2]["capacity"]["max_total_words"] = 0
        errors = catalog.validate_manifest(manifest, REPO_ROOT)
        self.assertTrue(any("layout_id takrorlangan" in error for error in errors))
        self.assertTrue(any("max_total_words" in error for error in errors))


class ContentHashTests(unittest.TestCase):
    def test_hash_is_stable_for_identical_manifest(self):
        manifest = _valid_manifest()
        first = catalog.compute_content_hash(manifest, REPO_ROOT)
        second = catalog.compute_content_hash(_valid_manifest(), REPO_ROOT)
        self.assertEqual(first, second)

    def test_hash_changes_when_manifest_changes(self):
        manifest = _valid_manifest()
        original = catalog.compute_content_hash(manifest, REPO_ROOT)
        manifest["display_name"] = "Different Name"
        changed = catalog.compute_content_hash(manifest, REPO_ROOT)
        self.assertNotEqual(original, changed)


class PackageLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_telegram_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        catalog.ensure_template_catalog_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_register_invalid_package_is_rejected_without_writing_a_row(self):
        manifest = _valid_manifest()
        del manifest["license"]
        result = catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        self.assertFalse(result["ok"])
        self.assertTrue(result["errors"])
        count = self.conn.execute("SELECT COUNT(*) AS c FROM template_packages").fetchone()["c"]
        self.assertEqual(count, 0)

    def test_duplicate_template_version_is_rejected(self):
        manifest = _valid_manifest()
        first = catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        self.assertTrue(first["ok"])
        second = catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        self.assertFalse(second["ok"])
        self.assertTrue(any("allaqachon" in e for e in second["errors"]))

    def test_publish_then_unpublish_cycle_and_single_active_version(self):
        manifest = _valid_manifest()
        catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        self.assertEqual(catalog.active_template_ids(self.conn), set())

        published = catalog.publish_package(self.conn, "academic-blue", manifest["version"], admin_id=9)
        self.assertTrue(published["ok"])
        self.assertEqual(catalog.active_template_ids(self.conn), {"academic-blue"})

        next_manifest = dict(manifest, version="1.3.0")
        catalog.register_package(self.conn, next_manifest, REPO_ROOT, uploaded_by=1)
        catalog.publish_package(self.conn, "academic-blue", next_manifest["version"], admin_id=9)
        statuses = {
            row["version"]: row["status"]
            for row in catalog.list_packages(self.conn)
            if row["template_id"] == "academic-blue"
        }
        self.assertEqual(statuses, {manifest["version"]: "archived", "1.3.0": "active"})

        unpublished = catalog.unpublish_package(self.conn, "academic-blue", next_manifest["version"], admin_id=9)
        self.assertTrue(unpublished["ok"])
        self.assertEqual(catalog.active_template_ids(self.conn), set())

        again = catalog.unpublish_package(self.conn, "academic-blue", next_manifest["version"], admin_id=9)
        self.assertFalse(again["ok"])

    def test_catalog_only_lists_active_templates_when_filtered(self):
        manifest = _valid_manifest()
        catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        self.assertEqual(catalog.list_packages(self.conn, only_active=True), [])
        catalog.publish_package(self.conn, "academic-blue", manifest["version"], admin_id=9)
        active = catalog.list_packages(self.conn, only_active=True)
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["template_id"], "academic-blue")

    def test_get_active_manifest_round_trips(self):
        manifest = _valid_manifest()
        catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        self.assertIsNone(catalog.get_active_manifest(self.conn, "academic-blue"))
        catalog.publish_package(self.conn, "academic-blue", manifest["version"], admin_id=9)
        fetched = catalog.get_active_manifest(self.conn, "academic-blue")
        self.assertEqual(fetched["template_id"], "academic-blue")

    def test_every_state_change_is_audited(self):
        manifest = _valid_manifest()
        catalog.register_package(self.conn, manifest, REPO_ROOT, uploaded_by=1)
        catalog.publish_package(self.conn, "academic-blue", manifest["version"], admin_id=9)
        catalog.unpublish_package(self.conn, "academic-blue", manifest["version"], admin_id=9)
        actions = [
            row["action"] for row in
            self.conn.execute("SELECT action FROM audit_logs ORDER BY id").fetchall()
        ]
        self.assertEqual(actions, ["register", "publish", "unpublish"])


class SeedBuiltinTemplatesTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_telegram_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)

    def tearDown(self):
        self.conn.close()

    def test_seeding_activates_every_builtin_theme_without_problems(self):
        problems = builtin.seed_builtin_templates(self.conn, REPO_ROOT)
        self.assertEqual(problems, [])
        self.assertEqual(catalog.active_template_ids(self.conn), set(RENDERER_THEMES))

    def test_seeding_twice_is_idempotent(self):
        builtin.seed_builtin_templates(self.conn, REPO_ROOT)
        builtin.seed_builtin_templates(self.conn, REPO_ROOT)
        rows = catalog.list_packages(self.conn)
        self.assertEqual(len(rows), len(RENDERER_THEMES))
        self.assertEqual(catalog.active_template_ids(self.conn), set(RENDERER_THEMES))
        # No duplicate publish/register audit noise on the second run.
        audit_count = self.conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]
        self.assertEqual(audit_count, len(RENDERER_THEMES) * 2)  # register + publish, each once

    def test_unpublished_builtin_remains_unpublished_after_restart_seed(self):
        builtin.seed_builtin_templates(self.conn, REPO_ROOT)
        catalog.unpublish_package(
            self.conn, "academic-blue", builtin._PACKAGE_VERSION, admin_id=9
        )

        problems = builtin.seed_builtin_templates(self.conn, REPO_ROOT)

        self.assertEqual(problems, [])
        self.assertNotIn("academic-blue", catalog.active_template_ids(self.conn))



    def test_builtin_layout_catalog_matches_only_renderable_planner_archetypes(self):
        from universal_layout_engine import ARCHETYPES
        manifest = _valid_manifest()
        catalog_archetypes = {item["archetype"] for item in manifest["layout_catalog"]}
        self.assertEqual(catalog_archetypes, ARCHETYPES)
        for item in manifest["layout_catalog"]:
            self.assertEqual(
                sum(region["max_words"] for region in item["regions"]),
                item["capacity"]["max_total_words"],
            )

    def test_report_capacity_is_explicitly_marked_for_bounded_repair(self):
        manifest = _valid_manifest()
        plans = [{
            "output_slide": 4,
            "selected_archetype": "comparison",
            "content_metrics": {"word_count": 90},
        }]
        resolved = catalog.resolve_layout_compatibility(manifest, plans)
        self.assertTrue(resolved[0]["overflow"])
        self.assertTrue(resolved[0]["repair_required"])
        self.assertGreater(resolved[0]["capacity_ratio"], 1.0)

    def test_gamma_only_layout_names_are_not_catalog_archetypes(self):
        manifest = _valid_manifest()
        for unsupported in ("hero", "kpi_stats", "case_study", "conclusion_cta"):
            altered = dict(manifest)
            altered["layout_catalog"] = [dict(item) for item in manifest["layout_catalog"]]
            altered["layout_catalog"][0]["archetype"] = unsupported
            errors = catalog.validate_manifest(altered, REPO_ROOT)
            self.assertTrue(any("archetype" in error for error in errors))

if __name__ == "__main__":
    unittest.main()
