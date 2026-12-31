"""Shop logos that no free file exists for, drawn after photos of the signs. Each function returns a see-through picture."""
import math

from PIL import Image, ImageDraw, ImageFont

WHITE, NAVY = (255, 255, 255, 255), (30, 40, 110, 255)


def _new(w, h): i = Image.new("RGBA", (w, h), (0, 0, 0, 0)); return i, ImageDraw.Draw(i)
def _font(name, size): return ImageFont.truetype(f"C:/Windows/Fonts/{name}.ttf", size)
def _slant(i, k): w, h = i.size; e = int(abs(k) * h); return i.transform((w + e, h), Image.AFFINE, (1, k, -e if k > 0 else 0, 0, 1, 0), Image.BICUBIC)


def cem(c=WHITE):
    """Block letters with slits instead of holes."""
    i, d = _new(900, 300)
    d.polygon([(40, 60), (90, 10), (280, 10), (280, 85), (130, 85), (115, 100), (115, 200), (130, 215), (280, 215), (280, 290), (70, 290), (40, 260)], fill=c)
    d.rectangle((310, 10, 550, 85), fill=c); d.rectangle((310, 112, 530, 187), fill=c); d.rectangle((310, 215, 550, 290), fill=c)
    d.polygon([(580, 290), (580, 10), (690, 10), (735, 150), (780, 10), (890, 10), (890, 290), (810, 290), (810, 130), (762, 270), (708, 270), (660, 130), (660, 290)], fill=c)
    return _slant(i, .16)


def cem_garantia():
    """Round badge with a thumbs-up figure on top."""
    i, d = _new(760, 1000); f = _font("ariblk", 98)
    d.ellipse((60, 330, 700, 970), fill=WHITE); d.ellipse((82, 352, 678, 948), fill=NAVY); d.pieslice((82, 352, 678, 948), 18, 162, fill=(206, 34, 44, 255)); d.ellipse((130, 400, 630, 860), fill=(34, 110, 190, 255))
    d.ellipse((250, 40, 510, 330), fill=(246, 206, 170, 255)); d.pieslice((236, 10, 524, 270), 180, 360, fill=WHITE); d.rectangle((250, 120, 510, 160), fill=NAVY); d.ellipse((310, 180, 340, 220), fill=NAVY); d.ellipse((410, 180, 440, 220), fill=NAVY); d.arc((310, 200, 450, 290), 20, 160, fill=(170, 40, 40, 255), width=14)
    d.rounded_rectangle((540, 230, 680, 370), 40, fill=WHITE, outline=NAVY, width=8); d.rounded_rectangle((560, 140, 610, 260), 24, fill=WHITE, outline=NAVY, width=8)
    d.text((380, 560), "GARANTIA", (250, 220, 40, 255), f, anchor="mm", stroke_width=8, stroke_fill=NAVY); m = cem().resize((260, 84)); i.paste(m, (250, 640), m); d.text((380, 800), "Melhor", WHITE, _font("arialbi", 66), anchor="mm"); d.text((380, 880), "Atendimento", WHITE, _font("arialbi", 66), anchor="mm")
    return i


def esperanca():
    """Wooden spoon, and the name in green."""
    i, d = _new(1300, 420); f = _font("trebucbd", 170); d.ellipse((20, 20, 170, 200), fill=(196, 40, 40, 255)); d.line((95, 180, 95, 410), fill=(196, 40, 40, 255), width=34)
    for t, x, y in (("COMERCIAL", 230, 20), ("ESPERANÇA", 260, 205)): d.text((x, y), t, (18, 104, 62, 255), f, stroke_width=5, stroke_fill=(18, 104, 62, 255))
    return i


def marabraz():
    i, d = _new(1500, 420); d.rounded_rectangle((0, 0, 1499, 419), 90, fill=WHITE); d.rounded_rectangle((14, 14, 1485, 405), 80, fill=(38, 48, 130, 255)); d.text((750, 190), "MARABRAZ", WHITE, _font("ariblk", 215), anchor="mm"); d.text((140, 62), "LOJAS", WHITE, _font("arialbi", 60), anchor="mm"); d.text((750, 345), "PREÇO MENOR NINGUÉM FAZ!", WHITE, _font("arialbi", 72), anchor="mm")
    return i


def quinze():
    i, d = _new(500, 500); d.rounded_rectangle((0, 0, 499, 499), 26, fill=(214, 28, 38, 255)); d.polygon([(70, 130), (130, 90), (200, 90), (200, 410), (125, 410), (125, 175), (70, 195)], fill=WHITE)
    d.polygon([(235, 90), (430, 90), (430, 155), (305, 155), (300, 215), (235, 235)], fill=WHITE); d.pieslice((225, 195, 440, 415), 215, 510, fill=WHITE); d.ellipse((285, 255, 375, 350), fill=(214, 28, 38, 255)); d.polygon([(215, 330), (300, 300), (300, 350), (225, 380)], fill=(214, 28, 38, 255))
    return i


