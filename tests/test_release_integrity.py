"""Read-only release integrity checks for the IP2369 45 W charger.

These tests only read files that are already committed. They never invoke
KiCad, regenerate outputs or write into the repository, so they run offline
with the Python standard library alone.
"""

import ast
import csv
import hashlib
import io
import json
import re
import unittest
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]

UNIT_DRC = ROOT / "drc_report.json"
UNIT_ERC = ROOT / "erc_report.json"
FRAME_DRC = ROOT / "reports" / "drc_frame.json"
FRAME_ERC = ROOT / "reports" / "erc_frame.json"
MANIFEST = ROOT / "reports" / "SHA256SUMS.txt"

DRC_SCHEMA = "https://schemas.kicad.org/drc.v1.json"
ERC_SCHEMA = "https://schemas.kicad.org/erc.v1.json"
EXPECTED_SEVERITIES = {"error", "warning", "exclusion"}
EXPECTED_DRC_IGNORED = {
    "missing_courtyard",
    "track_not_centered_on_via",
    "tuning_profile_track_geometries",
    "footprint_filters_mismatch",
    "footprint_type_mismatch",
}
EXPECTED_ERC_IGNORED = {
    "single_global_label",
    "four_way_junction",
    "simulation_model_issue",
    "footprint_filter",
}

EXPECTED_SCRIPTS = {
    "check_placement.py",
    "dc_paths.py",
    "export_jlc.py",
    "frame.py",
    "gen_pcb.py",
    "gen_schematic.py",
    "inspect_cam.py",
    "part_models.py",
    "stencil_view.py",
    "step_check.py",
    "verify_fabrication.py",
}

EXPECTED_GERBER_SUFFIXES = {
    "-F_Cu.gtl",
    "-In1_Cu.g1",
    "-In2_Cu.g2",
    "-In3_Cu.g3",
    "-In4_Cu.g4",
    "-B_Cu.gbl",
    "-F_Mask.gts",
    "-B_Mask.gbs",
    "-F_Paste.gtp",
    "-F_Silkscreen.gto",
    "-B_Silkscreen.gbo",
    "-Edge_Cuts.gm1",
    "-PTH.drl",
    "-NPTH.drl",
}

# Directories and suffixes that are never part of the published release.
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}
LOCAL_ONLY_SUFFIXES = (
    ".net",
    ".kicad_prl",
    "-bak",
    ".bak",
    ".tmp",
    ".log",
    ".lck",
    ".pyc",
)
TEXT_SUFFIXES = {
    ".csv",
    ".json",
    ".kicad_mod",
    ".kicad_pcb",
    ".kicad_pro",
    ".kicad_sch",
    ".kicad_sym",
    ".md",
    ".ps1",
    ".py",
    ".step",
    ".svg",
    ".txt",
    ".wrl",
    ".yml",
    ".yaml",
}
TEXT_NAMES = {".gitattributes", ".gitignore", "fp-lib-table", "sym-lib-table"}

# Generic leak patterns: no personal literals, only well-known shapes.
PRIVACY_PATTERNS = {
    "windows home path": re.compile(
        r"(?i)(?<![A-Za-z])[a-z]:[\\/]+(?:users|documents and settings)[\\/]+[^\\/\s\"']+"
    ),
    "posix home path": re.compile(r"(?<![\w.])/(?:home|Users)/[A-Za-z_][\w.-]*/"),
    "synced desktop folder": re.compile(r"(?i)onedrive[\\/]"),
    "private IPv4 address": re.compile(
        r"(?<![\d.])(?:10(?:\.\d{1,3}){3}"
        r"|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}"
        r"|192\.168(?:\.\d{1,3}){2})(?!\.?\d)"
    ),
    "AWS access key": re.compile(r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "GitHub token": re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})"),
    "OpenAI-style key": re.compile(r"(?<![A-Za-z0-9])sk-(?:proj-)?[A-Za-z0-9_\-]{32,}"),
    "Slack token": re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"),
    "private key block": re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
    "credential assignment": re.compile(
        r"(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']"
    ),
}


def load_json(path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def release_files():
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts) or not path.is_file():
            continue
        if path.name.endswith(LOCAL_ONLY_SUFFIXES):
            continue
        yield path


def is_text_file(path):
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES


def read_manifest():
    entries = {}
    for line in MANIFEST.read_bytes().decode("utf-8").splitlines():
        digest, sep, name = line.partition("  ")
        if not sep:
            raise AssertionError(f"malformed manifest line: {line!r}")
        entries[name] = digest
    return entries


