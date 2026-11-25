"""LibreOffice rendering smoke test for every native PowerPoint theme/layout."""
from __future__ import annotations

import subprocess
import tempfile
import sys
from io import BytesIO
from pathlib import Path

from pptx import Presentation

# Running a script from tests/ puts that directory first on sys.path.
# Add the repository root so the src package is importable in CI.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.templates.pptx_themes import THEMES, apply_topic_visuals, build_theme_template


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="tez-slayd-render-") as temporary:
        root = Path(temporary)
        source = root / "pptx"
        output = root / "pdf"
        source.mkdir()
        output.mkdir()

        expected: dict[str, int] = {}
        for theme in THEMES:
            for count in (10, 15, 20):
                name = f"{theme}-{count}.pptx"
                presentation = Presentation(BytesIO(build_theme_template(theme, count)))
                if count == 10:
                    visual_keys = ["REJA_1_MATN", "REJA_2_MATN", "REJA_3_MATN", "REJA_3_MATN_2"]
                elif count == 15:
                    visual_keys = [
                        f"REJA_{plan}_MATN{part}"
                        for plan in range(1, 5) for part in ("", "_2")
                    ] + ["REJA_5_MATN"]
                else:
                    visual_keys = [
                        f"REJA_{plan}_MATN{part}"
                        for plan in range(1, 5) for part in ("", "_2", "_3")
                    ] + ["REJA_5_MATN", "REJA_5_MATN_2"]
                replacements = {}
                for index, key in enumerate(visual_keys):
                    if index == 0:
                        replacements[key] = (
                            "Aholi soni 25 mln. Hududdagi ko‘rsatkich 40 mln. "
                            "Umumiy miqdor 60 mln."
                        )
                    elif index == 1:
                        replacements[key] = (
                            "Taqqoslash ikki yondashuvni ko‘rsatadi. "
                            "Birinchi usul tezkor. Ikkinchi usul tejamkor."
                        )
                    else:
                        replacements[key] = (
                            "Jarayonning birinchi bosqichi tayyorgarlikdan boshlanadi. "
                            "Keyingi bosqich tahlilni qamrab oladi. Yakuniy bosqich natijani beradi."
                        )
                report = apply_topic_visuals(presentation, replacements, theme, count)
                expected_visuals = count - 6
                if report["added"] != expected_visuals or report["charts"] < 1 or report["diagrams"] < 1:
                    raise AssertionError(f"{theme}-{count}: visual report is incomplete: {report}")
                # Exercise every theme/size combination above, but only render
                # three representative decks through LibreOffice. Rendering all
                # 45 combinations made CI needlessly slow and could stall deploys.
                if (theme, count) in {
                    ("minimal", 10),
                    ("professional", 15),
                    ("academic", 20),
                }:
                    target = source / name
                    presentation.save(target)
                    expected[f"{theme}-{count}.pdf"] = count

        print(f"Validated all {len(THEMES) * 3} theme/size combinations; rendering {len(expected)} representative PowerPoint files.", flush=True)
        profile = root / "libreoffice-profile"
        command = [
            "soffice",
            "--headless",
            "--nologo",
            "--nodefault",
            "--nolockcheck",
            "--norestore",
            f"-env:UserInstallation={profile.as_uri()}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output),
            *[str(path) for path in sorted(source.glob("*.pptx"))],
        ]
        try:
            completed = subprocess.run(
                command, check=False, capture_output=True, text=True, timeout=360
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(
                "LibreOffice did not finish rendering the 10/15/20-slide smoke-test decks within 6 minutes."
            ) from exc
        if completed.returncode:
            raise RuntimeError(
                "LibreOffice PPTX render failed: "
                + (completed.stderr or completed.stdout)[-4000:]
            )
        print("LibreOffice conversion finished; validating PDF files.", flush=True)

        missing = sorted(set(expected) - {path.name for path in output.glob("*.pdf")})
        if missing:
            raise AssertionError(f"PDF render missing for: {', '.join(missing)}")

        for filename, pages in expected.items():
            result = subprocess.run(
                ["pdfinfo", str(output / filename)],
                check=True,
                capture_output=True,
                text=True,
            )
            page_line = next(
                (line for line in result.stdout.splitlines() if line.startswith("Pages:")),
                "",
            )
            actual = int(page_line.split(":", 1)[1].strip()) if page_line else -1
            if actual != pages:
                raise AssertionError(
                    f"{filename}: expected {pages} pages, got {actual}"
                )

        print(
            f"LibreOffice render smoke test passed: "
            f"{len(expected)} PPTX files, {sum(expected.values())} PDF pages."
        )


if __name__ == "__main__":
    main()
