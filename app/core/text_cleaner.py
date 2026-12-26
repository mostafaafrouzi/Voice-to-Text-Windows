import re

ZWNJ = "\u200c"  # نیم‌فاصله (Zero Width Non-Joiner)

# نقشه علائم نگارشی صوتی فارسی
PERSIAN_PUNCTUATION_MAP = [
    (r"\b(علامت\s+س[وؤ]ال|علامت\s+پرسش)\b", "؟"),
    (r"\b(علامت\s+تعجب)\b", "!"),
    (r"\b(سه\s+نقطه)\b", "..."),
    (r"\b(دو\s+نقطه)\b", ":"),
    (r"\b(علامت\s+نقطه)\b", "."),
    (r"\b(ویرگول|کاما)\b", "،"),
    (r"\b(برو\s+خط\s+بعد|خط\s+جدید|خط\s+بعد|سطر\s+بعد)\b", "\n"),
    (r"\b(پرانتز\s+باز)\b", "("),
    (r"\b(پرانتز\s+بسته)\b", ")"),
    (r"\b(گیومه\s+باز)\b", "«"),
    (r"\b(گیومه\s+بسته)\b", "»"),
    (r"\b(خط\s+تیره|خط\s+فاصله)\b", "-"),
]

# نقشه علائم نگارشی صوتی انگلیسی
ENGLISH_PUNCTUATION_MAP = [
    (r"\b(question\s+mark)\b", "?"),
    (r"\b(exclamation\s+mark|exclamation\s+point)\b", "!"),
    (r"\b(full\s+stop)\b", "."),
    (r"\b(comma)\b", ","),
    (r"\b(colon)\b", ":"),
    (r"\b(semicolon)\b", ";"),
    (r"\b(new\s+line|new\s+paragraph)\b", "\n"),
    (r"\b(open\s+parenthesis|open\s+bracket)\b", "("),
    (r"\b(close\s+parenthesis|close\s+bracket)\b", ")"),
    (r"\b(open\s+quote)\b", "\""),
    (r"\b(close\s+quote)\b", "\""),
    (r"\b(hyphen)\b", "-"),
    (r"\b(ellipsis|dot\s+dot\s+dot)\b", "..."),
]

# Commands that are also ordinary words: (word, symbol, words before, determiners before, words after).
# A neighbour from these sets means the word was dictated literally. Determiners only
# count when something follows, so "... همین نقطه" at the end of a phrase is still a command.
# Newlines come first so that a command followed by one is seen as the end of a phrase.
PERSIAN_AMBIGUOUS = [
    ("اینتر", "\n", {"دکمه", "دکمهٔ", "کلید"}, {"این", "آن", "یک"}, {"را", "رو", "بزن", "بزنید"}),
    ("نقطه", ".", {"در", "از", "به", "تا", "هر", "چند", "هیچ", "کدام", "بهترین", "مهمترین"},
     {"این", "آن", "یک", "همین", "همان"},
     {"ضعف", "قوت", "شروع", "پایان", "عطف", "اوج", "مقابل", "مشترک", "اتکا", "تماس", "جوش",
      "ذوب", "ها", "های", "هایی", "ای"}),
]
ENGLISH_AMBIGUOUS = [
    ("enter", "\n", {"please", "to", "can", "cannot", "will", "must", "should", "press", "hit", "not",
                     "the", "or", "i", "we", "they"}, set(), {"your", "into", "key", "button"}),
    ("period", ".", {"trial", "grace"},
     {"the", "a", "this", "that", "each", "every", "any", "same"}, {"of", "ended", "ends", "began", "lasted"}),
    ("dash", "-", {"the"}, set(), {"of"}),
]
AMBIGUOUS_COMMANDS = {entry[0] for entry in PERSIAN_AMBIGUOUS + ENGLISH_AMBIGUOUS}

# قوانین نیم‌فاصله فارسی
PERSIAN_PREFIX_RE = re.compile(r"\b(می|نمی)\s+([آ-ی])", re.UNICODE)
PERSIAN_PLURAL_RE = re.compile(r"([آ-ی])\s+(ها|های|هایی|هایم|هایت|هایش|هایمان|هایتان|هایشان)\b", re.UNICODE)
PERSIAN_COMPARATIVE_RE = re.compile(r"([آ-ی])\s+(تر|ترین|تری)\b", re.UNICODE)
PERSIAN_INDEFINITE_RE = re.compile(r"([هة])\s+(ای|ات|اش|ام|اید|اند)\b", re.UNICODE)

# ارقام
EN_TO_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
FA_TO_EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# نگاشت تصحیح خطاهای صوتی متداول اصطلاحات فنی در مدل‌های گفتاری فارسی
PERSIAN_TECH_CORRECTIONS = [
    (r"\b(سوئیت|سوئیز)\s+(به|روی|بین|کردن|کن|شدن|فیلد|برنامه|ورودی|تلگرام|نوت|تبدیل)\b", r"سوئیچ \2"),
    (r"\b(نوت\s*بوک)\b", "نوت‌بوک"),
    (r"\b(کلیپ\s*بورد)\b", "کلیپ‌بورد"),
]


def correct_common_persian_mishearings(text: str) -> str:
    """اصلاح هوشمند خطاهای شنیداری متداول اصطلاحات فنی."""
    result = text
    for pattern, repl in PERSIAN_TECH_CORRECTIONS:
        result = re.sub(pattern, repl, result, flags=re.UNICODE)
    return result


