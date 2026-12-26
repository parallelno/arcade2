"""Compile supplied sheet crops and an original AY loop for the Vector."""
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

REF = Path("refs")
OUT = Path("build")
ZX0 = Path("tools/local/zx0/salvador.exe")
COLORS = [(0, 0, 0), (252, 252, 252), (32, 56, 236), (0, 232, 216),
          (0, 68, 0), (128, 208, 16), (164, 0, 0), (252, 116, 96),
          (216, 40, 0), (252, 152, 56), (252, 216, 168), (0, 148, 0),
          (168, 228, 252), (116, 116, 116), (252, 228, 160), (40, 20, 200)]
KEYS = {(31, 7, 124), (81, 43, 186)}


def sheet(name):
    return Image.open(REF / (name + ".png")).convert("RGB")


def planes(image):
    # Vector VRAM: four bitplanes, byte columns, bottom scanline first.
    pixels = image.load()
    for bit in (8, 4, 2, 1):
        for x in range(0, image.width, 8):
            for y in reversed(range(image.height)):
                yield sum(128 >> i for i in range(8) if pixels[x + i, y] & bit)


def pack(raw, *options):
    with TemporaryDirectory() as folder:
        target = Path(folder) / "data.zx0"
        subprocess.run([ZX0, "-classic", *options, raw, target],
                       check=True, stdout=subprocess.DEVNULL)
        return target.read_bytes()


def save(name, data):
    (OUT / (name + ".BIN")).write_bytes(data + bytes(len(data) % 2))


