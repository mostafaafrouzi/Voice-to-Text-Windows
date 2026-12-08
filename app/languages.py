SPEECH_LANGUAGES = {
    "fa-IR": "فارسی",
    "en-US": "English (US)",
    "en-GB": "English (UK)",
    "ar-SA": "العربية",
    "tr-TR": "Türkçe",
    "de-DE": "Deutsch",
    "fr-FR": "Français",
    "es-ES": "Español",
    "it-IT": "Italiano",
    "ru-RU": "Русский",
    "hi-IN": "हिन्दी",
    "ur-PK": "اردو",
    "ja-JP": "日本語",
    "ko-KR": "한국어",
    "zh-CN": "中文（简体）",
}


def language_name(code):
    return SPEECH_LANGUAGES.get(code, code)
