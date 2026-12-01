import json
import logging
import re
from io import BytesIO

from google import genai
from google.genai import types
from pptx import Presentation

from layout_engine import analyze_slide_layout
from quality_engine import apply_quality_pass, estimate_word_capacity
from src.config import settings
from src.gemini_retry import call_with_retry, _is_retryable, generate_content_with_retry
from content_quality import validate_slide_content
from design_system import build_design_system
from slide_structure import content_field, get_slide_structure
from universal_layout_engine import build_layout_plan
from src.templates.pptx_themes import apply_topic_visuals

logger = logging.getLogger("tez-slayd.presentation")
MODEL_NAME = settings.gemini_model  # Model .env dagi GEMINI_MODEL sozlamasidan olinadi.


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
    # Bound each Gemini HTTP request so a stalled API call cannot hold a job forever.
    # Har bir Gemini urinishini 60 soniyada cheklaymiz: uzoq osilib qolgan
    # so'rov butun navbatni bir necha daqiqaga band qilib qo'ymasligi kerak.
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60000),
    )
    structure = get_slide_structure(slide_count)
    plans_count = structure["plans_count"]
    plan_parts = structure["plan_parts"]
    max_parts = structure["max_parts"]
    keys = ["KIRISH_MATNI", "XULOSA", "ADABIYOTLAR"]
    for plan_number in range(1, 6):
        keys.extend((f"REJA_{plan_number}", f"REJA_{plan_number}_SARLAVHA"))
        keys.extend(
            content_field(plan_number, part_number)
            for part_number in range(1, max_parts + 1)
        )
    schema = {key: "string" for key in keys}
    distribution = "; ".join(
        f"{index}-reja: {count} ta mazmun slaydi"
        for index, count in enumerate(plan_parts, 1)
    )
    active_fields = [
        content_field(index, part)
        for index, count in enumerate(plan_parts, 1)
        for part in range(1, count + 1)
    ]
    active_fields_text = ", ".join(active_fields)
    inactive_fields_text = ", ".join(key for key in keys if key.startswith("REJA_") and key not in active_fields and not key.endswith("_SARLAVHA") and key.count("_") >= 2)
    prompt = f"""
Sen O‘zbekiston oliy ta’lim talabalari uchun ilmiy-uslubiy taqdimot matnini tayyorlaydigan mutaxassissan.
Mavzu: {topic}
Muallif: {author or "Ko‘rsatilmagan"}
Guruh: {group or "Ko‘rsatilmagan"}
Slaydlar soni: {slide_count}
Rejalar soni: {plans_count}
Asosiy mazmun taqsimoti: {distribution}

Faqat JSON obyekt qaytar. Markdown, izoh yoki code fence yozma.
JSON kalitlari aynan mana bular bo‘lsin: {json.dumps(schema, ensure_ascii=False)}
Talablar:
- Barcha qiymatlar o‘zbek tilida, lotin yozuvida va mazmunan puxta bo‘lsin.
- Faqat REJA_1...REJA_{plans_count} bandlari faol; qolgan reja maydonlari bo‘sh satr bo‘lsin.
- Har bir faol reja uchun SARLAVHA 3-7 so‘zdan iborat, aniq va takrorlanmas bo‘lsin.
- KIRISH_MATNI 55-75 so‘z: dolzarblik, maqsad va vazifani ixcham yorit.
- Har bir asosiy slaydning matni alohida yozilsin va 45-65 so‘zdan iborat bo‘lsin.
- Har bir asosiy slayd bitta asosiy g‘oyani yoritishi, oldingi slaydni takrorlamasligi va mavzuga bevosita xizmat qilishi shart.
- Asosiy mazmun slaydlari reja bandlariga quyidagicha taqsimlanadi: {distribution}.
- Faol kontent maydonlari: {active_fields_text}.
- Ishlatilmaydigan kontent maydonlari bo‘sh satr bo‘lsin: {inactive_fields_text}.
- Har bir asosiy slayd matnini 2-3 mazmunan farqli qisqa gap yoki kichik fikrlarga ajrat; ortiqcha paragraf yozma.
- Foiz, miqdor, statistika yoki taqqoslash qiymatini faqat ishonchli bo‘lsa kirit; raqam va faktlarni to‘qima. Ishonchli raqam bo‘lmasa, sabab-oqibat, jarayon yoki tushuncha izohini ber.
- XULOSA 55-75 so‘z bo‘lsin va asosiy natijalarni takrorlamasdan umumlashtirsin.
- ADABIYOTLAR 4-6 ta haqiqiy, tanilgan kitob yoki rasmiy manba nomidan iborat bo‘lsin. Soxta muallif, nashriyot, yil yoki URL to‘qima; ishonching komil bo‘lmagan bibliografik tafsilotni yozma.
- Har bir slaydga mos ixcham, ilmiy-uslubiy va tushunarli matn yoz.
"""
    def normalize_and_validate(candidate: dict) -> tuple[dict, dict]:
        if not isinstance(candidate, dict):
            raise ValueError("AI javobi JSON obyekt emas.")
        normalized = {}
        for key in keys:
            value = candidate.get(key, "")
            normalized[key] = str(value).strip() if value is not None else ""
        report = validate_slide_content(normalized, slide_count)
        return normalized, report

    data = {}
    initial_response_text = ""
    repair_context = "{}"

    # API/network failures are not content-validation failures. Do not waste two
    # extra Gemini calls trying to "repair" a request that never returned content.
    try:
        request_config = types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.4,
            max_output_tokens=8192,
            thinking_config=types.ThinkingConfig(thinking_level="LOW"),
        )
        # Asosiy model band bo‘lsa, ikkinchi barqaror modelga avtomatik o'tamiz.
        # Har modelda 3 urinish: 3 va 6 soniya backoff; jami kutish cheklangan.
        response = None
        last_api_error = None
        fallback_models = tuple(dict.fromkeys((MODEL_NAME, "gemini-3.8-flash")))
        for model_name in fallback_models:
            try:
                response = generate_content_with_retry(
                    client,
                    model=model_name,
                    contents=prompt,
                    config=request_config,
                    attempts=3,
                    base_delay=3.0,
                )
                logger.info("Gemini matni %s modeli orqali olindi.", model_name)
                break
            except Exception as model_error:
                last_api_error = model_error
                logger.warning(
                    "Gemini %s modeli muvaffaqiyatsiz: %s",
                    model_name, model_error,
                )
                if not _is_retryable(model_error):
                    raise
        if response is None:
            raise last_api_error or RuntimeError("Gemini javob qaytarmadi.")
    except Exception as api_error:
        logger.exception("Gemini API asosiy so‘rovda xato berdi.")
        raise RuntimeError(
            f"Gemini API so‘rovi bajarilmadi: {api_error}"
        ) from api_error

    initial_response_text = response.text or ""
    try:
        if not initial_response_text.strip():
            raise ValueError("Gemini bo‘sh javob qaytardi.")
        candidate = _extract_json(initial_response_text)
        # Keep the original candidate even if validation fails, so repair does not
        # discard fields that Gemini already generated correctly.
        repair_context = json.dumps(candidate, ensure_ascii=False)
        data, quality_report = normalize_and_validate(candidate)
        logger.info("AI matni sifat tekshiruvi: %s", quality_report)
    except Exception as initial_error:
        if initial_response_text and repair_context == "{}":
            # Malformed JSON cannot be serialized; pass the original text to repair.
            repair_context = initial_response_text[:12000]
        logger.warning(
            "Gemini javobi sifat tekshiruvidan o‘tmadi; tuzatish so‘raladi: %s",
            initial_error,
        )
        last_error = initial_error
        for attempt in range(1, 3):
            repair_prompt = f"""
Sen ilmiy taqdimot matnini tahrirlovchi mutaxassissan.
Mavzu: {topic}
Slaydlar soni: {slide_count}
Rejalar soni: {plans_count}
Asosiy mazmun taqsimoti: {distribution}
Avvalgi javobdagi aniq xato: {last_error}

SEN QAYTARISHING SHART BO‘LGAN JSON SXEMASI (barcha kalitlar majburiy):
{json.dumps(schema, ensure_ascii=False)}

Tuzatish qoidalari:
- Faqat yuqoridagi sxemadagi kalitlardan foydalan; barcha qiymatlar satr bo‘lsin.
- Faol reja bandlari, ularning SARLAVHA maydonlari va quyidagi kontent maydonlarining barchasi to‘ldirilsin: {active_fields_text}.
- Har bir faol MATN maydoni 18–95 so‘z bo‘lsin; kirish va xulosa ham mazmunli bo‘lsin.
- Reja sarlavhalari o‘zaro farqli, asosiy matnlar mazmunan takrorlanmasin.
- Ishlatilmaydigan maydonlar bo‘sh satr bo‘lsin: {inactive_fields_text}.
- ADABIYOTLAR kamida 3 ta haqiqiy manbadan iborat bo‘lsin; har biri alohida qatorda.
- Hech qanday izoh, Markdown yoki code fence yozma. Faqat to‘liq JSON obyekt qaytar.
- Mavjud to‘g‘ri ma’lumotlarni saqla; fakt yoki bibliografik tafsilot to‘qima.

Avvalgi Gemini javobi (JSON yoki xom matn):
{repair_context[:12000]}
"""
            try:
                repaired = generate_content_with_retry(
                    client, model=MODEL_NAME, contents=repair_prompt,
                    config={"response_mime_type": "application/json", "temperature": 0.15},
                )
                repaired_text = repaired.text or ""
                repaired_candidate = _extract_json(repaired_text)
                # Each attempt builds on the latest answer rather than retrying
                # the same broken initial response twice.
                repair_context = json.dumps(repaired_candidate, ensure_ascii=False)
                data, quality_report = normalize_and_validate(repaired_candidate)
                logger.info(
                    "Gemini matni %s-urinishda tuzatildi: %s",
                    attempt, quality_report,
                )
                break
            except Exception as repair_error:
                last_error = repair_error
                logger.warning(
                    "Gemini matnini tuzatish %s-urinishda muvaffaqiyatsiz: %s",
                    attempt, repair_error,
                )
        else:
            # Surface the final validator/API error to monitoring instead of
            # hiding it behind the generic retry message.
            logger.error(
                "Gemini matni ikki tuzatish urinishidan keyin ham yaroqsiz. "
                "Dastlabki xato: %s | Oxirgi xato: %s",
                initial_error, last_error,
            )
            raise ValueError(
                "AI javobi ikki tuzatish urinishidan keyin ham yaroqsiz. "
                f"Oxirgi sabab: {last_error}"
            ) from last_error
    data.update({
        "MAVZU": topic,
        "ISM_FAMILYA": author or "Ko‘rsatilmagan",
        "GURUH": group or "Ko‘rsatilmagan",
    })
    return data


