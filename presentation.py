import json
import logging
import re
from io import BytesIO

from google import genai
from pptx import Presentation

from quality_engine import apply_quality_pass, estimate_word_capacity
from layout_engine import analyze_slide_layout

logger = logging.getLogger("tez-slayd.presentation")
MODEL_NAME = "gemini-3.5-flash"


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", text, flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Gemini javobidan JSON topilmadi.")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("Gemini noto‘g‘ri format qaytardi.")
    return data


def generate_slide_content(api_key: str, topic: str, author: str, group: str, slide_count: int) -> dict:
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY .env faylida topilmadi.")
    client = genai.Client(api_key=api_key)
    plans_count = 5 if slide_count == 15 else 3
    keys = [
        "KIRISH_MATNI", "XULOSA", "ADABIYOTLAR",
    ]
    for i in range(1, 6):
        keys += [f"REJA_{i}", f"REJA_{i}_SARLAVHA", f"REJA_{i}_MATN", f"REJA_{i}_MATN_2"]
    schema = {key: "string" for key in keys}
    prompt = f"""
Sen O‘zbekiston oliy ta’lim talabalari uchun ilmiy-uslubiy taqdimot matnini tayyorlaydigan mutaxassissan.
Mavzu: {topic}
Muallif: {author or "Ko‘rsatilmagan"}
Guruh: {group or "Ko‘rsatilmagan"}
Slaydlar soni: {slide_count}
Rejalar soni: {plans_count}

Faqat JSON obyekt qaytar. Markdown, izoh yoki code fence yozma.
JSON kalitlari aynan mana bular bo‘lsin: {json.dumps(schema, ensure_ascii=False)}
Talablar:
- Barcha qiymatlar o‘zbek tilida, lotin yozuvida va mazmunan puxta bo‘lsin.
- REJA_1...REJA_{plans_count} qisqa reja bandlari bo‘lsin; qolgan REJA kalitlarini bo‘sh qoldir.
- KIRISH_MATNI 55-75 so‘z bo‘lsin: dolzarblik, maqsad va vazifani ixcham yorit.
- Har bir faol reja uchun SARLAVHA 3-7 so‘z bo‘lsin.
- HAR BIR SLAYD MATNI alohida yoziladi: MATN 45-65 so‘zdan oshmasin. Bir slaydga bir necha paragraf yoki uzun ro‘yxat tiqishtirma.
- 15 slaydli formatda har bir 5 rejaning MATN va MATN_2 qismlari alohida-alohida 45-65 so‘zdan iborat bo‘lsin; ikkinchi qism birinchi qismni takrorlamasdan davom ettirsin.
- 10 slaydli formatda 4 ta asosiy mazmun slaydi bor: 1-reja uchun MATN, 2-reja uchun MATN, 3-reja uchun MATN va MATN_2. Faqat REJA_3_MATN_2 ni 45-65 so‘z bilan to‘ldir; REJA_1_MATN_2 va REJA_2_MATN_2 bo‘sh qolsin.
- XULOSA 55-75 so‘z bo‘lsin, natijalarni aniq umumlashtirsin.
- ADABIYOTLAR 4-6 ta haqiqiy, tanilgan kitob yoki rasmiy manba nomidan iborat bo‘lsin. Soxta muallif, nashriyot, yil yoki URL to‘qima. Ishonching komil bo‘lmagan bibliografik tafsilotni yozma; ishonchli umumiy nom bilan cheklan.
- Har bir slaydga mos ixcham matn yoz; keraksiz takror va umumiy gaplardan qoch.
"""
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config={"response_mime_type": "application/json", "temperature": 0.55},
    )
    data = _extract_json(response.text)
    for key in keys:
        value = data.get(key, "")
        data[key] = str(value).strip() if value is not None else ""
    for i in range(1, plans_count + 1):
        for suffix in ("", "_SARLAVHA", "_MATN"):
            key = f"REJA_{i}{suffix}"
            if not data.get(key):
                raise ValueError(f"AI javobida {key} bo‘sh.")
        needs_second_part = slide_count == 15 or i == 3
        if needs_second_part and not data.get(f"REJA_{i}_MATN_2"):
            raise ValueError(f"AI javobida REJA_{i}_MATN_2 bo‘sh.")
    data.update({
        "MAVZU": topic,
        "ISM_FAMILYA": author or "Ko‘rsatilmagan",
        "GURUH": group or "Ko‘rsatilmagan",
    })
    return data



