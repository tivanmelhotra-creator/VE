#!/usr/bin/env python3
"""Pre-shape every Persian string into transparent PNGs (Blender cannot do RTL shaping).

Needs Pillow with libraqm. Output is committed/shipped, so Windows users need no fonts or Python.
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

HERE = Path(__file__).resolve().parent
OUT = HERE / 'assets' / 'overlays'
FONTS = HERE.parents[1] / 'sdk' / 'fonts'
W, H = 1080, 1920
INK, TEAL, RED = (31, 37, 43), (16, 120, 108), (196, 52, 38)

# narration timing from the word-level transcription of the supplied recording
SUBS = [
    (0.16, 2.0, 'معمار میاد میگه این ستون گوشه رو حذف کن'),
    (2.0, 4.9, 'تا پنجرهٔ پانورامیک دوبرمون خراب نشه.'),
    (4.98, 7.7, 'ولی حذف همین یه ستون می‌تونه'),
    (7.72, 12.3, 'کل سازه رو تو زلزله بپیچونه و شیشه‌های چند صد میلیونی رو بترکونه.'),
    (12.46, 16.2, 'خیلیا فکر می‌کنن حذف ستون گوشه یعنی دو تا تیر کنسول معمولی.'),
    (16.38, 19.3, 'اما اینجا گوشهٔ آزاد از دو طرف تکیه‌گاه نداره.'),
    (19.4, 22.0, 'یعنی هم تیرا خیز خیلی بیشتری می‌گیرن'),
    (22.04, 24.8, 'هم توی تیرهای کناری پیچش شدید میفته'),
    (24.82, 28.0, 'و هم بار این گوشه یه‌دفعه می‌ریزه روی دو تا ستون عقب‌تر.'),
    (28.2, 30.7, 'خطرناک‌تر از بار ثقلی، زلزله است.'),
    (30.86, 36.2, 'وقتی گوشه باز و بی‌ستون میشه، مرکز سختی پلان از مرکز جرم فاصله می‌گیره.'),
    (36.42, 40.0, 'توی زلزله، ساختمون به جای حرکت یکنواخت'),
    (40.08, 45.2, 'دور سمت سخت‌تر می‌پیچه و بیشترین فشار میفته روی همین گوشهٔ آزاد.'),
    (45.52, 49.0, 'پس چطوری اصولی اجراش می‌کنن؟ سه تا قفل حیاتی داره.'),
    (49.16, 52.9, 'اول، دو تیر کنسول عمیق یا تیر مورب گوشه'),
    (52.9, 56.9, 'با طول مهار کافی داخل دهانهٔ پشتی تا مثل اهرم متعادل کار کنن.'),
    (57.04, 61.36, 'دوم، کنترل کشش در ستون پشتی و تقویت دو ستون لبه'),
    (61.36, 66.5, 'و سوم، یه دیوار برشی یا مهاربند متعادل‌کننده تا پیچش زلزله مهار شه.'),
    (66.76, 69.4, 'اما یه دیتیل کارگاهی حیاتی می‌مونه.'),
    (69.58, 76.0, 'حتی با بهترین طراحی، کنسول بتنی به مرور به خاطر خزش چند میلی‌متر می‌شینه.'),
    (76.3, 81.1, 'اگه فریم بالای شیشه رو کیپ به سقف ببندن، شیشه زیر فشار می‌ترکه.'),
    (81.26, 84.6, 'پس بالای فریم حتماً باید درز لغزشی اجرا شه.'),
    (84.88, 88.6, 'حذف ستون گوشه شدنیه ولی با قیمت واقعی سازه‌ای،'),
    (88.72, 91.1, 'نه با پاک کردن یه مربع تو اتوکد.'),
    (91.26, 95.5, 'این ویدیو رو بفرست برای اون معمار یا کارفرمای عاشق نمای دوبر'),
    (95.52, 99.1, 'و تو کامنت بنویس: تو ساختمان پنج‌طبقه قبولش می‌کردی یا نه؟'),
    (99.14, 101.09, 'پیج رو هم فالو کن.'),
]
TITLES = [
    (0.0, 12.3, 'حذف ستون گوشه', INK), (12.3, 16.25, 'فقط دو تیر کنسول؟', INK),
    (16.25, 28.0, 'خیز و انتقال بار', INK), (28.0, 45.25, 'پیچش در زلزله', RED),
    (45.25, 56.9, 'قفل اول: تیر کنسول و مهار', TEAL), (56.9, 61.36, 'قفل دوم: تقویت دو ستون لبه', TEAL),
    (61.36, 66.6, 'قفل سوم: مهاربند متعادل‌کننده', TEAL), (66.6, 84.6, 'درز لغزشی شیشه', INK),
    (84.6, 101.09, 'شدنی؛ با هزینهٔ واقعی سازه', INK),
]
# chips: (t0, t1, text, centre_x, centre_y, fill)
CHIPS = [
    (21.3, 28.0, 'خیز گوشهٔ آزاد', 0.5, 0.625, RED),
    (24.85, 28.0, 'بار روی دو ستون لبه', 0.5, 0.335, TEAL),
    (31.0, 45.25, '● مرکز سختی CR', 0.27, 0.218, (31, 79, 180)),
    (31.0, 45.25, '● مرکز جرم CM', 0.73, 0.218, (190, 120, 8)),
    (50.9, 56.9, 'خاموت بسته', 0.25, 0.25, INK),
    (50.9, 56.9, 'مهاری مورب', 0.73, 0.25, TEAL),
    (58.3, 61.36, 'ژاکت فولادی: نبشی + تسمه + پیچ', 0.5, 0.228, TEAL),
    (69.8, 84.6, 'اتصال صلب', 0.5, 0.215, RED),
    (69.8, 84.6, 'درز لغزشی', 0.5, 0.515, TEAL),
    (81.3, 84.6, 'نوار لغزنده + فضای حرکت دال', 0.5, 0.758, TEAL),
    (85.2, 101.09, 'تیر کنسول + تقویت ستون‌ها + مهاربند', 0.5, 0.195, TEAL),
]
NOTE = 'نمایش مفهومی؛ جایگزین محاسبات مهندس سازه نیست'


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def width(draw, text, f):
    return draw.textlength(text, font=f, direction='rtl', language='fa')


def wrap(draw, text, f, limit):
    words, lines = text.split(), []
    for word in words:
        trial = f'{lines[-1]} {word}' if lines else word
        if lines and width(draw, trial, f) <= limit:
            lines[-1] = trial
        else:
            lines.append(word)
    if len(lines) == 2:                            # balance the two lines
        best = min(range(1, len(words)), key=lambda i: max(width(draw, ' '.join(words[:i]), f),
                                                           width(draw, ' '.join(words[i:]), f)))
        lines = [' '.join(words[:best]), ' '.join(words[best:])]
    return lines


def block(text, f, centre, colour, fill, pad=(30, 16), limit=940, gap=12, radius=24):
    image = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    lines = wrap(draw, text, f, limit)
    line_h = int(f.size * 1.45)
    box_w = max(width(draw, t, f) for t in lines) + pad[0] * 2
    box_h = line_h * len(lines) + gap * (len(lines) - 1) + pad[1] * 2
    cx, cy = centre
    top = cy - box_h / 2
    if fill:
        draw.rounded_rectangle((cx - box_w / 2, top, cx + box_w / 2, top + box_h), radius, fill=fill)
    for i, line in enumerate(lines):
        draw.text((cx, top + pad[1] + i * (line_h + gap) + line_h / 2), line, font=f, fill=colour + (255,),
                  anchor='mm', direction='rtl', language='fa')
    return image


def main():
    if not features.check('raqm'):
        raise SystemExit('Pillow needs libraqm for Persian shaping')
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.png'):
        old.unlink()
    items = []

    def save(name, image, t0, t1, layer):
        image.quantize(colors=128, method=Image.Quantize.FASTOCTREE).save(OUT / name, optimize=True)
        items.append({'file': name, 't0': t0, 't1': t1, 'layer': layer})

    title_f = font('Vazirmatn-Black.ttf', 64)
    for i, (a, b, text, colour) in enumerate(TITLES):
        save(f'title_{i:02d}.png', block(text, title_f, (W / 2, 165), colour, None), a, b, 0)
    sub_f = font('Vazirmatn-Bold.ttf', 44)
    for i, (a, b, text) in enumerate(SUBS):
        save(f'sub_{i:02d}.png', block(text, sub_f, (W / 2, 1668), (255, 255, 255), (27, 32, 38, 232), limit=900),
             a, b, 1)
    chip_f = font('Vazirmatn-Bold.ttf', 36)
    for i, (a, b, text, x, y, colour) in enumerate(CHIPS):
        save(f'chip_{i:02d}.png', block(text, chip_f, (x * W, y * H), colour, (255, 255, 255, 235), pad=(24, 8),
                                        radius=18), a, b, 2)
    save('note.png', block(NOTE, font('Vazirmatn-Medium.ttf', 26), (W / 2, 1868), (105, 108, 112), None), 0, 101.09, 3)
    (OUT / 'overlays.json').write_text(json.dumps({'width': W, 'height': H, 'items': items}, ensure_ascii=False,
                                                  indent=1), encoding='utf-8')
    print(f'{len(items)} overlays -> {OUT}')


if __name__ == '__main__':
    main()