def inspect_template(template_bytes: bytes) -> dict:
    """Analyze slide text, tables, images, geometry and approximate text capacity."""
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
            is_picture = str(getattr(shape, "shape_type", "")) == "PICTURE (13)"
            has_chart = bool(getattr(shape, "has_chart", False))
            x = round(shape.left / 914400, 2)
            y = round(shape.top / 914400, 2)
            width = round(shape.width / 914400, 2)
            height = round(shape.height / 914400, 2)
            text = shape.text.strip() if has_text else ""

            elements.append({
                "shape_id": shape.shape_id, "name": shape.name,
                "shape_type": str(shape.shape_type),
                "x": x, "y": y, "width": width, "height": height,
                "has_text": has_text, "text": text[:500],
                "has_table": has_table, "is_picture": is_picture, "has_chart": has_chart,
                "is_placeholder": bool(getattr(shape, "is_placeholder", False)),
            })

            text_parts = [text] if text else []
            if has_table:
                table_text = "\n".join(
                    cell.text.strip()
                    for row in shape.table.rows for cell in row.cells
                    if cell.text.strip()
                )
                if table_text:
                    text_parts.append(table_text)
            combined_text = "\n".join(text_parts)

            if combined_text or has_table:
                if combined_text:
                    has_markers = has_markers or bool(
                        re.search(r"\{\{[^{}]+\}\}", combined_text)
                    )
                font_sizes = [
                    run.font.size.pt
                    for paragraph in shape.text_frame.paragraphs
                    for run in paragraph.runs
                    if run.font.size is not None
                ] if has_text else []
                font_size_pt = max(font_sizes, default=18.0)
                shape_info = {
                    "shape_id": shape.shape_id, "name": shape.name,
                    "text": combined_text[:1600],
                    "x": x, "y": y, "width": width, "height": height,
                    "font_size_pt": round(font_size_pt, 1),
                    "word_capacity": estimate_word_capacity(width, height, font_size_pt),
                    "has_table": has_table,
                }
                if has_table:
                    row_count = len(shape.table.rows)
                    col_count = len(shape.table.columns)
                    cells = []
                    for row_index, row in enumerate(shape.table.rows):
                        for col_index, cell in enumerate(row.cells):
                            cell_sizes = [
                                run.font.size.pt
                                for paragraph in cell.text_frame.paragraphs
                                for run in paragraph.runs
                                if run.font.size is not None
                            ]
                            cell_font = max(cell_sizes, default=font_size_pt)
                            cells.append({
                                "row": row_index, "column": col_index,
                                "text": cell.text.strip()[:500],
                                "word_capacity": estimate_word_capacity(
                                    width / max(1, col_count),
                                    height / max(1, row_count), cell_font,
                                ),
                            })
                    shape_info["table_cells"] = cells
                target.append(shape_info)

            if getattr(shape, "shape_type", None) == 6:
                collect(shape.shapes, target, elements)

    for slide_no, slide in enumerate(presentation.slides, 1):
        shapes = []
        elements = []
        collect(slide.shapes, shapes, elements)
        slides.append({
            "slide": slide_no, "shapes": shapes, "elements": elements,
            "layout": analyze_slide_layout(elements, slide_width, slide_height),
        })

    return {
        "slide_count": len(presentation.slides),
        "slide_width": slide_width, "slide_height": slide_height,
        "has_markers": has_markers, "slides": slides,
    }


