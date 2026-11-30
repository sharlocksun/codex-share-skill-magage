from __future__ import annotations

import json
import shutil
import stat
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock
from uuid import uuid4

import app
import codex_files
import skill_manager as skills


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.gettempdir()) / f"codex-skill-manager-test-{uuid4().hex}"
        self.home = self.base / "Codex 测试"
        self.user = self.base / "当前用户"
        self.shared = self.user / ".agents" / "skills"
        self.home.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.base)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(Path, "home", return_value=self.user).start()
        self.config = self.home / "config.toml"
        self.config.write_bytes(b'# keep me\r\nmodel = "test"\r\n')

    def skill(self, root: Path, name: str) -> Path:
        path = root / name / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'---\nname: {name}\ndescription: |-\n  第一行\n  第二行\n---\n', encoding="utf-8")
        return path

    def snapshot(self):
        return skills.list_skills(str(self.home))

    def test_cli_uses_explicit_home_then_environment_then_default(self):
        output = self.base / "扫描结果.json"
        self.skill(self.home / "skills", "demo")
        with mock.patch.dict("os.environ", {"CODEX_HOME": str(self.home)}):
            self.assertEqual(codex_files.codex_home_from(), self.home)
            self.assertEqual(codex_files.codex_home_from(str(self.user)), self.user)
            self.assertEqual(app.main(["--scan-json", str(output)]), 0)
        with mock.patch.dict("os.environ", {"CODEX_HOME": ""}):
            self.assertEqual(codex_files.codex_home_from(), self.user / ".codex")
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["personal_count"], 1)
        self.assertFalse((self.home / ".skill-manager.lock").exists())

    def test_scans_both_personal_roots_system_and_nested_plugins(self):
        local = self.skill(self.home / "skills", "same-name")
        shared = self.skill(self.shared, "same-name")
        system = self.skill(self.home / "skills" / ".system", "built-in")
        plugin = self.skill(self.home / "plugins" / "cache" / "vendor" / "tool" / "v1" / "skills", "plugin")
        self.skill(self.home / "skills" / ".hidden", "ignore")
        result = self.snapshot()
        self.assertTrue(result["ok"])
        self.assertEqual((result["personal_count"], result["official_count"]), (2, 2))
        items = {Path(i["path"]): i for i in result["skills"]}
        self.assertEqual(set(items), {local, shared, system, plugin})
        self.assertEqual(items[shared]["location"], "共享技能目录")
        self.assertEqual(items[local]["description"], "第一行\n第二行")
        self.assertTrue(all(not items[p]["deletable"] for p in (system, plugin)))

    def test_switch_scope_by_path_preserves_bom_crlf_and_other_settings(self):
        local = self.skill(self.home / "skills", "same-name")
        shared = self.skill(self.shared, "same-name")
        start = b'\xef\xbb\xbf# keep me\r\nmodel = "test"\r\n[other]\r\nenabled = true'
        self.config.write_bytes(start)
        self.assertTrue(skills.set_enabled(str(shared), False, str(self.home))["ok"])
        cfg = self.config.read_bytes()
        self.assertTrue(cfg.startswith(start + b"\r\n"))
        self.assertNotIn(b"\n", cfg.replace(b"\r\n", b""))
        self.assertEqual({Path(i["path"]): i["enabled"] for i in self.snapshot()["skills"]},
                         {local: True, shared: False})
        self.assertTrue(skills.set_enabled(str(shared), True, str(self.home))["ok"])
        self.assertTrue(all(i["enabled"] for i in self.snapshot()["skills"]))

    def test_switch_existing_relative_config_without_trailing_newline(self):
        local = self.skill(self.home / "skills", "demo")
        self.config.write_text('[[skills.config]]\npath = "skills/demo/SKILL.md"', encoding="utf-8")
        result = skills.set_enabled(str(local), False, str(self.home))
        self.assertTrue(result["ok"], result)
        entries = tomllib.loads(self.config.read_text(encoding="utf-8"))["skills"]["config"]
        self.assertEqual(entries, [{"path": "skills/demo/SKILL.md", "enabled": False}])

    def test_group_can_span_official_and_personal_categories(self):
        personal = self.skill(self.shared, "reverse-engineer-anything")
        official = self.skill(self.home / "skills" / ".system", "built-in")
        items = self.snapshot()["skills"]
        self.assertEqual(next(i for i in items if i["id"] == "reverse-engineer-anything")["groups"], [])
        paths = [str(personal), str(official)]
        self.assertTrue(skills.assign_group(paths, "联合组", str(self.home))["ok"])
        result = skills.set_group_enabled("联合组", False, str(self.home))
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["count"], 2)
        self.assertTrue(all(not i["enabled"] for i in self.snapshot()["skills"]))
        self.assertTrue(skills.edit_group("rename", "联合组", new_name="改名组", codex_dir=str(self.home))["ok"])
        self.assertTrue(skills.edit_group("delete", "改名组", codex_dir=str(self.home))["ok"])
        items = self.snapshot()["skills"]
        self.assertTrue(all(not i["enabled"] and "改名组" not in i["groups"] for i in items))

    def test_group_recovers_v1_and_v2_case_collisions_without_creating_rea(self):
        first = self.skill(self.home / "skills", "demo")
        rea = self.skill(self.shared, "reverse-engineer-anything")
        path = self.home / skills.GROUPS_FILE
        legacy = {
            1: {"assignments": {str(first): "rea", str(rea): "REA"}},
            2: {"groups": {"rea": {"members": [str(first)]}, "REA": {"members": [str(rea)],
                                                                         "automatic": "REA"}}},
        }
        for version, data in legacy.items():
            with self.subTest(version=version):
                path.write_text(json.dumps({"version": version, **data}), encoding="utf-8")
                before = path.read_bytes()
                snapshot = self.snapshot()
                self.assertIsNone(snapshot["group_warning"])
                self.assertEqual({g["name"]: g["count"] for g in snapshot["groups"]}, {"rea": 2})
                self.assertEqual(path.read_bytes(), before)
                self.assertTrue(skills.edit_group("create", "new", codex_dir=str(self.home))["ok"])
                saved = json.loads(path.read_text(encoding="utf-8"))["groups"]
                self.assertEqual(set(saved), {"rea", "new"})

    def test_saved_rea_rule_retains_members_and_explicit_exclusions(self):
        rea = self.skill(self.shared, "reverse-engineer-anything")
        ordinary = self.skill(self.home / "skills", "ordinary")
        path = self.home / skills.GROUPS_FILE
        saved = {"version": 2, "groups": {
            "REA": {"members": [], "excluded": []},
            "renamed": {"members": [], "excluded": [], "automatic": "REA"},
        }}
        path.write_text(json.dumps(saved), encoding="utf-8")
        before = path.read_bytes()
        counts = {g["name"]: g["count"] for g in self.snapshot()["groups"]}
        self.assertEqual(counts, {"REA": 0, "renamed": 1})
        self.assertEqual(path.read_bytes(), before)
        removed = skills.edit_group("remove", "renamed", [str(rea), str(ordinary)], codex_dir=str(self.home))
        self.assertTrue(removed["ok"])
        self.assertIn("移除 1 个", removed["message"])
        groups = skills.skill_groups.load(self.home)["groups"]
        self.assertEqual(groups["renamed"]["excluded"], [skills.skill_groups.path_key(rea)])
        self.assertFalse(any(g["count"] for g in self.snapshot()["groups"]))
        self.assertTrue(skills.assign_group([str(rea)], "renamed", str(self.home))["ok"])
        self.assertEqual({g["name"]: g["count"] for g in self.snapshot()["groups"]},
                         {"REA": 0, "renamed": 1})

    def test_discover_nested_skill_without_following_or_deleting_alias(self):
        local = self.skill(self.home / "skills" / "category", "nested")
        self.skill(local.parent / "internal", "not-an-independent-skill")
        readonly = self.skill(self.shared, "linked")
        original = codex_files._is_reparse_point
        with mock.patch.object(codex_files, "_is_reparse_point",
                               side_effect=lambda p: p == readonly.parent or original(p)):
            records = {item["id"]: item for item in self.snapshot()["skills"]}
            self.assertEqual(set(records), {"nested", "linked"})
            self.assertTrue(records["nested"]["deletable"])
            self.assertFalse(records["linked"]["deletable"])
            self.assertFalse(skills.delete_skill(str(readonly), str(self.home))["ok"])
            self.assertFalse(skills.set_enabled(str(readonly), False, str(self.home))["ok"])
            self.assertTrue(skills.delete_skill(str(local), str(self.home))["ok"])
        self.assertTrue(local.parent.parent.is_dir())
        self.assertTrue(readonly.is_file())

    def test_missing_config_can_be_created_by_single_or_group_toggle(self):
        target = self.skill(self.shared, "demo")
        self.config.unlink()
        self.assertTrue(self.snapshot()["config_warning"])
        self.assertTrue(skills.set_enabled(str(target), False, str(self.home))["ok"])
        self.assertFalse(self.snapshot()["skills"][0]["enabled"])
        self.config.unlink()
        self.assertTrue(skills.assign_group([str(target)], "test", str(self.home))["ok"])
        self.assertTrue(skills.set_group_enabled("test", False, str(self.home))["ok"])
        self.assertFalse(self.snapshot()["skills"][0]["enabled"])

    def test_linked_config_warns_and_leaves_status_unknown(self):
        target = self.skill(self.home / "skills", "demo")
        original = codex_files._is_reparse_point
        before = self.config.read_bytes()
        with mock.patch.object(codex_files, "_is_reparse_point",
                               side_effect=lambda p: p == self.config or original(p)):
            snap = self.snapshot()
            self.assertTrue(snap["config_warning"])
            self.assertIsNone(snap["skills"][0]["enabled"])
            self.assertFalse(skills.set_enabled(str(target), False, str(self.home))["ok"])
            self.assertFalse(skills.delete_skill(str(target), str(self.home))["ok"])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertTrue(target.is_file())

    def test_name_rule_and_later_path_override_preserve_other_matches(self):
        local = self.skill(self.home / "skills", "same")
        shared = self.skill(self.shared, "same")
        source = ('[skills]\nconfig = [\n'
                  '  { path = "skills/same/SKILL.md", enabled = true }, # first\n'
                  '  { name = "same", enabled = false } # all matching\n]\n')
        self.config.write_text(source, encoding="utf-8")
        self.assertTrue(all(not item["enabled"] for item in self.snapshot()["skills"]))
        self.assertTrue(skills.set_enabled(str(local), True, str(self.home))["ok"])
        states = {Path(item["path"]): item["enabled"] for item in self.snapshot()["skills"]}
        self.assertEqual(states, {local: True, shared: False})
        self.assertTrue(skills.delete_skill(str(local), str(self.home))["ok"])
        final = self.config.read_text(encoding="utf-8")
        self.assertIn("# all matching", final)
        self.assertEqual(tomllib.loads(final)["skills"]["config"], [{"name": "same", "enabled": False}])

    def test_static_empty_array_and_quoted_table_with_bracket(self):
        local = self.skill(self.home / "skills", "demo")
        untouched = '# service heading\n[mcp_servers."a]b"]\ncommand = "test"\n'
        self.config.write_text("[skills]\nconfig = []\n" + untouched, encoding="utf-8")
        self.assertTrue(skills.set_enabled(str(local), False, str(self.home))["ok"])
        self.assertTrue(skills.set_enabled(str(local), True, str(self.home))["ok"])
        self.config.write_text('[[ "skills".config ]]\npath = "skills/demo/SKILL.md"\nenabled = false\n'
                               '\n' + untouched, encoding="utf-8")
        self.assertTrue(skills.delete_skill(str(local), str(self.home))["ok"])
        self.assertTrue(self.config.read_text(encoding="utf-8").endswith(untouched))

    def test_batch_config_preflight_blocks_all_deletions(self):
        first = self.skill(self.home / "skills", "first")
        second = self.skill(self.home / "skills", "second")
        before = b'skills = { config = [{ path = "skills/second/SKILL.md", enabled = false }] }\r\n'
        self.config.write_bytes(before)
        result = skills.delete_skills([str(first), str(second)], str(self.home))
        self.assertFalse(result["started"], result)
        self.assertTrue(first.is_file() and second.is_file())
        self.assertEqual(self.config.read_bytes(), before)

    @unittest.skipUnless(sys.platform == "win32", "Windows read-only attribute")
    def test_deletion_retries_on_windows_readonly_file(self):
        target = self.skill(self.home / "skills", "demo")
        readonly = target.parent / "read-only"
        readonly.write_text("fixture", encoding="utf-8")
        readonly.chmod(stat.S_IREAD)
        try:
            self.assertTrue(skills.delete_skill(str(target), str(self.home))["ok"])
            self.assertFalse(target.parent.exists())
        finally:
            if readonly.exists():
                readonly.chmod(stat.S_IWRITE)

    @unittest.skipUnless(sys.platform == "win32", "Windows read-only attribute")
    def test_deletion_retries_on_windows_readonly_directory(self):
        target = self.skill(self.home / "skills", "demo")
        readonly = target.parent / "read-only-dir"
        readonly.mkdir()
        (readonly / "child.txt").write_text("fixture", encoding="utf-8")
        readonly.chmod(stat.S_IREAD)
        try:
            self.assertTrue(readonly.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)
            result = skills.delete_skill(str(target), str(self.home))
            self.assertTrue(result["ok"], result)
            self.assertFalse(target.parent.exists())
        finally:
            if readonly.exists():
                readonly.chmod(stat.S_IWRITE)

    def test_valid_multiline_frontmatter(self):
        from skill_metadata import parse_frontmatter
        plain = "---\nname: test\ndescription: First line\n  second line\n---\n"
        quoted = '---\nname: test\ndescription: "First line\n  second line"\n---\n'
        for document in (plain, quoted):
            self.assertEqual(parse_frontmatter(document)["description"], "First line second line")

    def test_legacy_frontmatter_preserves_description_and_config_name_selector(self):
        target = self.skill(self.home / "skills", "folder-name")
        target.write_text('---\nname: configured-name\ndescription: A tool. Trigger: sample, example\n'
                          'metadata:\n  name: nested-ignored\n---\n', encoding="utf-8")
        self.config.write_text('[[skills.config]]\nname = "configured-name"\nenabled = false\n',
                               encoding="utf-8")
        skill = self.snapshot()["skills"][0]
        self.assertEqual(skill["name"], "configured-name")
        self.assertEqual(skill["description"], "A tool. Trigger: sample, example")
        self.assertFalse(skill["enabled"])

    def test_fallback_still_uses_multiline_yaml_for_well_formed_fields(self):
        from skill_metadata import parse_frontmatter
        document = "---\nname: label: suffix\ndescription: >-\n  first line\n  second line\n---\n"
        self.assertEqual(parse_frontmatter(document), {"name": "label: suffix", "description": "first line second line"})

    def test_deletion_removes_only_personal_skill_and_its_switch(self):
        personal = self.skill(self.home / "skills", "demo")
        official = self.skill(self.home / "skills" / ".system", "built-in")
        extra = personal.parent / "资料.txt"
        extra.write_text("test", encoding="utf-8")
        for path in (personal, official):
            self.assertTrue(skills.set_enabled(str(path), False, str(self.home))["ok"])
        self.assertFalse(skills.delete_skill(str(official), str(self.home))["ok"])
        result = skills.delete_skill(str(personal), str(self.home))
        self.assertTrue(result["ok"], result)
        self.assertFalse(personal.parent.exists())
        self.assertTrue(official.is_file())
        entries = tomllib.loads(self.config.read_text(encoding="utf-8"))["skills"]["config"]
        self.assertEqual(entries, [{"path": str(official), "enabled": False}])

    def test_batch_delete_keeps_groups_and_unselected_members(self):
        first = self.skill(self.home / "skills", "first")
        second = self.skill(self.shared, "second")
        keep = self.skill(self.home / "skills", "keep")
        for path in (first, second, keep):
            self.assertTrue(skills.set_enabled(str(path), False, str(self.home))["ok"])
        self.assertTrue(skills.assign_group([str(first), str(second), str(keep)], "分组甲", str(self.home))["ok"])
        self.assertTrue(skills.assign_group([str(first)], "分组乙", str(self.home))["ok"])
        result = skills.delete_skills([str(first), str(second), str(first)], str(self.home))
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["deleted_count"], 2)
        self.assertFalse(first.parent.exists())
        self.assertFalse(second.parent.exists())
        self.assertTrue(keep.is_file())
        entries = tomllib.loads(self.config.read_text(encoding="utf-8"))["skills"]["config"]
        self.assertEqual(entries, [{"path": str(keep), "enabled": False}])
        snapshot = self.snapshot()
        self.assertIsNone(snapshot["group_warning"])
        self.assertEqual(snapshot["skills"][0]["groups"], ["分组甲"])
        self.assertEqual({g["name"]: g["count"] for g in snapshot["groups"]}, {"分组甲": 1, "分组乙": 0})
        self.skill(self.home / "skills", "first")
        self.assertEqual(next(item for item in self.snapshot()["skills"] if item["id"] == "first")["groups"], [])

    def test_batch_validates_whole_selection_before_deleting(self):
        personal = self.skill(self.home / "skills", "personal")
        official = self.skill(self.home / "skills" / ".system", "built-in")
        before = self.config.read_bytes()
        result = skills.delete_skills([str(personal), str(official)], str(self.home))
        self.assertFalse(result["ok"])
        self.assertEqual(result["deleted_count"], 0)
        self.assertTrue(personal.is_file() and official.is_file())
        self.assertEqual(self.config.read_bytes(), before)

    def test_batch_reports_partial_filesystem_failure(self):
        first = self.skill(self.home / "skills", "first")
        locked = self.skill(self.home / "skills", "locked")
        remove = shutil.rmtree

        def simulated_remove(path, **options):
            if path == locked.parent:
                raise PermissionError("locked")
            remove(path, **options)

        with mock.patch.object(skills.shutil, "rmtree", side_effect=simulated_remove):
            result = skills.delete_skills([str(first), str(locked)], str(self.home))
        self.assertFalse(result["ok"])
        self.assertEqual(result["deleted_count"], 1)
        self.assertEqual([item["ok"] for item in result["results"]], [True, False])
        self.assertFalse(first.exists())
        self.assertTrue(locked.exists())

    def test_bad_config_prevents_switch_and_delete(self):
        personal = self.skill(self.home / "skills", "demo")
        original = b"model = ["
        self.config.write_bytes(original)
        self.assertTrue(self.snapshot()["config_warning"])
        self.assertFalse(skills.set_enabled(str(personal), False, str(self.home))["ok"])
        self.assertFalse(skills.delete_skill(str(personal), str(self.home))["ok"])
        self.assertEqual(self.config.read_bytes(), original)
        self.assertTrue(personal.is_file())

    def test_toml_table_lookalike_in_string_is_not_a_switch(self):
        personal = self.skill(self.home / "skills", "demo")
        original = 'notes = """\n[[skills.config]]\npath = "skills/demo/SKILL.md"\nenabled = false\n[fake]\n"""\n'
        self.config.write_text(original, encoding="utf-8", newline="")
        self.assertTrue(self.snapshot()["skills"][0]["enabled"])
        self.assertTrue(skills.set_enabled(str(personal), False, str(self.home))["ok"])
        updated = self.config.read_text(encoding="utf-8")
        self.assertTrue(updated.startswith(original))
        self.assertFalse(self.snapshot()["skills"][0]["enabled"])

    def test_busy_lock_prevents_another_mutation(self):
        personal = self.skill(self.home / "skills", "demo")
        with codex_files.codex_transaction_lock(self.home):
            self.assertFalse(skills.set_enabled(str(personal), False, str(self.home))["ok"])
        self.assertTrue(skills.set_enabled(str(personal), False, str(self.home))["ok"])

    def test_gui_switches_all_three_views(self):
        import tkinter as tk

        import skill_widgets as widgets

        personal = self.skill(self.home / "skills", "local")
        official = self.skill(self.home / "skills" / ".system", "official")
        root = tk.Tk()
        root.withdraw()
        errors = []

        def walk(parent):
            for child in parent.winfo_children():
                yield child
                yield from walk(child)

        def check(attempt=0):
            try:
                controls = list(walk(root))
                table = next(control for control in controls if isinstance(control, widgets.SkillTable))
                if not table.get_children() and attempt < 50:
                    root.after(20, lambda: check(attempt + 1))
                    return
                tabs = {control.text: control for control in controls if isinstance(control, widgets.Button)}
                self.assertEqual(set(table.get_children()), {str(personal)})
                tabs["官方 skill"].invoke()
                self.assertEqual(set(table.get_children()), {str(official)})
                tabs["全部 skill"].invoke()
                self.assertEqual(set(table.get_children()), {str(official), str(personal)})
                tabs["个人 skill"].invoke()
                self.assertEqual(set(table.get_children()), {str(personal)})
            except BaseException as exc:
                errors.append(exc)
            root.destroy()

        root.report_callback_exception = lambda _kind, value, _trace: errors.append(value)
        root.after(100, check)
        with mock.patch.object(tk, "Tk", return_value=root):
            app.run_gui(str(self.home))
        if errors:
            raise errors[0]

    def test_destroy_cancels_pending_widget_callbacks(self):
        import tkinter as tk
        from skill_widgets import Card, SkillTable, Theme

        root = tk.Tk()
        root.withdraw()
        try:
            theme = Theme(root)
            root.tk.eval("proc bgerror {msg} {set ::late_widget_error $msg}")
            fixed = Card(root, theme, auto_height=False, height=1)
            auto = Card(root, theme)
            self.assertIsNone(fixed._sync_job)
            self.assertIsNotNone(auto._sync_job)
            table = SkillTable(root, theme)
            table._schedule_draw()
            idle_job, pulse_job, sync_job = table._draw_job, table._pulse_job, auto._sync_job
            table.destroy()
            auto.destroy()
            self.assertFalse({idle_job, pulse_job, sync_job} & set(root.tk.call("after", "info")))
            root.update()
            self.assertFalse(root.tk.getboolean(root.tk.eval("info exists ::late_widget_error")))
        finally:
            root.destroy()

    def test_touchpad_reversal_does_not_carry_opposite_remainder(self):
        from types import SimpleNamespace
        from skill_widgets import SkillTable

        fake = SimpleNamespace(_wheel_remainder=0, body=mock.Mock())
        for delta in (90, -60, -60):
            SkillTable._wheel(fake, SimpleNamespace(delta=delta))
        fake.body.yview_scroll.assert_called_once_with(1, "units")

    def test_gui_deletes_checked_rows_and_leaves_highlighted_row(self):
        import tkinter as tk
        import skill_widgets as widgets

        first = self.skill(self.home / "skills", "first")
        second = self.skill(self.home / "skills", "second")
        keep = self.skill(self.home / "skills", "untouched")
        root = tk.Tk()
        root.withdraw()
        errors = []
        bindings = {}
        bind = widgets.SkillTable.bind

        def capture(widget, sequence=None, func=None, add=None):
            if sequence == "<<SkillChecksChanged>>" and func:
                bindings[sequence] = func
            return bind(widget, sequence, func, add)

        def check_rows(table, *paths):
            table.set_checked(str(path) for path in paths)
            bindings["<<SkillChecksChanged>>"]()

        def close():
            for token in root.tk.call("after", "info"):
                root.tk.call("after", "cancel", token)
            root.destroy()

        def walk(parent):
            for child in parent.winfo_children():
                yield child
                yield from walk(child)

        def verify_after(attempt=0):
            try:
                table = next(child for child in walk(root) if isinstance(child, widgets.SkillTable))
                if set(table.get_children()) != {str(keep)} and attempt < 50:
                    root.after(20, lambda: verify_after(attempt + 1))
                    return
                self.assertEqual(set(table.get_children()), {str(keep)})
                self.assertFalse(first.exists() or second.exists())
                self.assertTrue(keep.is_file())
            except BaseException as exc:
                errors.append(exc)
            close()

        def check(attempt=0):
            try:
                controls = list(walk(root))
                table = next(child for child in controls if isinstance(child, widgets.SkillTable))
                if not table.get_children() and attempt < 50:
                    root.after(20, lambda: check(attempt + 1))
                    return
                check_rows(table, first)
                button = next(child for child in controls
                              if isinstance(child, widgets.Button) and child.text.startswith("删除已勾选"))
                self.assertEqual(button.text, "删除已勾选 (1)")
                check_rows(table, first, second)
                table.select_item(str(keep))
                self.assertEqual(button.text, "删除已勾选 (2)")
                self.assertFalse(button.disabled)
                button.invoke()
                details = confirm.call_args.args[3]
                self.assertIn(str(first.parent), details)
                self.assertIn(str(second.parent), details)
                self.assertNotIn(str(keep.parent), details)
                self.assertTrue(first.exists() and second.exists())
                button.invoke()
                root.after(20, verify_after)
            except BaseException as exc:
                errors.append(exc)
                close()

        root.report_callback_exception = lambda _kind, value, _trace: errors.append(value)
        root.after(100, check)
        with (mock.patch.object(tk, "Tk", return_value=root),
              mock.patch.object(widgets.SkillTable, "bind", new=capture),
              mock.patch.object(app, "show_delete_dialog", side_effect=[False, True]) as confirm):
            app.run_gui(str(self.home))
        if errors:
            raise errors[0]

if __name__ == "__main__":
    unittest.main()
