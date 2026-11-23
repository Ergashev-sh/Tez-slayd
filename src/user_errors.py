"""Safe, user-friendly error messages for presentation generation."""

def user_facing_generation_error(error: Exception) -> str:
    """Hide implementation details while giving users a useful next step."""
    message = str(error or "").casefold()
    if "gemini_api_key" in message or "api key" in message or "api_key" in message:
        return "AI xizmati sozlamasida muammo bor. Administratorga xabar berildi."
    if any(token in message for token in ("429", "resource_exhausted", "quota", "rate limit")):
        return "AI xizmatining vaqtinchalik limiti to‘ldi. Birozdan keyin qayta urinib ko‘ring."
    if "503" in message and any(token in message for token in ("unavailable", "high demand", "overloaded")):
        return "AI xizmati hozir band. Iltimos, birozdan keyin qayta urinib ko‘ring."
    if any(token in message for token in ("timeout", "timed out", "connection", "503", "502", "504")):
        return "Tarmoq yoki AI xizmati vaqtincha ishlamayapti. Iltimos, birozdan keyin qayta urinib ko‘ring."
    if any(token in message for token in ("shablon", "presentation1.pptx")):
        return "Tanlangan PowerPoint shablonida muammo bor. Administratorga xabar bering."
    if any(token in message for token in ("pptx", "powerpoint", "zip", "slayd")):
        return "Taqdimot faylini tekshirishda xatolik yuz berdi. Boshqa shablon bilan qayta urinib ko‘ring."
    return "Ichki xatolik yuz berdi. Buyurtma raqamini administratorga yuboring."