def _apply_ambiguous(text: str, commands: list, previous: str) -> str:
    """Replace command words unless their neighbours show they are ordinary words."""
    for word, symbol, before, determiners, after in commands:
        def replace(match):
            left = (previous + " " + text[:match.start()]).split()[-1:]
            following = re.match(r"[ \t]*(\w+)", text[match.end():])
            left = left[0].split(ZWNJ)[0].lower() if left else ""
            right = following.group(1).lower() if following else ""
            literal = left in before or right in after or (right and left in determiners)
            return match.group() if literal else symbol
        text = re.sub(rf"\b{word}\b", replace, text, flags=re.IGNORECASE)
    return text


def apply_persian_punctuation(text: str, previous: str = "") -> str:
    """تبدیل کلمات گفتاری علائم نگارشی به نمادها."""
    result = text
    for pattern, symbol in PERSIAN_PUNCTUATION_MAP:
        result = re.sub(pattern, symbol, result, flags=re.IGNORECASE)
    return _apply_ambiguous(result, PERSIAN_AMBIGUOUS, previous)


def apply_english_punctuation(text: str, previous: str = "") -> str:
    """Convert spoken punctuation words to symbols in English."""
    result = text
    for pattern, symbol in ENGLISH_PUNCTUATION_MAP:
        result = re.sub(pattern, symbol, result, flags=re.IGNORECASE)
    return _apply_ambiguous(result, ENGLISH_AMBIGUOUS, previous)


def apply_half_spaces(text: str) -> str:
    """تصحیح نیم‌فاصله‌ها در کلمات رایج فارسی (می‌شود، کتاب‌ها، سریع‌تر و ...)."""
    # پیشوندهای «می» و «نمی»
    text = PERSIAN_PREFIX_RE.sub(r"\1" + ZWNJ + r"\2", text)
    # پسوندهای جمع «ها»
    text = PERSIAN_PLURAL_RE.sub(r"\1" + ZWNJ + r"\2", text)
    # پسوندهای «تر» و «ترین»
    text = PERSIAN_COMPARATIVE_RE.sub(r"\1" + ZWNJ + r"\2", text)
    # پسوندهای کلمات منتهی به «ه» مانند «خانه‌ای»
    text = PERSIAN_INDEFINITE_RE.sub(r"\1" + ZWNJ + r"\2", text)
    return text


def needs_half_space(previous: str, following: str) -> bool:
    """Whether two separately delivered pieces of Persian text belong to one word."""
    left, right = previous.split()[-1:], following.split()[:1]
    if not left or not right or previous[-1].isspace() or following[0].isspace():
        return False
    return apply_half_spaces(f"{left[0]} {right[0]}") == left[0] + ZWNJ + right[0]


def fix_spacing(text: str) -> str:
    """تنظیم فواصل استاندارد اطراف علائم نگارشی."""
    # حذف فاصله قبل از نشانه‌های پایانی: . ، , ؟ ? ! : ; ) » ] }
    text = re.sub(r"[ \t]+([.،,؟!?:;\)»\]\}])", r"\1", text)
    # حذف فاصله بعد از نشانه‌های بازکننده: ( « [ { "
    text = re.sub(r"([(\«\[{])[ \t]+", r"\1", text)
    # ایجاد فاصله قبل از نشانه‌های بازکننده
    text = re.sub(r"([^\s\n(\«\[{])([(\«\[{])", r"\1 \2", text)
    # پاکسازی فاصله‌های متوالی
    text = re.sub(r"[ \t]+", " ", text)
    # پاکسازی فاصله‌های قبل و بعد از سطر جدید
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    return text.strip(" \t")


def capitalize_english(text: str) -> str:
    """حرف اول جملات انگلیسی را بزرگ می‌کند."""
    if not text:
        return text
    # Capitalize after start of string or after sentence ending punctuation (. ? !) followed by whitespace or newline
    def cap(match):
        return match.group(1) + match.group(2).upper()

    text = re.sub(r"(^|[.!?\n]\s*)([a-z])", cap, text)
    return text


def clean_text(
    text: str,
    language: str = "fa-IR",
    enable_punctuation: bool = True,
    enable_half_space: bool = True,
    persian_digits: bool = False,
    capitalize: bool = True,
    previous: str = "",
) -> str:
    """
    پردازش نهایی متن تشخیص داده شده متناسب با زبان و تنظیمات کاربر.
    previous متنی است که پیش از این بخش نوشته شده و فقط برای تشخیص فرمان‌ها به کار می‌رود.
    """
    if not text:
        return ""

    cleaned = text.strip()
    is_persian = language.startswith("fa")
    is_english = language.startswith("en")
    if is_persian:
        cleaned = cleaned.translate(str.maketrans("كي", "کی"))

    if enable_punctuation:
        if is_persian:
            cleaned = apply_persian_punctuation(cleaned, previous)
        elif is_english:
            cleaned = apply_english_punctuation(cleaned, previous)

    if is_persian:
        cleaned = correct_common_persian_mishearings(cleaned)

    if is_persian and enable_half_space:
        cleaned = apply_half_spaces(cleaned)

    cleaned = fix_spacing(cleaned)

    if is_english and capitalize:
        cleaned = capitalize_english(cleaned)

    if is_persian and persian_digits:
        # تبدیل اعداد لاتین به فارسی
        cleaned = cleaned.translate(FA_TO_EN_DIGITS).translate(EN_TO_FA_DIGITS)
    elif is_persian and not persian_digits:
        # گوگل برای فارسی ارقام عربی-هندی برمی‌گرداند — آن‌ها را به لاتین تبدیل کن
        cleaned = cleaned.translate(FA_TO_EN_DIGITS)

    return cleaned
