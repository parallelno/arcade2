"""Compile supplied sheet crops and an original AY loop for the Vector."""
import struct
import subprocess
from itertools import combinations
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
EFFECTS_BASE = 0x9600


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


def even_bytes(data):
    return data + bytes(len(data) % 2)


def save(name, data):
    (OUT / (name + ".BIN")).write_bytes(even_bytes(data))


def dither_backdrop(image):
    # Use nearby palette pairs so their checkerboard doesn't overpower the sprites.
    pairs = [(i, i) for i in range(len(COLORS))]
    pairs.extend(
        (i, j) for i, j in combinations(range(len(COLORS)), 2)
        if sum((a - b) ** 2 for a, b in zip(COLORS[i], COLORS[j])) <= 155 ** 2
    )
    blends = Image.new("P", (1, 1))
    blends.putpalette([(a + b) // 2 for i, j in pairs
                       for a, b in zip(COLORS[i], COLORS[j])])
    choices = image.quantize(palette=blends, dither=Image.Dither.NONE)
    result = Image.new("RGB", image.size)
    result.putdata([COLORS[pairs[pair][(offset + offset // image.width) & 1]]
                    for offset, pair in enumerate(choices.tobytes())])
    return result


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
    worlds = sheet("Pixel Art Worlds_ Countryside, City, and Moonlit Forest")
    if worlds.size != (2172, 724):
        raise ValueError(f"Unexpected background sheet size: {worlds.size}")
    room_chunk_size = 0x800
    room_splits = tuple(range(room_chunk_size, 0x8000, room_chunk_size))
    room_sizes = {}
    for name, tile, left, right, scene in [
        ("FIELD", None, 0, 720, "countryside"),
        ("BONUS", (16, 320), 727, 1446, "city"),
        ("GOLD", (288, 80), 1452, 2172, "moonlit-forest"),
    ]:
        panel = worlds.crop((left, 0, right, worlds.height))
        panel.save(OUT / (scene + ".png"))
        backdrop = dither_backdrop(
            panel.crop((0, 0, panel.width, 598)).resize((256, 200), Image.Resampling.BOX))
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
        # Fill only empty playfield pixels; keep the HUD and floor artwork intact.
        for y in range(24, 224):
            for x in range(256):
                if room.getpixel((x, y)) == COLORS[0]:
                    room.putpixel((x, y), backdrop.getpixel((x, y - 24)))
        raw = OUT / (name + ".raw")
        data = bytes(planes(indexed(room)))
        raw.write_bytes(data)
        with TemporaryDirectory() as folder:
            chunk = Path(folder) / "planes.raw"
            chunks = []
            for start, end in zip((0, *room_splits), (*room_splits, len(data))):
                chunk.write_bytes(data[start:end])
                chunks.append(even_bytes(pack(chunk, "-c")))
        # Reserve a word before each subsequent stack-copy source.
        save(name, bytes(2).join(chunks))
        room_sizes[name] = tuple(map(len, chunks))
    (OUT / "rooms.asm").write_text(
        f"EFFECTS_BASE = {EFFECTS_BASE}\n"
        + f"ROOM_CHUNK_STEP = 0x{room_chunk_size:x}\n"
        + "".join(f"{name}_CHUNK_{i} = {size}\n"
                  for name, sizes in room_sizes.items() for i, size in enumerate(sizes, 1))
        + "".join(f".macro {name}_CHUNKS(source)\n"
                  + "".join(f"    .word {name}_CHUNK_{i}, source + {sum(sizes[:i - 1]) + 2 * (i - 1)}\n"
                            for i in range(1, len(sizes) + 1)) + ".endmacro\n"
                  for name, sizes in room_sizes.items())
        + f"ROOM_CHUNK_LEN = {max(max(sizes) for sizes in room_sizes.values())}\n",
        encoding="ascii",
    )

    actors = bytearray(2)
    reference = bytearray()
    frames = []
    columns = {}
    shapes = {}
    names = {}

    def group(name):
        names[name] = len(frames)

    def frame(image, shift=0):
        width = (image.width + shift + 7) // 8
        ink = Image.new("L", (width * 8, image.height), 16)
        data = indexed(image)
        for y in range(image.height):
            for x in range(image.width):
                if image.getpixel((x, y)) not in KEYS:
                    ink.putpixel((x + shift, y), data.getpixel((x, y)))
        full = Image.new("L", (24, 24), 16)
        full.paste(ink, (0, 24 - image.height))
        reference.extend(full.tobytes())
        mask = ink.point(lambda p: 15 if p == 16 else 0)
        keep = bytes(planes(mask))
        pattern = []
        for x in range(width):
            column = keep[x * image.height:(x + 1) * image.height]
            # A partial byte always reads its specific mask from the stack.
            kind = bytes(m if m in (0, 255) else 1 for m in column)
            pattern.append(columns.setdefault(kind, f"col_{len(columns)}"))
        shape = shapes.setdefault(tuple(pattern), f"shape_{len(shapes)}")
        frames.append((base + len(actors), shape, width, image.height))
        for m, bits in zip(keep, planes(ink)):
            if m != 255:
                actors.extend((m, bits))

    base = 0x8000
    for source, row, xs in [(player, 24, [16, 40, 88, 112]), (patrol, 32, [160, 184])]:
        if source is patrol:
            group("SHELL")
        for mirror in (False, True):
            for x in xs:
                pose = source.crop((x, row, x + 16, 48))
                if mirror:
                    pose = pose.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                for shift in range(0, 8, 2):
                    frame(pose, shift)
    group("FLIPPED")
    for shift in range(0, 8, 2):
        frame(patrol.crop((160, 56, 176, 72)), shift)
    group("POW_FRAME")
    frame(tiles.crop((224, 16, 240, 32)))
    group("DIGITS")
    for n in range(10):
        frame(label(str(n), 1))
    for message, color in [("CLEAR  SPACE", 5), ("LOST   SPACE", 9), ("NEXT   SPACE", 3)]:
        group(message.split()[0])
        for i in range(0, 12, 3):
            frame(label(message[i:i + 3], color))
    group("TILES")
    for x, y in [(32, 112), (32, 136), (144, 112)]:
        for offset in (0, 32, 64):
            bend = tiles.crop((x + offset, y, x + offset + 24, y + 16))
            # The raised tile replaces, rather than overlays, the flat strip.
            for j in range(8, 16):
                for i in range(24):
                    if bend.getpixel((i, j)) in KEYS:
                        bend.putpixel((i, j), (0, 0, 0))
            frame(bend)
    group("CRAB")
    for y in (88, 112, 136):
        for x in (160, 184):
            for shift in range(0, 8, 2):
                frame(patrol.crop((x, y, x + 16, y + 16)), shift)
    group("COIN")
    for shift in range(0, 8, 2):
        for x in (256, 272, 288, 304):
            frame(tiles.crop((x, 40, x + 8, 56)), shift)
    for name, points in [("TEN", "10"), ("EIGHT_HUNDRED", "800"), ("EXTRA_LIFE", "1UP")]:
        group(name)
        frame(label(points, 14))
    actors.extend(round(r / 255 * 7) | round(g / 255 * 7) << 3 | round(b / 255 * 3) << 6
                  for r, g, b in COLORS)
    save("ACTORS", actors)
    actors = bytearray(2)
    base = EFFECTS_BASE
    group("SKID")
    skid = player.crop((136, 24, 152, 48))
    for pose in (skid, skid.transpose(Image.Transpose.FLIP_LEFT_RIGHT)):
        for shift in range(0, 8, 2):
            frame(pose, shift)
    group("SPLASH")
    for x in (184, 208, 232):
        frame(tiles.crop((x, 40, x + 16, 56)))
    group("PRESSED")
    for x in (248, 272):
        frame(tiles.crop((x, 16, x + 16, 32)))
    save("EFFECTS", actors)
    (OUT / "ACTORS.raw").write_bytes(reference)
    header = [f"#define {name} {index}" for name, index in names.items()]
    (OUT / "sprites.h").write_text("\n".join(header) + "\n", encoding="ascii")
    emit_blitters(frames, shapes, columns, names["SKID"])


def emit_blitters(frames, shapes, columns, effects_start):
    """Share column routines across poses and all four planes."""
    code = [f"EFFECTS_START = {effects_start}", "sprite_sizes:"]
    for _, _, width, height in frames:
        code.append(f"    .byte {height}, {width}")
    code.append("sprite_costs:")
    patterns = {name: pattern for pattern, name in shapes.items()}
    masks = {name: mask for mask, name in columns.items()}
    for _, shape, width, height in frames:
        area = width * height
        draw_cycles = 512
        for column in patterns[shape]:
            active = masks[column].rstrip(b"\xff")
            draw_cycles += 4 * (132 + sum(4 if m == 255 else 32 if m == 0 else 52
                                         for m in active))
        code.append(f"    .byte {(950 + 125 * (area + 2 * width) + 230 * width + 511) // 512}, "
                    f"{(draw_cycles + 511) // 512}")
    code.append("clip_row_cost:")
    # Use a single-column bound in eighths of a timer unit (64 cycles).
    code.append("    .byte " + ", ".join(str((640 + 80 * n + 63) // 64)
                                       for n in range(25)))
    code.append("slice_restore_cost:")
    for width in (1, 2, 3):
        code.append("    .byte " + ", ".join(str((950 + 125 * n * width
                                                 + 230 * width + 511) // 512)
                                           for n in (2, 4, 6, 8)))
    code.append("sprite_table:")
    for address, shape, _, _ in frames:
        code.append(f"    .word {address}, {shape}")
    for pattern, name in shapes.items():
        plane = [*pattern, f"plane_{len(pattern)}"]
        sequence = plane * 3 + list(pattern) + ["finish_blit"]
        code.append(f"{name}: .word " + ", ".join(sequence))
    for width in (1, 2, 3):
        code.extend([f"plane_{width}:", "    mov a, h", f"    adi {32 - width}",
                     "    mov h, a", "    jmp dispatch"])
    tails = {}
    for mask, name in columns.items():
        # Each pair stores its packed-word prefix and two occupancy bits.
        words = 0
        prefix = []
        for row in range(0, len(mask) + 1, 2):
            pair = mask[row:row + 2]
            prefix.append(4 * words + sum((m != 255) << i for i, m in enumerate(pair)))
            words += sum(m != 255 for m in pair)
        code.append("    .byte " + ", ".join(map(str, prefix)))
        code.append(name + ":")
        active = mask.rstrip(b"\xff")
        first = len(active) - len(active.lstrip(b"\xff"))
        for i, m in enumerate(active):
            # After the first POP, equal suffixes with equal row resets can share code.
            if i > first:
                key = (len(active), active[i:])
                if key in tails:
                    code.append(f"    jmp {tails[key]}")
                    break
                tails[key] = f"{name}_row_{i}"
                code.append(tails[key] + ":")
            if m != 255:
                if i == first:
                    # The IRQ repairs the last POP B word, never an unread word.
                    code.append("    ei")
                code.append("    pop b")
                if m:
                    code.extend(["    mov a, m", "    ana c", "    ora b", "    mov m, a"])
                else:
                    code.append("    mov m, b")
            code.append("    inr l")
        else:
            if active:
                code.extend(["    mov a, l", f"    sui {len(active)}", "    mov l, a"])
            code.extend(["    inr h", "    jmp dispatch"])
    code.append("clip_pairs: .word " + ", ".join(
        ["clip_pairs_done", *(f"clip_pair_{n}" for n in range(1, 12))]))
    for n in range(11, 0, -1):
        code.extend([f"clip_pair_{n}:", "    ldax d", "    rrc", f"    jnc clip_second_{n}",
                     "    ei", "    pop b", "    mov a, m", "    ana c", "    ora b", "    mov m, a",
                     f"clip_second_{n}:", "    inr l", "    ldax d", "    ani 2",
                     f"    jz clip_pair_end_{n}", "    ei", "    pop b", "    mov a, m",
                     "    ana c", "    ora b", "    mov m, a", f"clip_pair_end_{n}:",
                     "    inr l", "    inx d"])
    code.append("    jmp clip_pairs_done")
    (OUT / "sprites.asm").write_text("\n".join(code) + "\n", encoding="ascii")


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
