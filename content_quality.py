"""Validation helpers for AI-generated slide text."""
from __future__ import annotations

import re


def _word_count(value: str) -> int:
    # Count Uzbek words with apostrophes as one token.
    return len(re.findall(r"[\wʻ’'-]+", value or "", flags=re.UNICODE))


def validate_slide_content(data: dict, slide_count: int) -> dict:
    """Validate required structure and flag quality issues without rejecting usable drafts."""
    if isinstance(slide_count, bool) or slide_count not in (10, 15, 20):
        raise ValueError("Faqat 10, 15 yoki 20 slaydli taqdimot qo‘llab-quvvatlanadi.")
    if not isinstance(data, dict):
        raise ValueError("AI javobi JSON obyekt ko‘rinishida bo‘lishi kerak.")

    plans_count = 3 if slide_count == 10 else 5
    expected_parts = (
        [(1, ""), (2, ""), (3, ""), (3, "_2")]
        if slide_count == 10
        else (
            [(plan, part) for plan in range(1, 5) for part in ("", "_2")] + [(5, "")]
            if slide_count == 15
            else [(plan, part) for plan in range(1, 5) for part in ("", "_2", "_3")] + [(5, ""), (5, "_2")]
        )
    )
    required = ["KIRISH_MATNI", "XULOSA", "ADABIYOTLAR"]
    required += [f"REJA_{i}" for i in range(1, plans_count + 1)]
    required += [f"REJA_{i}_SARLAVHA" for i in range(1, plans_count + 1)]
    required += [f"REJA_{i}_MATN" for i in range(1, plans_count + 1)]
    for key in required:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Slayd matni yetishmayapti yoki matn turi noto‘g‘ri: {key}.")

    body_keys = [f"REJA_{i}_MATN{part}" for i, part in expected_parts]
    counts = {}
    warnings = []
    for key in ["KIRISH_MATNI", *body_keys, "XULOSA"]:
        count = _word_count(str(data.get(key, "")))
        counts[key] = count
        # Gemini sometimes produces concise Uzbek text. Reject only empty/near-empty
        # fields; short but meaningful content should not kill the whole order.
        if count < 8:
            raise ValueError(f"{key} juda qisqa: {count} ta so‘z. Mazmunni kengaytirish kerak.")
        if count > 120:
            raise ValueError(f"{key} juda uzun: {count} ta so‘z. Slayd matnini ixchamlashtirish kerak.")
        if count < 18:
            warnings.append(f"{key}: {count} ta so‘z — matnni kengaytirish tavsiya etiladi.")

    titles = [str(data[f"REJA_{i}_SARLAVHA"]).strip().casefold() for i in range(1, plans_count + 1)]
    if len(set(titles)) != len(titles):
        raise ValueError("Reja sarlavhalari takrorlangan. Har bir reja alohida mavzuni yoritishi kerak.")

    normalized_bodies = [re.sub(r"\W+", "", str(data[key]).casefold()) for key in body_keys]
    if len(set(normalized_bodies)) != len(normalized_bodies):
        warnings.append("Ayrim asosiy slayd matnlari aynan takrorlangan; mazmuniy tahrir tavsiya etiladi.")

    inactive_parts = (
        [f"REJA_{index}_MATN_2" for index in (1, 2)]
        if slide_count == 10
        else (["REJA_5_MATN_2"] if slide_count == 15 else ["REJA_5_MATN_3"])
    )
    for key in inactive_parts:
        value = data.get(key, "")
        if not isinstance(value, str):
            raise ValueError(f"{key} matn ko‘rinishida bo‘lishi kerak.")
        if value.strip():
            raise ValueError(f"{key} bu formatda ishlatilmaydi va bo‘sh qolishi kerak.")

    references = str(data["ADABIYOTLAR"]).strip()
    reference_lines = [line.strip() for line in references.splitlines() if line.strip()]
    if len(reference_lines) < 3:
        raise ValueError("Adabiyotlar ro‘yxati kamida 3 ta manbani alohida qatorda ko‘rsatishi kerak.")
    normalized_references = [
        re.sub(r"[^\w]+", "", re.sub(r"^\s*(?:\d+|[ivxlcdm]+)[.)]\s*", "", line.casefold()), flags=re.UNICODE)
        for line in reference_lines
    ]
    if any(not source for source in normalized_references):
        raise ValueError("Adabiyotlar ro‘yxatida nomi bo‘sh yoki raqamdan iborat manba bor.")
    if len(set(normalized_references)) != len(normalized_references):
        warnings.append("Adabiyotlar ro‘yxatida takroriy manba bor; tekshirish tavsiya etiladi.")

    return {
        "valid": True,
        "body_slide_count": len(body_keys),
        "word_counts": counts,
        "reference_count": len(reference_lines),
        "warnings": warnings,
    }