def graphics():
    fields = sheet("Miscellaneous - Fields, Intermissions and HUD Elements")
    tiles = sheet("Miscellaneous - Tilesets")
    player = sheet("Playable Characters")
    patrol = sheet("Enemies - Enemies & Hazards")
    palette = Image.new("P", (1, 1))
    palette.putpalette(bytes(c for rgb in COLORS for c in rgb))

    def indexed(image):
        return image.quantize(palette=palette, dither=Image.Dither.NONE)

    def label(text, color):
        image = Image.new("RGB", (8 * len(text), 8))
        for i, char in enumerate(text):
            if char == " ":
                continue
            n = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ".index(char)
            x, y = 1096 + n % 16 * 8, 920 + n // 16 * 8
            glyph = fields.crop((x, y, x + 8, y + 8)).getchannel("G").point(
                lambda g: 255 if g > 240 else 0)
            image.paste(COLORS[color], (8 * i, 0, 8 * i + 8, 8), glyph)
        return image

    field = Image.new("RGB", (256, 256))
    field.paste(fields.crop((16, 16, 272, 240)), (0, 16))
    # Remove the source sheet's placeholder regions for dynamic HUD elements.
    for y in range(16, 224):
        for x in range(256):
            if field.getpixel((x, y)) in {(40, 20, 200), (115, 105, 197)}:
                field.putpixel((x, y), (0, 0, 0))
    field.paste((0, 0, 0), (0, 16, 256, 41))
    field.paste((0, 0, 0), (0, 216, 64, 224))
    field.paste(label("PIPE RELAY", 3), (88, 5))
    field.paste(label("I", 3), (8, 16))
    field.paste(label("PHASE", 9), (96, 16))
    field.paste(label("LIFE", 5), (184, 16))
    field.paste(label("BUMP FROM BELOW   TOUCH TO KICK", 1), (4, 245))
    for name, tile in [("FIELD", None), ("BONUS", (16, 320)), ("GOLD", (288, 80))]:
        room = field.copy()
        if tile:
            x, y = tile
            block = fields.crop((x, y, x + 8, y + 8))
            for row in (80, 128, 136, 176):
                for col in range(0, 256, 8):
                    if field.getpixel((col, row)) == COLORS[3]:
                        room.paste(block, (col, row))
        if name == "BONUS":
            room.paste((0, 0, 0), (0, 41, 256, 79))
            room.paste((0, 0, 0), (0, 240, 256, 256))
            room.paste(label("COLLECT ALL COINS", 9), (60, 245))
            room.paste(label("TIME", 3), (176, 16))
            room.paste((0, 0, 0), (208, 16, 216, 24))
        raw = OUT / (name + ".raw")
        raw.write_bytes(bytes(planes(indexed(room))))
        save(name, pack(raw, "-c"))

    actors = bytearray()

    def frame(image, shift=0):
        ink = Image.new("L", (24, 24), 16)
        data = indexed(image)
        for y in range(image.height):
            for x in range(image.width):
                if image.getpixel((x, y)) not in KEYS:
                    ink.putpixel((x + shift, y + 24 - image.height), data.getpixel((x, y)))
        mask = ink.point(lambda p: 15 if p == 16 else 0)
        for keep, bits in zip(planes(mask), planes(ink)):
            actors.extend((keep, bits))

    for source, row, xs in [(player, 24, [16, 40, 88, 112]), (patrol, 32, [160, 184])]:
        for mirror in (False, True):
            for x in xs:
                pose = source.crop((x, row, x + 16, 48))
                if mirror:
                    pose = pose.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                for shift in range(0, 8, 2 if source is player else 4):
                    frame(pose, shift)
    for shift in range(0, 8, 4):
        frame(patrol.crop((160, 56, 176, 72)), shift)
    frame(tiles.crop((224, 16, 240, 32)))
    for n in range(4):
        frame(label(str(n), 1))
    for message, color in [("CLEAR  SPACE", 5), ("LOST   SPACE", 9)]:
        for i in range(0, 12, 3):
            frame(label(message[i:i + 3], color))
    actors.extend(round(r / 255 * 7) | round(g / 255 * 7) << 3 | round(b / 255 * 3) << 6
                  for r, g, b in COLORS)
    save("ACTORS", actors)
    actors = bytearray()
    for n in range(4, 10):
        frame(label(str(n), 1))
    for x, y in [(32, 112), (32, 136), (144, 112)]:
        for offset in (0, 32, 64):
            bend = tiles.crop((x + offset, y, x + offset + 24, y + 16))
            # The raised tile replaces, rather than overlays, the flat strip.
            for j in range(8, 16):
                for i in range(24):
                    if bend.getpixel((i, j)) in KEYS:
                        bend.putpixel((i, j), (0, 0, 0))
            frame(bend)
    for y in (88, 112, 136):
        for x in (160, 184):
            for shift in (0, 4):
                frame(patrol.crop((x, y, x + 16, y + 16)), shift)
    for x in (256, 272, 288, 304):
        frame(tiles.crop((x, 40, x + 8, 56)))
    for points in ("10", "800", "1UP"):
        frame(label(points, 14))
    for i in range(0, 12, 3):
        frame(label("NEXT   SPACE"[i:i + 3], 3))
    save("EXTRA", actors)


def music():
    regs = [bytearray(512) for _ in range(14)]
    regs[7][:] = bytes([0x38]) * 512
    regs[13][:] = bytes([255]) * 512
    for step in range(64):
        root = (48, 45, 41, 43, 48, 41, 43, 43)[step // 8]
        lead = root + (12, 19, 24, 19, 26, 24, 19, 14)[step % 8]
        for channel, note in enumerate((lead, root, root + 7)):
            period = round(1750000 / (16 * 440 * 2 ** ((note - 69) / 12)))
            for t in range(8):
                i = step * 8 + t
                regs[2 * channel][i] = period & 255
                regs[2 * channel + 1][i] = period >> 8
                regs[8 + channel][i] = max(0, (10, 9, 7)[channel] - t)
    (OUT / "MUSIC.raw").write_bytes(b"".join(regs))
    song = bytearray(28)
    with TemporaryDirectory() as folder:
        raw = Path(folder) / "reg"
        for i, stream in enumerate(regs):
            raw.write_bytes(stream)
            struct.pack_into("<H", song, 2 * i, 0x8EE0 + len(song))
            song.extend(pack(raw, "-w", "256"))
    save("MUSIC", song)


graphics()
music()
