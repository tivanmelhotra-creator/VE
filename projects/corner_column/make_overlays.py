"""Pre-shape the Persian titles/subtitles to transparent PNGs (needs Pillow with libraqm; Windows needs none)."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT = Path(__file__).resolve().parent
FONTS = PROJECT.parents[1] / "sdk/fonts"
OUT = PROJECT / "assets/overlays"
W, H = 1080, 1920
DARK, RED, TEAL, AMBER, BLUE = "#22262c", "#c5352a", "#0d7d72", "#a86a06", "#1f3f9e"

# Lines that match the CUTS in projects/structural/prepare_corner_narration.py use the recording's real timings;
# the rest are set by beat. Re-check all of them by ear against the narration.
SUBS = [(0.2, 2.6, "معمار میاد میگه این ستون گوشه رو حذف کن"), (2.6, 5.6, "تا پنجرهٔ پانورامیک دوبرمون خراب نشه."),
        (5.6, 12.3, "ولی حذف همین یه ستون می‌تونه"),
        (12.3, 16.25, "خیلیا فکر می‌کنن حذف ستون گوشه\nیعنی دو تا تیر کنسول معمولی."),
        (24.46, 28.0, "و هم بار این گوشه یه‌دفعه\nمی‌ریزه روی دو تا ستون عقب‌تر."),
        (33.06, 36.15, "مرکز سختی پلان از مرکز جرم فاصله می‌گیره."),
        (36.3, 42.0, "توی زلزله، ساختمون به جای حرکت یکنواخت"),
        (49.16, 52.76, "اول، دو تا تیر کنسول عمیق\nیا تیر مورب گوشه."),
        (52.76, 56.9, "با طول مهار کافی داخل دهانهٔ\nپشتی تا مثل اهرم متعادل کار کنن."),
        (57.0, 61.02, "دوم، کنترل کشش در ستون پشتی\nو تقویت دو تا ستون لبه."),
        (63.44, 66.6, "و سوم، یه دیوار برشی یا مهاربند\nمتعادل‌کننده تا پیچش زلزله مهار شه."),
        (67.0, 76.2, "حتی با بهترین طراحی، کنسول بتنی به مرور\nبه خاطر خزش چند میلی‌متر می‌شینه."),
        (76.34, 80.93, "اگه فریم بالای شیشه رو کیپ سقف ببندن،\nشیشه زیر فشار می‌ترکه."),
        (81.25, 84.6, "پس بالای فریم حتماً باید درز لغزشی اجرا شه."),
        (90.0, 98.0, "این ویدیو رو بفرست برای اون\nمعمار یا کارفرمای عاشق نمای دوبر")]
TITLES = [(0.0, 12.3, "حذف ستون گوشه", DARK), (12.3, 16.25, "فقط دو تیر کنسول؟", DARK),
          (16.25, 28.0, "خیز و انتقال بار", DARK), (28.0, 45.25, "پیچش در زلزله", RED),
          (45.25, 56.9, "قفل اول: تیر کنسول و مهار", TEAL), (56.9, 62.1, "قفل دوم: تقویت دو ستون لبه", TEAL),
          (62.1, 66.6, "قفل سوم: مهاربند متعادل‌کننده", TEAL), (66.6, 84.6, "درز لغزشی شیشه", DARK),
          (84.6, 101.09, "شدنی؛ با هزینهٔ واقعی سازه", DARK)]
CHIPS = [(21.0, 28.0, "بار روی دو ستون لبه", TEAL, 0.50, 0.265), (17.5, 28.0, "خیز گوشهٔ آزاد", RED, 0.74, 0.735),
         (31.0, 45.25, "مرکز سختی CR", BLUE, 0.22, 0.215), (31.0, 45.25, "مرکز جرم CM", AMBER, 0.78, 0.215),
         (46.0, 56.9, "خاموت بسته", DARK, 0.25, 0.255), (49.0, 56.9, "مهاری مورب", TEAL, 0.75, 0.255),
         (57.5, 62.1, "ژاکت فولادی: نبشی + تسمه + پیچ", TEAL, 0.50, 0.235),
         (67.0, 84.6, "اتصال صلب", RED, 0.45, 0.185), (67.0, 84.6, "درز لغزشی", TEAL, 0.45, 0.512),
         (76.0, 84.6, "نوار لغزنده + فضای حرکت دال", TEAL, 0.50, 0.785),
         (86.0, 101.09, "تیر کنسول + تقویت ستون‌ها + مهاربند", TEAL, 0.50, 0.19)]


def font(name, size):
    return ImageFont.truetype(str(FONTS / f"Vazirmatn-{name}.ttf"), size, layout_engine=ImageFont.Layout.RAQM)


def card(text, f, fill, bg, cx, cy, pad=26, radius=22):
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    opts = dict(font=f, align="center", direction="rtl", language="fa", spacing=16, anchor="mm")
    box = d.multiline_textbbox((cx, cy), text, **opts)
    if bg:
        d.rounded_rectangle((box[0] - pad, box[1] - pad * 0.7, box[2] + pad, box[3] + pad * 0.7), radius, fill=bg)
    d.multiline_text((cx, cy), text, fill=fill, **opts)
    return im


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    index = []

    def emit(kind, start, end, im):
        name = f"{kind}_{len(index):02d}.png"
        im.save(OUT / name, optimize=True)
        index.append({"file": name, "start": start, "end": end})

    emit("note", 0.0, 101.09, card("نمایش مفهومی؛ جایگزین محاسبات مهندس سازه نیست", font("Regular", 25),
                                   "#5b5e63", None, W // 2, 1838))
    for s, e, text, color in TITLES:
        emit("title", s, e, card(text, font("Black", 58), color, None, W // 2, 168))
    for s, e, text in SUBS:
        emit("sub", s, e, card(text, font("Bold", 40), "#ffffff", (34, 38, 44, 235), W // 2, 1650))
    for s, e, text, color, x, y in CHIPS:
        emit("chip", s, e, card(text, font("Bold", 34), color, (255, 255, 255, 238), x * W, y * H, 20, 16))
    (OUT / "overlays.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(len(index), "overlays")


if __name__ == "__main__":
    main()