def markdown_targets(text):
    targets = re.findall(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", text)
    targets += re.findall(r"(?i)<(?:img|a|source)\b[^>]*\b(?:src|href)=\"([^\"]+)\"", text)
    return targets


def local_target(target):
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or target.startswith(("#", "mailto:")):
        return None
    return unquote(parts.path)


class DrcReportTests(unittest.TestCase):
    def check_drc(self, path, source):
        report = load_json(path)
        self.assertEqual(report["$schema"], DRC_SCHEMA)
        self.assertEqual(report["coordinate_units"], "mm")
        self.assertTrue(report["kicad_version"].startswith("10."), report["kicad_version"])
        self.assertEqual(report["source"], source)
        self.assertEqual(set(report["included_severities"]), EXPECTED_SEVERITIES)
        self.assertEqual({item["key"] for item in report["ignored_checks"]}, EXPECTED_DRC_IGNORED)
        for item in report["ignored_checks"]:
            self.assertTrue(item["description"].strip(), item)
        self.assertEqual(report["violations"], [])
        self.assertEqual(report["unconnected_items"], [])
        self.assertEqual(report["schematic_parity"], [])
        self.assertTrue((ROOT / source).is_file(), source)

    def test_unit_board_drc_is_clean(self):
        self.check_drc(UNIT_DRC, "ip2369_45w_charger.kicad_pcb")

    def test_frame_board_drc_is_clean(self):
        self.check_drc(FRAME_DRC, "ip2369_45w_charger_frame.kicad_pcb")


class ErcReportTests(unittest.TestCase):
    def check_erc(self, path, source):
        report = load_json(path)
        self.assertEqual(report["$schema"], ERC_SCHEMA)
        self.assertEqual(report["coordinate_units"], "mm")
        self.assertTrue(report["kicad_version"].startswith("10."), report["kicad_version"])
        self.assertEqual(report["source"], source)
        self.assertEqual(set(report["included_severities"]), EXPECTED_SEVERITIES)
        self.assertEqual({item["key"] for item in report["ignored_checks"]}, EXPECTED_ERC_IGNORED)
        self.assertEqual(len(report["sheets"]), 1)
        sheet = report["sheets"][0]
        self.assertEqual(sheet["path"], "/")
        self.assertEqual(sheet["violations"], [])
        self.assertTrue((ROOT / source).is_file(), source)

    def test_unit_schematic_erc_is_clean(self):
        self.check_erc(UNIT_ERC, "ip2369_45w_charger.kicad_sch")

    def test_frame_schematic_erc_is_clean(self):
        self.check_erc(FRAME_ERC, "ip2369_45w_charger_frame.kicad_sch")


class FabricationOutputTests(unittest.TestCase):
    def test_fabrication_readback_has_no_shorts_or_opens(self):
        fab = load_json(ROOT / "reports" / "fabrication.json")
        self.assertEqual(fab["copper_layers"], 6)
        self.assertEqual(fab["pads"], 226)
        self.assertEqual(fab["logical_nets"], 56)
        self.assertEqual(fab["unexpected_shorts"], 0)
        self.assertEqual(fab["opens"], 0)
        self.assertEqual(fab["floating_copper"], 0)
        self.assertEqual(fab["paste_overlaps"], 0)
        self.assertEqual(fab["pasted_parts"], 57)

    def test_verification_summary_matches_rev_1_4(self):
        summary = load_json(ROOT / "reports" / "verification.json")
        self.assertEqual(summary["revision"], "1.4")
        self.assertEqual(summary["top"], 57)
        self.assertEqual(summary["nets"], 56)
        self.assertEqual(summary["board_mm"], [38.8, 24.5])
        self.assertEqual(summary["model_pair_count"], 1596)
        # The board has not been bench tested or ordered; keep that honest.
        self.assertIs(summary["bench_test"], False)
        self.assertIs(summary["submitted"], False)

    def test_placement_and_bom_cover_the_same_top_side_parts(self):
        with (ROOT / "production" / "JLCPCB_CPL.csv").open(encoding="utf-8-sig", newline="") as handle:
            placements = list(csv.DictReader(handle))
        with (ROOT / "production" / "JLCPCB_BOM.csv").open(encoding="utf-8-sig", newline="") as handle:
            bom = list(csv.DictReader(handle))
        self.assertEqual(len(placements), 57)
        self.assertEqual({row["Layer"] for row in placements}, {"Top"})
        placed = [row["Designator"] for row in placements]
        self.assertEqual(len(placed), len(set(placed)))
        listed = [ref.strip() for row in bom for ref in row["Designator"].split(",") if ref.strip()]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(listed), set(placed))
        for row in bom:
            self.assertTrue(row["LCSC Part #"].strip(), row)

    def test_gerber_archive_is_complete_and_readable(self):
        with zipfile.ZipFile(ROOT / "production" / "gerbers.zip") as archive:
            self.assertIsNone(archive.testzip())
            names = archive.namelist()
            for suffix in EXPECTED_GERBER_SUFFIXES:
                matches = [name for name in names if name.endswith(suffix)]
                self.assertEqual(len(matches), 1, suffix)
            for name in names:
                self.assertNotIn("/", name)
                self.assertNotIn("\\", name)
                text = archive.read(name).decode("latin-1")
                for label, pattern in PRIVACY_PATTERNS.items():
                    self.assertIsNone(pattern.search(text), f"{label} in gerbers.zip:{name}")