def translate_template_to_uzbek(api_key: str, template_bytes: bytes) -> bytes:
    """Translate editable PPTX text to Uzbek Latin while preserving the slide design."""
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY topilmadi; shablonni o‘zbekchalashtirish bajarilmadi.")

    presentation = Presentation(BytesIO(template_bytes))
    paragraphs = []

    def collect(shapes, slide_number: int) -> None:
        for shape in shapes:
            if getattr(shape, "has_text_frame", False):
                for paragraph_index, paragraph in enumerate(shape.text_frame.paragraphs):
                    value = paragraph.text.strip()
                    if not value or re.fullmatch(r"[\W_\d]+", value, flags=re.UNICODE):
                        continue
                    if re.fullmatch(r"\{\{\s*[^{}]+\s*\}\}", value):
                        continue
                    paragraphs.append((
                        f"s{slide_number}_sh{shape.shape_id}_p{paragraph_index}",
                        paragraph,
                        value,
                    ))
            if getattr(shape, "has_table", False):
                for row_index, row in enumerate(shape.table.rows):
                    for column_index, cell in enumerate(row.cells):
                        for paragraph_index, paragraph in enumerate(cell.text_frame.paragraphs):
                            value = paragraph.text.strip()
                            if not value or re.fullmatch(r"[\W_\d]+", value, flags=re.UNICODE):
                                continue
                            if re.fullmatch(r"\{\{\s*[^{}]+\s*\}\}", value):
                                continue
                            paragraphs.append((
                                f"s{slide_number}_sh{shape.shape_id}_r{row_index}_c{column_index}_p{paragraph_index}",
                                paragraph,
                                value,
                            ))
            if getattr(shape, "shape_type", None) == 6:
                collect(shape.shapes, slide_number)

    for slide_number, slide in enumerate(presentation.slides, 1):
        collect(slide.shapes, slide_number)

    if not paragraphs:
        output = BytesIO()
        presentation.save(output)
        return output.getvalue()
    if len(paragraphs) > 300:
        raise ValueError(
            f"Shablonda {len(paragraphs)} ta matn bo‘lagi bor. "
            "Xavfsiz tarjima uchun 300 tadan oshmasligi kerak."
        )

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60000),
    )
    translated = {}
    batch_size = 30
    for offset in range(0, len(paragraphs), batch_size):
        batch = paragraphs[offset:offset + batch_size]
        source = [{"id": key, "text": value} for key, _paragraph, value in batch]
        prompt = f"""
Sen professional o‘zbek tili muharriri va PowerPoint lokalizatsiyasi mutaxassissisan.
Quyidagi slayd matnlarini ravon, tabiiy, imloviy to‘g‘ri o‘zbek tiliga (lotin yozuvi) tarjima qil.

Qoidalar:
- Har bir matnning ma’nosi va faktlarini saqla; yangi fakt qo‘shma.
- {{...}} ko‘rinishidagi barcha shablon markerlarini aynan o‘z holida saqla.
- Ismlar, tashkilotlar, brendlar, URL manzillar, raqamlar va formulalarni o‘zgartirma.
- Sarlavhalarni qisqa, slaydga mos va professional qil.
- Matn uzunligini imkon qadar asl hajmiga yaqin saqla; dizayn maydoniga sig‘ishi kerak.
- O‘zbekcha matn allaqachon to‘g‘ri bo‘lsa, uni keraksiz qayta yozma.
- Har bir ID uchun aynan bitta tarjima qaytar. Hech bir ID tushib qolmasin.

Kirish ma’lumotlari:
{json.dumps(source, ensure_ascii=False)}

Faqat quyidagi JSON formatida javob ber:
{{"translations":[{{"id":"s1_sh2_p0","text":"Tarjima"}}]}}
"""
        response = generate_content_with_retry(
            client,
            model=MODEL_NAME,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "temperature": 0.1,
                "max_output_tokens": 8192,
            },
        )
        payload = _extract_json(response.text or "")
        rows = payload.get("translations", [])
        if not isinstance(rows, list):
            raise ValueError("Shablon tarjimasi noto‘g‘ri JSON formatida qaytdi.")
        for item in rows:
            if not isinstance(item, dict):
                continue
            key, value = item.get("id"), item.get("text")
            if isinstance(key, str) and isinstance(value, str) and value.strip():
                translated[key] = value.strip()

    missing = [key for key, _paragraph, _value in paragraphs if key not in translated]
    if missing:
        raise ValueError(
            "Shablon tarjimasi to‘liq emas. Yetishmayotgan matnlar: "
            + ", ".join(missing[:8])
        )

    for key, paragraph, original in paragraphs:
        value = translated[key]
        if value == original:
            continue
        if paragraph.runs:
            paragraph.runs[0].text = value
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.text = value

    output = BytesIO()
    presentation.save(output)
    logger.info("PowerPoint shablonining %s ta matn bo‘lagi o‘zbekchalashtirildi.", len(paragraphs))
    return output.getvalue()



