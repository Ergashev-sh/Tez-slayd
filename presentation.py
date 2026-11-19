import json
import logging
import re
from io import BytesIO

from google import genai
from pptx import Presentation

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
- KIRISH_MATNI 90-130 so‘z, mavzuning dolzarbligi, maqsadi va vazifasini yoritadi.
- Har bir faol reja uchun SARLAVHA 3-8 so‘z, MATN 75-110 so‘z, MATN_2 65-95 so‘z bo‘lsin.
- 10 slaydli formatda MATN_2 ni ham to‘ldir: bot uni tegishli slayd matniga birlashtiradi.
- 15 slaydli formatda har bir 5 reja uchun ikkala matn bo‘lagi mazmunan bir-birini davom ettirsin.
- XULOSA 90-130 so‘z bo‘lsin, asosiy natijalarni umumlashtirsin.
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
        for suffix in ("", "_SARLAVHA", "_MATN", "_MATN_2"):
            key = f"REJA_{i}{suffix}"
            if not data.get(key):
                raise ValueError(f"AI javobida {key} bo‘sh.")
    data.update({
        "MAVZU": topic,
        "ISM_FAMILYA": author or "Ko‘rsatilmagan",
        "GURUH": group or "Ko‘rsatilmagan",
    })
    if slide_count == 10:
        for i in range(1, 4):
            data[f"REJA_{i}_MATN"] = (
                data[f"REJA_{i}_MATN"] + "\n\n" + data[f"REJA_{i}_MATN_2"]
            ).strip()
    return data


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


def build_presentation(template_bytes: bytes, replacements: dict, slide_count: int) -> bytes:
    presentation = Presentation(BytesIO(template_bytes))
    source_count = len(presentation.slides)
    if source_count != 15:
        raise ValueError(
            f"Tanlangan shablonda {source_count} ta slayd bor. Hozirgi avtomatik tuzilma 15 slaydli shablonni talab qiladi."
        )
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
    output = BytesIO()
    presentation.save(output)
    return output.getvalue()
