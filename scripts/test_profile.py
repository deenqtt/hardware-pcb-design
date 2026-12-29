"""T58-T63: project profile lookup, and the rule that the core stays free of company and machine data."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_profile as pp

ROOT = Path(__file__).resolve().parent.parent


def named(folder: Path, name: str, match: str) -> None:
    (folder / name).mkdir(parents=True)
    (folder / name / "PROFILE.md").write_text(f"---\nname: {name}\nmatch: [{match}]\n---\n# x\n")


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.profiles = self.dir / "profiles"
        named(self.profiles, "acme", "acme-*, AcmeCorp/*")
        named(self.profiles, "_template", "*")

    def project(self, name: str, remote: str = "") -> Path:
        p = self.dir / name / "pcb" / "rev-a"
        p.mkdir(parents=True)
        (self.dir / name / ".git").mkdir()
        (self.dir / name / ".git" / "config").write_text(
            f'[core]\n\tbare = false\n[remote "origin"]\n\turl = {remote}\n' if remote else "[core]\n")
        return p

    def test_T58_unrelated_project_gets_no_profile(self):
        self.assertIsNone(pp.find(self.project("robot-arm"), self.profiles)[0])
        self.assertIsNone(pp.find(self.project("blinky", "https://github.com/me/blinky.git"), pp.PROFILES)[0])

    def test_T59_match_by_folder_and_remote_without_leaking_credentials(self):
        self.assertEqual(pp.find(self.project("acme-meter"), self.profiles)[0].parent.name, "acme")
        p = self.project("work", "https://user:SECRET@github.com/AcmeCorp/x.git")
        path, why = pp.find(p, self.profiles)
        self.assertEqual(path.parent.name, "acme")
        self.assertNotIn("SECRET", why)

    def test_T60_project_file_wins_and_extends(self):
        p = self.project("acme-meter")
        f = self.dir / "acme-meter" / pp.NAME
        f.write_text("---\nextends: acme\n---\n| Fab | TBD | |\n")
        self.assertEqual(pp.find(p, self.profiles)[0], f)
        self.assertEqual(pp.base_of(f, self.profiles).parent.name, "acme")
        self.assertEqual(len(pp.open_fields(f)), 1)
        for bad in ("../acme", "missing"):
            f.write_text(f"---\nextends: {bad}\n---\n")
            with self.assertRaises(ValueError):
                pp.base_of(f, self.profiles)

    def test_T61_two_matches_are_an_error_and_init_never_overwrites(self):
        named(self.profiles, "other", "acme-meter")
        with self.assertRaises(ValueError):
            pp.find(self.project("acme-meter"), self.profiles)
        cmd = [sys.executable, str(ROOT / "scripts" / "project_profile.py"), "init", str(self.dir)]
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        (self.dir / pp.NAME).write_text("mine")
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
        self.assertEqual((self.dir / pp.NAME).read_text(), "mine")

    def test_T62_core_has_no_company_or_machine_data(self):
        names = {p.parent.name for p in pp.PROFILES.glob("*/PROFILE.md") if not p.parent.name.startswith("_")}
        bad = re.compile("|".join([*map(re.escape, sorted(names)), r"/home/\w", r"~/\.(local|venvs|kicad-mcp)"]), re.I)
        core = [ROOT / "SKILL.md", *(ROOT / "references").glob("*.md"),
                *(p for p in (ROOT / "scripts").glob("*.py") if not p.name.startswith("test_"))]
        hits = [f"{p.name}:{i}" for p in core for i, l in enumerate(p.read_text().splitlines(), 1) if bad.search(l)]
        self.assertEqual(hits, [])

    def test_T63_links_and_anchors_resolve(self):
        def slug(h):
            return re.sub(r"[^\w\- ]", "", re.sub(r"[`*]", "", h).strip().lower()).replace(" ", "-")
        missing = []
        for md in [ROOT / "SKILL.md", ROOT / "README.md", *ROOT.glob("references/*.md"), *ROOT.glob("profiles/**/*.md")]:
            for link in re.findall(r"\]\((?!https?:)([^)\s]+)\)", re.sub(r"```.*?```|`[^`\n]*`", "", md.read_text(), flags=re.S)):
                name, _, anchor = link.partition("#")
                target = (md.parent / name).resolve() if name else md
                if not target.exists():
                    missing.append(f"{md.name}: {link}")
                elif anchor and target.suffix == ".md" and anchor not in {
                        slug(h) for h in re.findall(r"(?m)^#+ (.+)$", target.read_text())}:
                    missing.append(f"{md.name}: {link}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