def _sanitize_template_placements(placements, template_info: dict, slide_order: list[int], layout_plan: dict | None = None) -> dict:
    """Keep AI text only in real text regions and valid table cells."""
    if not isinstance(placements, list):
        return {}

    allowed_slides = set(slide_order)
    slide_lookup = {slide.get("slide"): slide for slide in template_info.get("slides", [])}
    planned_text_regions = {}
    planned_table_regions = {}
    if isinstance(layout_plan, dict):
        for plan in layout_plan.get("plans", []):
            if not isinstance(plan, dict):
                continue
            source_slide = plan.get("source_template_slide")
            regions = plan.get("target_regions") if isinstance(plan.get("target_regions"), dict) else {}
            planned_text_regions[source_slide] = {
                region.get("shape_id") for region in regions.get("text", [])
                if isinstance(region, dict) and isinstance(region.get("shape_id"), int)
            }
            planned_table_regions[source_slide] = {
                region.get("shape_id") for region in regions.get("tables", [])
                if isinstance(region, dict) and isinstance(region.get("shape_id"), int)
            }
    clean = {}
    allowed_text_roles = {"title", "main_content", "content", "small_text", "label"}

    for item in placements:
        if not isinstance(item, dict):
            continue
        slide_no = item.get("slide")
        shape_id = item.get("shape_id")
        value = item.get("text")
        if (not isinstance(slide_no, int) or isinstance(slide_no, bool)
                or not isinstance(shape_id, int) or isinstance(shape_id, bool)
                or not isinstance(value, str)):
            continue
        value = value.strip()
        if not value or slide_no not in allowed_slides:
            continue

        slide_info = slide_lookup.get(slide_no)
        if not slide_info:
            continue
        shape_info = next(
            (shape for shape in slide_info.get("shapes", [])
             if shape.get("shape_id") == shape_id), None
        )
        element_info = next(
            (element for element in slide_info.get("elements", [])
             if element.get("shape_id") == shape_id), None
        )
        role_info = next(
            (region for region in slide_info.get("layout", {}).get("text_regions", [])
             if region.get("shape_id") == shape_id), None
        )
        if not shape_info or not element_info:
            continue

        if "cell_row" in item or "cell_column" in item:
            if isinstance(layout_plan, dict) and shape_id not in planned_table_regions.get(slide_no, set()):
                continue
            row_index, col_index = item.get("cell_row"), item.get("cell_column")
            if (not isinstance(row_index, int) or isinstance(row_index, bool)
                    or not isinstance(col_index, int) or isinstance(col_index, bool)
                    or not shape_info.get("has_table")):
                continue
            valid_cells = {
                (cell.get("row"), cell.get("column"))
                for cell in shape_info.get("table_cells", [])
            }
            if (row_index, col_index) not in valid_cells:
                continue
            cell_info = next(
                (cell for cell in shape_info.get("table_cells", [])
                 if cell.get("row") == row_index and cell.get("column") == col_index),
                {},
            )
            cell_capacity = int(cell_info.get("word_capacity") or 0)
            if cell_capacity and len(value.split()) > cell_capacity:
                continue
            clean[f"{slide_no}:{shape_id}:{row_index}:{col_index}"] = value[:1500]
            continue

        # The selected layout plan is the authoritative allow-list for content regions.
        if isinstance(layout_plan, dict) and shape_id not in planned_text_regions.get(slide_no, set()):
            continue
        # Never allow AI to overwrite footers, logos, images, decoration or tables.
        if (shape_info.get("has_table")
                or not element_info.get("has_text")
                or not role_info
                or role_info.get("role") not in allowed_text_roles):
            continue
        capacity = int(role_info.get("word_capacity") or shape_info.get("word_capacity") or 0)
        if capacity and len(value.split()) > capacity:
            continue
        clean[f"{slide_no}:{shape_id}"] = value[:5000]

    return clean


