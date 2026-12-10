"""Validation helpers for AI-generated slide text."""
from __future__ import annotations

import re

from slide_structure import content_field, get_slide_structure


def _word_count(value: str) -> int:
    # Count Uzbek words with apostrophes as one token.
    return len(re.findall(r"[\wʻ’'-]+", value or "", flags=re.UNICODE))


def validate_slide_content(data: dict, slide_count: int) -> dict:
    """Validate the full 10–25 slide content contract."""
    structure = get_slide_structure(slide_count)
    if not isinstance(data, dict):
        raise ValueError("AI javobi JSON obyekt ko‘rinishida bo‘lishi kerak.")

    plans_count = structure["plans_count"]
    plan_parts = structure["plan_parts"]
    active_fields = [
        content_field(plan_number, part_number)
        for plan_number, part_count in enumerate(plan_parts, 1)
        for part_number in range(1, part_count + 1)
    ]
    required = ["KIRISH_MATNI", "XULOSA", "ADABIYOTLAR"]
    for index in range(1, plans_count + 1):
        required.extend((f"REJA_{index}", f"REJA_{index}_SARLAVHA"))
    required.extend(active_fields)

    for key in required:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Slayd matni yetishmayapti yoki matn turi noto‘g‘ri: {key}.")

    counts = {}
    warnings = []
    for key in ["KIRISH_MATNI", *active_fields, "XULOSA"]:
        count = _word_count(data[key])
        counts[key] = count
        if count < 8:
            raise ValueError(f"{key} juda qisqa: {count} ta so‘z. Mazmunni kengaytirish kerak.")
        if count > 500:
            raise ValueError(f"{key} juda uzun: {count} ta so‘z. Slayd matnini ixchamlashtirish kerak.")
        if count < 18 or len(data[key].strip()) < 350:
            warnings.append(f"{key}: {count} ta so‘z — matnni kengaytirish tavsiya etiladi.")

    titles = [
        data[f"REJA_{index}_SARLAVHA"].strip().casefold()
        for index in range(1, plans_count + 1)
    ]
    if len(set(titles)) != len(titles):
        raise ValueError("Reja sarlavhalari takrorlangan. Har bir reja alohida mavzuni yoritishi kerak.")

    normalized_bodies = [
        re.sub(r"\W+", "", data[key].casefold()) for key in active_fields
    ]
    if len(set(normalized_bodies)) != len(normalized_bodies):
        warnings.append("Ayrim asosiy slayd matnlari aynan takrorlangan; mazmuniy tahrir tavsiya etiladi.")

    # The JSON contract includes a stable maximum schema. Any unused plan or
    # content-part field must remain empty so stale text cannot leak into PPTX.
    active_set = set(active_fields)
    inactive_fields = []
    for plan_number in range(1, 6):
        if plan_number > plans_count:
            inactive_fields.extend((f"REJA_{plan_number}", f"REJA_{plan_number}_SARLAVHA"))
        for part_number in range(1, structure["max_parts"] + 1):
            key = content_field(plan_number, part_number)
            if key not in active_set:
                inactive_fields.append(key)

    for key in inactive_fields:
        value = data.get(key, "")
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError(f"{key} matn ko‘rinishida bo‘lishi kerak.")
        if value.strip():
            raise ValueError(f"{key} bu formatda ishlatilmaydi va bo‘sh qolishi kerak.")

    references = data["ADABIYOTLAR"].strip()
    reference_lines = [line.strip() for line in references.splitlines() if line.strip()]
    if len(reference_lines) < 3:
        raise ValueError("Adabiyotlar ro‘yxati kamida 3 ta manbani alohida qatorda ko‘rsatishi kerak.")
    normalized_references = [
        re.sub(
            r"[^\w]+",
            "",
            re.sub(r"^\s*(?:\d+|[ivxlcdm]+)[.)]\s*", "", line.casefold()),
            flags=re.UNICODE,
        )
        for line in reference_lines
    ]
    if any(not source for source in normalized_references):
        raise ValueError("Adabiyotlar ro‘yxatida nomi bo‘sh yoki raqamdan iborat manba bor.")
    if len(set(normalized_references)) != len(normalized_references):
        warnings.append("Adabiyotlar ro‘yxatida takroriy manba bor; tekshirish tavsiya etiladi.")

    return {
        "valid": True,
        "body_slide_count": len(active_fields),
        "plans_count": plans_count,
        "plan_parts": list(plan_parts),
        "word_counts": counts,
        "reference_count": len(reference_lines),
        "warnings": warnings,
    }