def drogaquinze():
    i, d = _new(1900, 500); m = quinze(); d.rounded_rectangle((420, 30, 1899, 470), 20, fill=(28, 112, 190, 255)); d.text((1170, 250), "DROGAQUINZE", WHITE, _font("trebucbd", 190), anchor="mm"); i.paste(m, (0, 0), m); return i


def pro_digital():
    i, d = _new(1100, 300); d.arc((20, 20, 230, 230), 100, 400, fill=WHITE, width=44); d.arc((60, 90, 200, 280), 280, 560, fill=(248, 200, 30, 255), width=40); f = _font("georgiab", 130); d.text((290, 80), "Pró", WHITE, f); d.text((540, 80), "Digital", (248, 200, 30, 255), f); return i


def sc_presentes():
    i, d = _new(1400, 460); s = _font("trebucbd", 72); d.arc((560, 10, 800, 200), 60, 330, fill=WHITE, width=36); d.arc((560, 60, 800, 250), 240, 510, fill=WHITE, width=36); d.text((690, 300), "PRESENTES", WHITE, _font("arialbi", 90), anchor="mm"); d.text((640, 410), "Atacado e Varejo", WHITE, s, anchor="mm")
    d.ellipse((60, 190, 380, 300), fill=WHITE); d.text((220, 245), "SAMSUNG", (60, 40, 110, 255), _font("arialbd", 52), anchor="mm"); d.text((1190, 270), "Lenovo", WHITE, _font("arialbd", 90), anchor="mm"); d.text((1190, 380), "12 3308.1688", WHITE, _font("trebucbd", 58), anchor="mm"); return i


def smile():
    i, d = _new(500, 700); w = WHITE
    for a, b in ((0, 110), (40, 70), (75, 35)): d.chord((40 + a // 2, 40 + a, 460 - a // 2, 330 + a // 2), 10, 170, fill=w if a != 40 else (208, 64, 40, 255))
    d.text((250, 430), "CENTRO ODONTOLÓGICO", w, _font("arialbd", 38), anchor="mm"); d.text((250, 485), "DO POVO", w, _font("arialbd", 42), anchor="mm"); d.text((250, 610), "3913-6383", w, _font("arial", 66), anchor="mm"); return i


def rei_do_real():
    i, d = _new(1500, 420); c = (190, 44, 34, 255); f = _font("georgiab", 230); d.text((60, 130), "Rei", c, f); d.text((560, 220), "do", c, _font("georgiab", 100)); d.text((760, 130), "Real", c, f); d.polygon([(560, 170), (530, 70), (590, 120), (640, 40), (690, 120), (750, 70), (720, 170)], fill=WHITE); return i


def cine_parking():
    i, d = _new(1900, 420); k = (30, 30, 34, 255)
    for x, c in ((20, (200, 40, 36, 255)), (1540, (240, 240, 236, 255))): d.pieslice((x + 60, 60, x + 280, 330), 180, 360, fill=c); d.rounded_rectangle((x, 180, x + 340, 330), 60, fill=c); d.rectangle((x + 90, 100, x + 250, 180), fill=(120, 170, 200, 255)); [d.ellipse((x + q, 280, x + q + 90, 370), fill=k) for q in (40, 210)]; [d.ellipse((x + q, 210, x + q + 50, 260), fill=(250, 230, 120, 255)) for q in (30, 260)]
    d.text((950, 170), "CINE PARKING", k, _font("ariblk", 150), anchor="mm"); d.text((950, 330), "ESTACIONAMENTO", (190, 30, 34, 255), _font("ariblk", 84), anchor="mm"); return i


def trafarma():
    i, d = _new(700, 360); d.rounded_rectangle((10, 10, 690, 350), 90, fill=WHITE); d.rounded_rectangle((26, 26, 674, 334), 80, fill=(26, 26, 30, 255)); d.text((350, 150), "trafarma", WHITE, _font("trebucbi", 140), anchor="mm"); d.text((350, 270), "DROGARIA", (248, 190, 30, 255), _font("arialbd", 60), anchor="mm"); return i


DRAWN = {k: f for k, f in globals().items() if callable(f) and not k.startswith("_") and k not in ("Image", "ImageDraw", "ImageFont")}

if __name__ == "__main__":
    import sys
    S = Image.new("RGB", (1500, 230 * math.ceil(len(DRAWN) / 4)), (120, 120, 120))
    for n, f in enumerate(DRAWN.values()): p = f(); p.thumbnail((365, 220)); S.paste(p, (n % 4 * 375 + 5, n // 4 * 230 + 5), p)
    S.save(sys.argv[1])