def _extract_grounded_chart_values(text: str) -> list[dict]:
    """Extract only two or more positive values that explicitly share one unit."""
    pattern = re.compile(
        r"(?<![\w])(?P<value>\d{1,4}(?:[.,]\d+)?)\s*(?P<unit>%|foiz|ta|mln|million|milliard|km|kg|tonna|soat)(?=$|[^\w])",
        re.IGNORECASE,
    )
    metrics = []
    for match in pattern.finditer(str(text or "")):
        value = float(match.group("value").replace(",", "."))
        if value <= 0:
            continue
        unit = match.group("unit").casefold()
        before = str(text)[:match.start()]
        label = re.split(r"[.!?;,:]\s*", before)[-1].strip()
        label = " ".join(label.split()[-4:]) or f"Ko‘rsatkich {len(metrics) + 1}"
        metrics.append({"label": label[:28], "value": value, "unit": unit})
        if len(metrics) >= 4:
            break
    if len(metrics) < 2 or len({item["unit"] for item in metrics}) != 1:
        return []
    return metrics


def build_semantic_slide_sequence(replacements: dict, slide_count: int, topic: str = "") -> list[dict]:
    """Translate Phase 1 content fields into the shared semantic slide contract."""
    structure = get_slide_structure(slide_count)
    semantic_slides = [
        {"role": "title", "title": replacements.get("MAVZU", topic),
         "body": replacements.get("MUALLIF", "")},
        {"role": "agenda", "title": "Reja", "bullets": [
            replacements.get(f"REJA_{number}_SARLAVHA", "")
            for number in range(1, structure["plans_count"] + 1)
        ]},
        {"role": "introduction", "title": "Kirish",
         "body": replacements.get("KIRISH_MATNI", replacements.get("KIRISH", ""))},
    ]
    for plan_number, part_count in enumerate(structure["plan_parts"], 1):
        for part_number in range(1, part_count + 1):
            field = content_field(plan_number, part_number)
            body = replacements.get(field, "")
            semantic_slide = {
                "role": "content",
                "title": replacements.get(f"REJA_{plan_number}_SARLAVHA", ""),
                "body": body,
            }
            chart_values = _extract_grounded_chart_values(body)
            if chart_values:
                semantic_slide["values"] = chart_values
            semantic_slides.append(semantic_slide)
    semantic_slides.extend([
        {"role": "conclusion", "title": "Xulosa", "body": replacements.get("XULOSA", "")},
        {"role": "references", "title": "Foydalanilgan adabiyotlar", "body": replacements.get("ADABIYOTLAR", "")},
        {"role": "thanks", "title": "E’tiboringiz uchun rahmat"},
    ])
    if len(semantic_slides) != slide_count:
        raise ValueError("Semantik slaydlar soni so‘ralgan taqdimot hajmiga mos emas.")
    return semantic_slides


