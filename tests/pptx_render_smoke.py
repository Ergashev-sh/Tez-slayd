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

from PIL import Image, ImageOps, ImageStat

from slide_structure import content_field, get_slide_structure
from src.templates.pptx_themes import THEMES, apply_topic_visuals, build_theme_template


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="tez-slayd-render-") as temporary:
        root = Path(temporary)
        source = root / "pptx"
        output = root / "pdf"
        source.mkdir()
        output.mkdir()

        expected: dict[str, int] = {}
        render_counts = {10, 17, 25}
        for theme in THEMES:
            for count in range(10, 26):
                name = f"{theme}-{count}.pptx"
                presentation = Presentation(BytesIO(build_theme_template(theme, count)))
                structure = get_slide_structure(count)
                visual_keys = [
                    content_field(plan_no, part_no)
                    for plan_no, part_count in enumerate(structure["plan_parts"], 1)
                    for part_no in range(1, part_count + 1)
                ]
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
                if count in render_counts:
                    target = source / name
                    presentation.save(target)
                    expected[f"{theme}-{count}.pdf"] = count

        print(
            f"Validated all {len(THEMES) * 16} theme/slide-count combinations "
            f"(10–25); rendering {len(expected)} representative PowerPoint files.",
            flush=True,
        )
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
                command, check=False, capture_output=True, text=True, timeout=480
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(
                "LibreOffice did not finish rendering the representative 10/17/25-slide decks within 8 minutes."
            ) from exc
        if completed.returncode:
            raise RuntimeError(
                "LibreOffice PPTX render failed: "
                + (completed.stderr or completed.stdout)[-4000:]
            )
        print("LibreOffice conversion finished; validating PDF files and rendered pages.", flush=True)

        missing = sorted(set(expected) - {path.name for path in output.glob("*.pdf")})
        if missing:
            raise AssertionError(f"PDF render missing for: {', '.join(missing)}")

        rendered_pages = 0
        for filename, pages in expected.items():
            pdf_path = output / filename
            result = subprocess.run(
                ["pdfinfo", str(pdf_path)],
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

            page_prefix = output / (pdf_path.stem + "-render")
            subprocess.run(
                [
                    "pdftoppm", "-jpeg", "-scale-to-x", "900", "-scale-to-y", "-1",
                    str(pdf_path), str(page_prefix),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=180,
            )
            images = sorted(output.glob(page_prefix.name + "-*.jpg"))
            if len(images) != pages:
                raise AssertionError(
                    f"{filename}: expected {pages} rendered page images, got {len(images)}"
                )
            for image_path in images:
                with Image.open(image_path) as rendered:
                    image = ImageOps.grayscale(rendered.convert("RGB"))
                    width, height = image.size
                    if width < 600 or height < 300 or not 1.55 <= width / height <= 1.9:
                        raise AssertionError(
                            f"{filename}/{image_path.name}: invalid rendered page geometry {width}x{height}"
                        )
                    histogram = image.histogram()
                    total_pixels = max(1, width * height)
                    non_white_ratio = sum(histogram[:246]) / total_pixels
                    deviation = ImageStat.Stat(image).stddev[0]
                    if non_white_ratio < 0.001 or deviation < 1.0:
                        raise AssertionError(
                            f"{filename}/{image_path.name}: page appears visually blank "
                            f"(non-white={non_white_ratio:.4f}, stddev={deviation:.2f})"
                        )
                rendered_pages += 1

        print(
            f"PowerPoint visual QA passed: {len(expected)} rendered decks, "
            f"{rendered_pages} non-blank pages. All 10–25 slide combinations validated."
        )


if __name__ == "__main__":
    main()