class ManifestTests(unittest.TestCase):
    def test_manifest_uses_lf_line_endings(self):
        self.assertNotIn(b"\r", MANIFEST.read_bytes())

    def test_every_manifest_entry_matches_the_checkout(self):
        entries = read_manifest()
        self.assertGreaterEqual(len(entries), 116)
        for name, digest in entries.items():
            path = ROOT / name
            self.assertTrue(path.is_file(), name)
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, name)

    def test_hardware_and_production_files_are_listed(self):
        entries = set(read_manifest())
        protected_dirs = ("libs", "production", "renders", "reports", "scripts")
        protected_root = {
            "drc_report.json",
            "erc_report.json",
            "fp-lib-table",
            "sym-lib-table",
            "README.md",
        }
        for path in release_files():
            rel = path.relative_to(ROOT).as_posix()
            if rel == "reports/SHA256SUMS.txt":
                continue
            top = rel.split("/", 1)[0]
            if top in protected_dirs or rel in protected_root or path.suffix.startswith(".kicad_"):
                self.assertIn(rel, entries, f"{rel} is not covered by SHA256SUMS")


class ReadmeLinkTests(unittest.TestCase):
    def check_links(self, document):
        text = document.read_text(encoding="utf-8")
        targets = [local_target(target) for target in markdown_targets(text)]
        targets = [target for target in targets if target]
        self.assertTrue(targets, document.name)
        for target in targets:
            resolved = (document.parent / target).resolve()
            self.assertTrue(resolved.is_relative_to(ROOT), target)
            self.assertTrue(resolved.exists(), f"{document.name} links to missing {target}")

    def test_readme_relative_links_exist(self):
        self.check_links(ROOT / "README.md")

    def test_other_markdown_relative_links_exist(self):
        for document in sorted(ROOT.glob("*.md")):
            with self.subTest(document=document.name):
                self.check_links(document)

    def test_readme_images_are_committed_renders(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        images = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", text)
        self.assertTrue(images)
        for image in images:
            self.assertTrue(image.startswith("renders/"), image)
            self.assertTrue((ROOT / image).is_file(), image)


class ScriptSyntaxTests(unittest.TestCase):
    def test_expected_scripts_are_present(self):
        present = {path.name for path in (ROOT / "scripts").glob("*.py")}
        self.assertTrue(EXPECTED_SCRIPTS <= present, EXPECTED_SCRIPTS - present)

    def test_every_script_parses_and_compiles(self):
        scripts = sorted((ROOT / "scripts").glob("*.py"))
        self.assertGreaterEqual(len(scripts), len(EXPECTED_SCRIPTS))
        for script in scripts:
            with self.subTest(script=script.name):
                source = script.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(script))
                # compile() checks the bytecode stage without writing .pyc files.
                compile(tree, str(script), "exec", dont_inherit=True)

    def test_library_tables_are_project_relative(self):
        for name in ("fp-lib-table", "sym-lib-table"):
            text = (ROOT / name).read_text(encoding="utf-8")
            uris = re.findall(r'\(uri "([^"]+)"\)', text)
            self.assertTrue(uris, name)
            for uri in uris:
                self.assertTrue(uri.startswith("${KIPRJMOD}/libs/"), uri)
                self.assertTrue((ROOT / uri.replace("${KIPRJMOD}/", "")).exists(), uri)


class PrivacyHygieneTests(unittest.TestCase):
    def test_text_files_do_not_leak_secrets_or_local_paths(self):
        findings = []
        scanned = 0
        for path in release_files():
            if not is_text_file(path):
                continue
            scanned += 1
            text = path.read_bytes().decode("utf-8", errors="replace")
            for label, pattern in PRIVACY_PATTERNS.items():
                match = pattern.search(text)
                if match:
                    line = text.count("\n", 0, match.start()) + 1
                    findings.append(f"{path.relative_to(ROOT).as_posix()}:{line}: {label}")
        self.assertGreater(scanned, 50)
        self.assertEqual(findings, [])

    def test_patterns_detect_generic_examples(self):
        samples = {
            "windows home path": "C:" + "\\Users\\example\\project",
            "posix home path": "/home/" + "example/project",
            "private IPv4 address": "192.168" + ".0.10",
            "AWS access key": "AKIA" + "ABCDEFGHIJKLMNOP",
            "private key block": "-----BEGIN " + "RSA PRIVATE KEY-----",
        }
        for label, sample in samples.items():
            with self.subTest(label=label):
                self.assertIsNotNone(PRIVACY_PATTERNS[label].search(sample))
        self.assertIsNone(PRIVACY_PATTERNS["private IPv4 address"].search("KiCad 10.0.9"))

    def test_new_qa_files_use_lf_only(self):
        paths = list((ROOT / "tests").glob("*.py"))
        paths += list((ROOT / ".github").rglob("*.yml"))
        self.assertTrue(paths)
        for path in paths:
            self.assertNotIn(b"\r", path.read_bytes(), path.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    unittest.main()