def build_builtin_template_mapping(slide_count: int, replacements: dict, template_info: dict) -> dict:
    """Plan built-in PPTX themes against their fixed, purpose-built slide order."""
    source_count = int(template_info.get("slide_count", 0))
    if source_count != slide_count:
        raise ValueError(
            f"Ichki dizayn shabloni {source_count} ta slaydli; {slide_count} ta slayd talab qilindi."
        )
    semantic_slides = build_semantic_slide_sequence(replacements, slide_count)
    fixed_template = dict(template_info)
    fixed_template["slides"] = [dict(slide) for slide in template_info.get("slides", [])]
    fixed_template["fixed_slide_order"] = True
    # The built-in theme reserves this exact right-hand panel for its editable
    # topic visual. It is virtual metadata, not a new or modified design object.
    for source_slide in fixed_template["slides"]:
        slide_number = source_slide.get("slide")
        if isinstance(slide_number, int) and 4 <= slide_number <= slide_count - 3:
            layout = dict(source_slide.get("layout") or {})
            layout["visual_regions"] = [{
                "region_id": "builtin_topic_visual_panel",
                "kind": "reserved_visual_panel",
                "x": 7.25, "y": 1.85, "width": 5.25, "height": 4.65,
            }]
            source_slide["layout"] = layout
    layout_plan = build_layout_plan(semantic_slides, fixed_template)
    layout_plan["renderer"] = "builtin_pptx"
    planned_order = [plan.get("source_template_slide") for plan in layout_plan["plans"]]
    expected_order = list(range(1, slide_count + 1))
    if planned_order != expected_order or layout_plan["unassigned_slide_count"]:
        raise ValueError("Ichki dizayn maketlari Universal Layout Engine tekshiruvidan o‘tmadi.")
    return {"slide_order": planned_order, "placements": {}, "layout_plan": layout_plan}