def inspect_template(template_bytes: bytes) -> dict:
    """Extract text, table cells and geometry for Gemini's markerless analysis."""
    presentation = Presentation(BytesIO(template_bytes))
    slides = []
    has_markers = False
    slide_width = round(presentation.slide_width / 914400, 2)
    slide_height = round(presentation.slide_height / 914400, 2)

    def collect(shapes, target, elements):
        nonlocal has_markers
        for shape in shapes:
            has_text = bool(getattr(shape, "has_text_frame", False) and shape.text.strip())
            has_table = bool(getattr(shape, "has_table", False))
            elements.append({
                "shape_id": shape.shape_id,
                "name": shape.name,
                "shape_type": str(shape.shape_type),
                "x": round(shape.left / 914400, 2),
                "y": round(shape.top / 914400, 2),
                "width": round(shape.width / 914400, 2),
                "height": round(shape.height / 914400, 2),
                "has_text": has_text,
                "text": (shape.text.strip()[:500] if has_text else ""),
                "has_table": has_table,
                "is_picture": str(shape.shape_type) == "PICTURE (13)",
                "is_placeholder": bool(getattr(shape, "is_placeholder", False)),
            })
            text_parts = []
            if getattr(shape, "has_text_frame", False) and shape.text.strip():
                text_parts.append(shape.text.strip())
            if getattr(shape, "has_table", False):
                table_text = "\n".join(
                    cell.text.strip()
                    for row in shape.table.rows for cell in row.cells
                    if cell.text.strip()
                )
                if table_text:
                    text_parts.append(table_text)
            text = "\n".join(text_parts)
            if text:
                has_markers = has_markers or bool(re.search(r"\{\{[^{}]+\}\}", text))
                width_in = shape.width / 914400
                height_in = shape.height / 914400
                font_sizes = []
                if getattr(shape, "has_text_frame", False):
                    font_sizes = [
                        run.font.size.pt
                        for paragraph in shape.text_frame.paragraphs
                        for run in paragraph.runs
                        if run.font.size is not None
                    ]
                font_size_pt = max(font_sizes, default=18.0)
                shape_info = {
                    "shape_id": shape.shape_id, "name": shape.name,
                    "text": text[:1600],
                    "x": round(shape.left / 914400, 2),
                    "y": round(shape.top / 914400, 2),
                    "width": round(width_in, 2),
                    "height": round(height_in, 2),
                    "font_size_pt": round(font_size_pt, 1),
                    "word_capacity": estimate_word_capacity(width_in, height_in, font_size_pt),
                }
                if getattr(shape, "has_table", False):
                    row_count = len(shape.table.rows)
                    col_count = len(shape.table.columns)
                    cells = []
                    for row_index, row in enumerate(shape.table.rows):
                        for col_index, cell in enumerate(row.cells):
                            cell_text = cell.text.strip()
                            if not cell_text:
                                continue
                            cell_width = width_in / max(1, col_count)
                            cell_height = height_in / max(1, row_count)
                            cell_sizes = [
                                run.font.size.pt
                                for paragraph in cell.text_frame.paragraphs
                                for run in paragraph.runs
                                if run.font.size is not None
                            ]
                            cell_font = max(cell_sizes, default=font_size_pt)
                            cells.append({
                                "row": row_index, "column": col_index,
                                "text": cell_text[:500],
                                "word_capacity": estimate_word_capacity(cell_width, cell_height, cell_font),
                            })
                    shape_info["table_cells"] = cells
                target.append(shape_info)
            if getattr(shape, "shape_type", None) == 6:
                collect(shape.shapes, target, elements)

    for slide_no, slide in enumerate(presentation.slides, 1):
        shapes = []
        elements = []
        collect(slide.shapes, shapes, elements)
        layout = analyze_slide_layout(elements, slide_width, slide_height)
        slides.append({
            "slide": slide_no,
            "shapes": shapes,
            "elements": elements,
            "layout": layout,
        })
    return {
        "slide_count": len(presentation.slides),
        "slide_width": slide_width,
        "slide_height": slide_height,
        "has_markers": has_markers,
        "slides": slides,
    }


