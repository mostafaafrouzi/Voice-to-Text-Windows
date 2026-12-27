import unittest
from app.core.text_cleaner import clean_text, ZWNJ


class TestTextCleaner(unittest.TestCase):
    def test_persian_punctuation(self):
        # نقطه
        res = clean_text("سلام نقطه حال شما چطوره علامت سوال", language="fa-IR")
        self.assertEqual(res, "سلام. حال شما چطوره؟")

        # ویرگول
        res = clean_text("سیب ویرگول پرتقال و موز", language="fa-IR")
        self.assertEqual(res, "سیب، پرتقال و موز")

        # علامت تعجب
        res = clean_text("چه روز قشنگی علامت تعجب", language="fa-IR")
        self.assertEqual(res, "چه روز قشنگی!")

        # برو خط بعد
        res = clean_text("خط اول برو خط بعد خط دوم", language="fa-IR")
        self.assertEqual(res, "خط اول\nخط دوم")

        # پرانتز
        res = clean_text("ایران پرانتز باز پایتخت تهران پرانتز بسته کشوری زیباست", language="fa-IR")
        self.assertEqual(res, "ایران (پایتخت تهران) کشوری زیباست")

    def test_ordinary_persian_words_are_not_commands(self):
        for text in ("نقطه ضعف من این است", "این نقطه شروع کار است", "دکمه اینتر را بزن",
                     "از نقطه صفر شروع کردیم", "نقطه های قرمز"):
            result = clean_text(text, language="fa-IR", enable_half_space=False)
            self.assertEqual(result, text)

    def test_persian_commands_still_work_anywhere(self):
        for text, expected in (
            ("سلام نقطه به خانه رفتم نقطه", "سلام. به خانه رفتم."),
            ("منظورم همین نقطه", "منظورم همین."),
            ("منظورم همین نقطه خط جدید سلام", "منظورم همین.\nسلام"),
            ("پایان نقطه اینتر", "پایان.\n"),
            ("سلام علامت نقطه ضعف دارم", "سلام. ضعف دارم"),
            ("نقطه", "."), ("اینتر", "\n"), ("سه نقطه", "..."), ("دو نقطه", ":"),
        ):
            self.assertEqual(clean_text(text, language="fa-IR"), expected)

    def test_previous_text_decides_a_split_command(self):
        self.assertEqual(clean_text("نقطه خوبی", language="fa-IR", previous=" این"), "نقطه خوبی")
        self.assertEqual(clean_text("نقطه خوبی", language="fa-IR", previous=" سلام"), ". خوبی")

    def test_ordinary_english_words_are_not_commands(self):
        for text in ("the trial period ended", "please enter your name", "a dash of salt", "this period was hard"):
            self.assertEqual(clean_text(text, language="en-US", capitalize=False), text)
        for text, expected in (("see you next time period", "see you next time."), ("hello enter goodbye", "hello\ngoodbye"),
                               ("done period new line next", "done.\nnext"), ("one dash two", "one - two")):
            self.assertEqual(clean_text(text, language="en-US", capitalize=False), expected)

    def test_persian_half_space(self):
        res = clean_text("من به خانه می روم و کتاب ها را می خوانم", language="fa-IR")
        expected = f"من به خانه می{ZWNJ}روم و کتاب{ZWNJ}ها را می{ZWNJ}خوانم"
        self.assertEqual(res, expected)

        res = clean_text("این کار راحت تر و سریع ترین راه است", language="fa-IR")
        expected = f"این کار راحت{ZWNJ}تر و سریع{ZWNJ}ترین راه است"
        self.assertEqual(res, expected)

    def test_english_punctuation_and_caps(self):
        res = clean_text("hello world period how are you question mark", language="en-US")
        self.assertEqual(res, "Hello world. How are you?")

        res = clean_text("item one comma item two and item three", language="en-US")
        self.assertEqual(res, "Item one, item two and item three")

        res = clean_text("first line new line second line", language="en-US")
        self.assertEqual(res, "First line\nSecond line")

    def test_complex_real_scenario(self):
        spoken = "سلام چطوری ویرگول فردا می بینمت نقطه برو خط بعد ساعت چهار منتظرم علامت تعجب"
        expected = f"سلام چطوری، فردا می{ZWNJ}بینمت.\nساعت چهار منتظرم!"
        self.assertEqual(clean_text(spoken, language="fa-IR"), expected)

    def test_persian_digits(self):
        res = clean_text("سال 1402 بود", language="fa-IR", persian_digits=True)
        self.assertEqual(res, "سال ۱۴۰۲ بود")

    def test_persian_tech_corrections(self):
        res = clean_text("تست سوئیت به فیلد ورودی تلگرام", language="fa-IR")
        self.assertIn("سوئیچ", res)
        res2 = clean_text("برنامه نوت بوک", language="fa-IR")
        self.assertEqual(res2, "برنامه نوت‌بوک")

    def test_single_line_command_survives_segment_boundary(self):
        self.assertEqual(clean_text("خط جدید", language="fa-IR"), "\n")

    def test_version_number_and_non_english_text_are_preserved(self):
        self.assertEqual(clean_text("la version 3.5 period", language="fr-FR"), "la version 3.5 period")
        self.assertEqual(clean_text("كتاب ١٢٣", persian_digits=True), "کتاب ۱۲۳")


if __name__ == "__main__":
    unittest.main()