def generate_template_mapping(api_key: str, topic: str, slide_count: int,
                              replacements: dict, template_info: dict) -> dict:
    """Select source layouts for the requested output and map text shapes when markers are absent."""
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY .env faylida topilmadi.")
    source_count = int(template_info.get("slide_count", 0))
    get_slide_structure(slide_count)
    if source_count < slide_count:
        raise ValueError(
            f"Shablonda {source_count} ta slayd bor. {slide_count} slaydli taqdimot uchun "
            f"kamida {slide_count} ta maket slaydi kerak. Kam slaydli shablonlarni takrorlash "
            "imkoniyati keyingi bosqichda qo‘shiladi."
        )

    # Build a renderer-neutral semantic plan before global source-slide assignment.
    semantic_slides = build_semantic_slide_sequence(replacements, slide_count, topic)
    layout_plan = build_layout_plan(semantic_slides, template_info)
    planned_order = [plan.get("source_template_slide") for plan in layout_plan.get("plans", [])]
    if (len(planned_order) != slide_count
            or any(not isinstance(value, int) or isinstance(value, bool) for value in planned_order)
            or len(set(planned_order)) != slide_count):
        raise ValueError("Universal Layout Engine shablon slaydlarini noyob tarzda taqsimlay olmadi.")

    client = genai.Client(api_key=api_key)
    prompt = f"""
Sen professional PowerPoint dizayn tahlilchisisan.
Mavzu: {topic}
Yakuniy taqdimot: {slide_count} ta slayd.
Shablon: {source_count} ta slayd.

Mazmun:
{json.dumps(replacements, ensure_ascii=False)}

Shablonning har bir slaydi, barcha obyektlari, layout rollari va matn sig‘imlari:
{json.dumps(template_info, ensure_ascii=False)}

Taqdimot dizayn tizimi va slayd arxetiplari:
{json.dumps(build_design_system(template_info, slide_count), ensure_ascii=False)}

Universal Layout Engine tavsiyalari (renderer-neutral, deterministik):
{json.dumps(layout_plan, ensure_ascii=False)}

Layout rejasidan foydalanish qoidalari:
- selected_archetype va selection_reason tavsiyalarini hisobga ol.
- slide_order Universal Layout Engine bergan manba tartibiga aynan teng bo‘lishi shart: {json.dumps(planned_order)}. Uni o‘zgartirma.
- target_regions ichidagi hududlardan tashqariga matn joylashtirma.
- fallback mavjud bo‘lsa, jadval/diagramma/taqqoslashni majburlama; xavfsiz sodda maket tanla.
- Layout tavsiyasi shablonning asl dizaynini o‘zgartirishga ruxsat bermaydi.

Dizayn tizimi bo‘yicha qo‘shimcha qoidalar:
- Har bir slaydning vazifasiga mos arxetipni tanla: title, agenda, introduction,
  single_focus, two_column, comparison, process, visual_story, data_table,
  conclusion, references yoki thanks.
- Barcha slaydlarda vizual til izchil bo‘lsin: sarlavha ierarxiyasi, matn zichligi,
  bo‘sh joy, rang va tipografik uslubni shablondagi mavjud dizaynga mos saqla.
- Bir xil ko‘rinishdagi mazmun slaydlarini ketma-ket takrorlama; jadval va rasmlarni
  faqat ular mavjud va mazmunga mos bo‘lsa tanla.
- Dizayn tizimi tavsiyalari shablon geometriyasidan ustun emas: mavjud obyektlarni
  ko‘chirma, o‘lchamini yoki rangini o‘zgartirma, yangi element qo‘shma.

VAZIFA:
1. slide_order uchun Universal Layout Engine belgilagan aynan shu manba tartibini qaytar: {json.dumps(planned_order)}. Boshqa slayd tanlama.
2. Ularni quyidagi tartibga mosla:
   - 1: titul
   - 2: reja
   - 3: kirish
   - keyingi slaydlar: asosiy mazmun
   - asosiy mazmundan keyin: xulosa
   - xulosadan keyin: adabiyotlar
   - eng oxiri: "E’tiboringiz uchun rahmat"
3. Har bir tanlangan slaydning vazifasiga eng mos dizaynni tanla. Geometriya, matn maydonlari
   soni, ularning o‘lchami, jadval va boshqa elementlarni hisobga ol.
4. Slayd raqamlarini takrorlama. slide_order ichida asl PPTXdagi 1 dan boshlanuvchi raqamlar bo‘lsin.
5. Layout rollarini (title, main_content, content, image, table, decoration, footer) hisobga ol.
   Matnni rasm, bezak yoki footer hududiga yozma. Har bir matn maydoni uchun word_capacity
   qiymatini hisobga ol va undan ortiq matn bermagin. Jadval kataklarini alohida to‘ldir.
6. Matn bloklarida {{{{MAVZU}}}}, {{{{KIRISH_MATNI}}}}, {{{{XULOSA}}}}, {{{{ADABIYOTLAR}}}},
   {{{{REJA_1_MATN}}}} kabi markerlar bo‘lsa, ularni o‘zgartirma.
7. Markerlar bo‘lmasa, faqat haqiqiy matn joylarini to‘ldir. Bezak, logotip, footer, raqam,
   sana va dizayn elementlarini o‘zgartirma. Har bir matn maydoniga mos yakuniy matn ber.
8. Har bir slaydning matn joylari yetarli bo‘lmasa, keraksiz matn bloklarini to‘ldirma.
9. Yakuniy "rahmat" slaydini mazmun bilan to‘ldirma.

FAQAT JSON qaytar:
{{
  "slide_order": [1, 2, 3],
  "placements": [
    {{"slide": 1, "shape_id": 2, "text": "Oddiy matn maydoni"}},
    {{"slide": 2, "shape_id": 7, "cell_row": 0, "cell_column": 1, "text": "Jadval katagi"}}
  ]
}}
slide_order ichida aynan {slide_count} ta noyob asl slayd raqami bo‘lishi shart.
placements markerli shablon uchun bo‘sh massiv bo‘lishi mumkin.
"""
    response = generate_content_with_retry(client,
        model=MODEL_NAME, contents=prompt,
        config={"response_mime_type": "application/json", "temperature": 0.15},
    )
    data = _extract_json(response.text)
    raw_order = data.get("slide_order", [])
    if not isinstance(raw_order, list):
        raise ValueError("Gemini shablon slaydlar ketma-ketligini noto‘g‘ri qaytardi.")
    if (not all(isinstance(value, int) and not isinstance(value, bool) for value in raw_order)):
        raise ValueError("Gemini slayd raqamlarini noto‘g‘ri qaytardi.")
    slide_order = list(raw_order)
    if (slide_order != planned_order):
        raise ValueError("Gemini Universal Layout Engine belgilagan slayd tartibini o‘zgartirdi; xavfsizlik uchun davom etilmadi.")
    if (len(slide_order) != slide_count or len(set(slide_order)) != slide_count
            or any(value < 1 or value > source_count for value in slide_order)):
        raise ValueError("Shablondan kerakli slayd maketlarini ishonchli tanlab bo‘lmadi.")

    clean = _sanitize_template_placements(
        data.get("placements", []), template_info, slide_order, layout_plan
    )

    if not template_info.get("has_markers") and not clean:
        raise ValueError("Gemini shablondagi matn joylarini aniqlay olmadi.")
    return {"slide_order": slide_order, "placements": clean, "layout_plan": layout_plan}



def _apply_shape_replacements(presentation, replacements: dict) -> None:
    def apply(shapes, slide_no):
        for shape in shapes:
            key = f"{slide_no}:{shape.shape_id}"
            value = replacements.get(key)
            if value is not None and getattr(shape, "has_text_frame", False):
                frame = shape.text_frame
                if frame.paragraphs:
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
            if getattr(shape, "has_table", False):
                for row_index, row in enumerate(shape.table.rows):
                    for col_index, cell in enumerate(row.cells):
                        cell_key = f"{slide_no}:{shape.shape_id}:{row_index}:{col_index}"
                        cell_value = replacements.get(cell_key)
                        if cell_value is not None and cell.text_frame.paragraphs:
                            paragraph = cell.text_frame.paragraphs[0]
                            if paragraph.runs:
                                paragraph.runs[0].text = cell_value
                                for run in paragraph.runs[1:]:
                                    run.text = ""
                            else:
                                paragraph.text = cell_value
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