def generate_template_mapping(api_key: str, topic: str, slide_count: int,
                              replacements: dict, template_info: dict) -> dict:
    """Ask Gemini to map content to existing text shapes when markers are absent."""
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY .env faylida topilmadi.")
    if template_info["slide_count"] != 15:
        raise ValueError("Hozircha AI tahlili uchun 15 slaydli PowerPoint shabloni kerak.")
    client = genai.Client(api_key=api_key)
    # 10-slide output retains source slides 1,2,3,4,6,8,10,13,14,15.
    kept = [1, 2, 3, 4, 6, 8, 10, 13, 14, 15] if slide_count == 10 else list(range(1, 16))
    prompt = f"""
Sen PowerPoint maket tahlilchisisan. Quyidagi shablon matn bloklari va geometriyasini tahlil qil.
Mavzu: {topic}
Yakuniy slaydlar soni: {slide_count}
Asl shablon 15 slayd. Natijada qoladigan asl slaydlar: {kept}
Taqdimot uchun tayyorlangan mazmun: {json.dumps(replacements, ensure_ascii=False)}
Shablon tuzilishi: {json.dumps(template_info, ensure_ascii=False)}
Vazifa: faqat foydali matn joylari bo'lgan shape'larni tanla. Har bir slayd uchun layout
bo'limida title, main_content, content, image, table, decoration va footer rollari ko'rsatilgan.
Matnni faqat mos matn regionlariga joylashtir. image region ustiga matn yozma; dekoratsiya va
footerlarni o'zgartirma. layout.overlaps ichida ko'rsatilgan obyektlar joylashuvini buzma.
Shablon tahlilidagi elements ro'yxati barcha obyektlarning geometriyasini beradi. Har bir matn shape uchun width, height,
font_size_pt va word_capacity qiymatlari berilgan. Matnni shu word_capacity chegarasidan oshirma;
kichik matn bloklariga 10-25 so'zdan ortiq matn joylama. Sarlavha 3-8 so'zdan oshmasin.
Asosiy matn bloklari uchun 45-60 so'zdan foydalan, ammo word_capacity bundan kichik bo'lsa,
aynan kichikroq sig'imga rioya qil. Bitta shape ichiga bir nechta slayd mazmunini qo'shma.
Dizayn bezaklari, logotiplar, raqamlar, footer, sana, muallif bo'lmagan statik elementlarni o'zgartirma. Birinchi slaydda mavzu,
muallif va guruh maydonlarini moslashtir. 2-slaydda reja. Kirish, asosiy qism, xulosa,
adabiyotlar ketma-ketligini saqla. Oxirgi "E'tiboringiz uchun rahmat" slaydini o'zgartirma.
Har bir tanlangan matn shape uchun to'liq yakuniy matnni qaytar; mavjud "Mavzu:" kabi yorliqlarni
saqla. Jadval bo'lsa, jadvalning umumiy matnini bitta maydonga yozma: har bir kerakli katak uchun
alohida placement qaytar va table_cells ichidagi row, column hamda word_capacity qiymatiga rioya qil.
Oddiy shape uchun cell_row va cell_column maydonlarini yuborma. Keraksiz shape'larni tanlama.
Javob faqat JSON:
{{"placements":[
  {{"slide":1,"shape_id":2,"text":"oddiy matn bloki"}},
  {{"slide":2,"shape_id":7,"cell_row":0,"cell_column":1,"text":"jadval katagi"}}
]}}
Slayd raqami asl PPTXdagi 1 dan boshlanadigan raqam bo'lsin; jadval qatori va ustuni 0 dan boshlanadi.
"""
    response = client.models.generate_content(
        model=MODEL_NAME, contents=prompt,
        config={"response_mime_type": "application/json", "temperature": 0.2},
    )
    data = _extract_json(response.text)
    placements = data.get("placements", [])
    if not isinstance(placements, list) or not placements:
        raise ValueError("Gemini shablonda matn joylarini aniqlay olmadi.")
    allowed = set(kept)
    clean = {}
    valid_ids = {
        (slide["slide"], shape["shape_id"])
        for slide in template_info["slides"] for shape in slide["shapes"]
    }
    for item in placements:
        try:
            slide_no, shape_id = int(item["slide"]), int(item["shape_id"])
            value = str(item["text"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if slide_no not in allowed or (slide_no, shape_id) not in valid_ids or not value:
            continue
        if "cell_row" in item or "cell_column" in item:
            try:
                row_index = int(item["cell_row"])
                col_index = int(item["cell_column"])
            except (KeyError, TypeError, ValueError):
                continue
            slide_info = next((s for s in template_info["slides"] if s["slide"] == slide_no), None)
            shape_info = next((s for s in slide_info["shapes"] if s["shape_id"] == shape_id), None) if slide_info else None
            valid_cells = {
                (cell["row"], cell["column"])
                for cell in (shape_info or {}).get("table_cells", [])
            }
            if (row_index, col_index) not in valid_cells:
                continue
            clean[f"{slide_no}:{shape_id}:{row_index}:{col_index}"] = value[:1500]
        else:
            clean[f"{slide_no}:{shape_id}"] = value[:5000]
    if not clean:
        raise ValueError("Gemini qaytargan matn joylari shablon bilan mos kelmadi.")
    return clean


def _apply_shape_replacements(presentation, replacements: dict) -> None:
    def set_frame_text(frame, value: str) -> None:
        if not frame.paragraphs:
            return
        paragraph = frame.paragraphs[0]
        if paragraph.runs:
            paragraph.runs[0].text = value
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.text = value
        for extra in frame.paragraphs[1:]:
            for run in extra.runs:
                run.text = ""

    def apply(shapes, slide_no):
        for shape in shapes:
            key = f"{slide_no}:{shape.shape_id}"
            value = replacements.get(key)
            if value is not None and getattr(shape, "has_text_frame", False):
                set_frame_text(shape.text_frame, value)
            if getattr(shape, "has_table", False):
                for row_index, row in enumerate(shape.table.rows):
                    for col_index, cell in enumerate(row.cells):
                        cell_key = f"{slide_no}:{shape.shape_id}:{row_index}:{col_index}"
                        cell_value = replacements.get(cell_key)
                        if cell_value is not None:
                            set_frame_text(cell.text_frame, cell_value)
            if getattr(shape, "shape_type", None) == 6:
                apply(shape.shapes, slide_no)

    for slide_no, slide in enumerate(presentation.slides, 1):
        apply(slide.shapes, slide_no)


def _normalize_marker(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", value.upper()).strip("_")


def _replace_markers(text: str, replacements: dict) -> str:
    normalized = {_normalize_marker(key): value for key, value in replacements.items()}
    aliases = {
        "MAVZU_UCHUN_JOY": "MAVZU",
        "GURUH_RAQAMI": "GURUH",
        "ISM_FAMILYA": "ISM_FAMILYA",
    }
    for alias, target in aliases.items():
        if target in normalized:
            normalized[alias] = normalized[target]
    for index in range(1, 6):
        target = f"REJA_{index}_MATN"
        alias = f"{index}_RAJA_MALUMOTLARI_UCHUN_JOY"
        if target in normalized:
            normalized[alias] = normalized[target]
    return re.sub(
        r"\{\{\s*([^{}]+?)\s*\}\}",
        lambda match: normalized.get(_normalize_marker(match.group(1)), match.group(0)),
        text,
        flags=re.IGNORECASE,
    )


def _replace_paragraph(paragraph, replacements: dict) -> None:
    original = "".join(run.text for run in paragraph.runs)
    updated = _replace_markers(original, replacements)
    if updated != original:
        if paragraph.runs:
            paragraph.runs[0].text = updated
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.text = updated


def _replace_in_shape(shape, replacements: dict) -> None:
    if getattr(shape, "has_text_frame", False):
        for paragraph in shape.text_frame.paragraphs:
            _replace_paragraph(paragraph, replacements)
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                for paragraph in cell.text_frame.paragraphs:
                    _replace_paragraph(paragraph, replacements)
    if getattr(shape, "shape_type", None) == 6:
        for child in shape.shapes:
            _replace_in_shape(child, replacements)


def _all_text(presentation) -> str:
    chunks = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                chunks.append(shape.text)
            if getattr(shape, "has_table", False):
                chunks.extend(cell.text for row in shape.table.rows for cell in row.cells)
            if getattr(shape, "shape_type", None) == 6:
                for child in shape.shapes:
                    if getattr(child, "has_text_frame", False):
                        chunks.append(child.text)
    return "\n".join(chunks)


def _remove_slide(presentation, index: int) -> None:
    slide_id = presentation.slides._sldIdLst[index]
    presentation.part.drop_rel(slide_id.rId)
    presentation.slides._sldIdLst.remove(slide_id)


def build_presentation(template_bytes: bytes, replacements: dict, slide_count: int, shape_replacements: dict | None = None) -> bytes:
    presentation = Presentation(BytesIO(template_bytes))
    source_count = len(presentation.slides)
    if source_count != 15:
        raise ValueError(
            f"Tanlangan shablonda {source_count} ta slayd bor. Hozirgi avtomatik tuzilma 15 slaydli shablonni talab qiladi."
        )
    if shape_replacements:
        _apply_shape_replacements(presentation, shape_replacements)
    if slide_count == 10:
        # 15 slaydli maketdan 10 slaydli tuzilma: 1-6, 8, 13-15.
        for index in sorted([11, 10, 8, 6, 4], reverse=True):
            _remove_slide(presentation, index)
        # 10 slaydli formatda 3 reja 4 ta mazmun slaydiga taqsimlanadi.
        # Asl 4-reja slaydi uchinchi rejaning ikkinchi qismi sifatida ishlatiladi.
        replacements["REJA_4_SARLAVHA"] = replacements.get("REJA_3_SARLAVHA", "")
        replacements["REJA_4_MATN"] = replacements.get("REJA_3_MATN_2", "")
        replacements["REJA_4"] = ""
        replacements["REJA_5"] = ""
        replacements["REJA_5_SARLAVHA"] = ""
        replacements["REJA_5_MATN"] = ""
    elif slide_count != 15:
        raise ValueError("Faqat 10 yoki 15 slaydli taqdimot qo‘llab-quvvatlanadi.")

    for slide in presentation.slides:
        for shape in slide.shapes:
            _replace_in_shape(shape, replacements)

    remaining = sorted(set(re.findall(r"\{\{[^{}]+\}\}", _all_text(presentation))))
    if remaining:
        raise ValueError("Shablonda almashtirilmagan belgilar qoldi: " + ", ".join(remaining[:12]))
    if len(presentation.slides) != slide_count:
        raise ValueError(f"Yakuniy slaydlar soni noto‘g‘ri: {len(presentation.slides)}")
    # Final quality pass: prevent text overflow while preserving template geometry.
    quality_report = apply_quality_pass(presentation)
    logger.info("Taqdimot sifat tekshiruvi: %s", quality_report)

    output = BytesIO()
    presentation.save(output)
    return output.getvalue()