def build_presentation(
    template_bytes: bytes,
    replacements: dict,
    slide_count: int,
    shape_replacements: dict | None = None,
    slide_order: list[int] | None = None,
    theme_code: str | None = None,
    layout_plan: dict | None = None,
) -> bytes:
    presentation = Presentation(BytesIO(template_bytes))
    source_count = len(presentation.slides)
    # Never mutate the caller's mapping: it may be reused for another template.
    replacements = dict(replacements or {})
    get_slide_structure(slide_count)
    if slide_order is None:
        if source_count == slide_count:
            slide_order = list(range(1, source_count + 1))
        elif source_count == 15 and slide_count == 10:
            # Eski 15 slaydli standart shablon bilan orqaga moslik.
            slide_order = [1, 2, 3, 4, 6, 8, 10, 13, 14, 15]
        else:
            raise ValueError("Shablon slaydlarini tanlash tahlili topilmadi.")
    valid_order = (
        isinstance(slide_order, (list, tuple))
        and len(slide_order) == slide_count
        and all(isinstance(number, int) and not isinstance(number, bool) for number in slide_order)
    )
    if not valid_order:
        raise ValueError("Tanlangan shablon slaydlari ro‘yxati noto‘g‘ri.")
    if (len(set(slide_order)) != slide_count
            or any(number < 1 or number > source_count for number in slide_order)):
        raise ValueError("Tanlangan shablon slaydlari ro‘yxati noto‘g‘ri.")
    if layout_plan is not None:
        plans = layout_plan.get("plans") if isinstance(layout_plan, dict) else None
        if not isinstance(plans, list) or len(plans) != slide_count:
            raise ValueError("Universal Layout Engine rejasi slaydlar soniga mos emas.")
        planned_order = [plan.get("source_template_slide") if isinstance(plan, dict) else None for plan in plans]
        output_numbers = [plan.get("output_slide") if isinstance(plan, dict) else None for plan in plans]
        if planned_order != list(slide_order) or output_numbers != list(range(1, slide_count + 1)):
            raise ValueError("PPTX slayd tartibi Universal Layout Engine rejasiga mos emas.")
        if len([number for number in planned_order if number is not None]) != len(set(planned_order)):
            raise ValueError("Universal Layout Engine manba maketlarini takroran belgiladi.")

    # Avval asl slayd raqamlariga bog‘langan matnlarni joylaymiz.
    if shape_replacements:
        _apply_shape_replacements(presentation, shape_replacements)

    # Faqat tanlangan slaydlarni qoldiramiz, so‘ng AI belgilagan tartibda joylaymiz.
    selected = set(int(number) for number in slide_order)
    for index in range(source_count - 1, -1, -1):
        if index + 1 not in selected:
            _remove_slide(presentation, index)

    slide_ids = presentation.slides._sldIdLst
    # O‘chirilmagan slaydlar asl tartibda qoladi; ularni AI tanlagan tartibda qayta yig‘amiz.
    current_order = sorted(selected)
    element_by_number = dict(zip(current_order, list(slide_ids)))
    for element in list(slide_ids):
        slide_ids.remove(element)
    for number in slide_order:
        slide_ids.append(element_by_number[int(number)])


    if slide_count == 10:
        # 10 slaydli tuzilmada uchinchi rejaning ikkinchi qismi 4-mazmun slaydiga chiqadi.
        replacements["REJA_4_SARLAVHA"] = replacements.get("REJA_3_SARLAVHA", "")
        replacements["REJA_4_MATN"] = replacements.get("REJA_3_MATN_2", "")
        replacements["REJA_4"] = ""
        replacements["REJA_5"] = ""
        replacements["REJA_5_SARLAVHA"] = ""
        replacements["REJA_5_MATN"] = ""

    for slide in presentation.slides:
        for shape in slide.shapes:
            _replace_in_shape(shape, replacements)

    if theme_code:
        visual_report = apply_topic_visuals(
            presentation, replacements, theme_code, slide_count, layout_plan=layout_plan
        )
        logger.info("Mavzuga mos vizual elementlar: %s", visual_report)

    remaining = sorted(set(re.findall(r"\{\{[^{}]+\}\}", _all_text(presentation))))
    if remaining:
        raise ValueError("Shablonda almashtirilmagan belgilar qoldi: " + ", ".join(remaining[:12]))
    if len(presentation.slides) != slide_count:
        raise ValueError(f"Yakuniy slaydlar soni noto‘g‘ri: {len(presentation.slides)}")
    quality_report = apply_quality_pass(presentation)
    logger.info("Taqdimot sifat tekshiruvi: %s", quality_report)
    output = BytesIO()
    presentation.save(output)
    return output.getvalue()

