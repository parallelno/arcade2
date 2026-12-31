# Data formats

[Documentation index](README.md)

[assets.py](../src/assets.py) generates the resources and both sides of the
sprite table interface. Pose IDs, dimensions and offsets are coupled:
don't reorder generated frames independently of the selection logic in
[game.c](../src/game.c).

## Floppy resources

The bootable MicroDOS image contains the linked boot program and six files.
The load table in [main.asm](../src/main.asm) uses fixed 11-byte,
space-padded 8.3 names (no dot). Each seven-byte descriptor holds three
little-endian words (name pointer, destination and length), then the
one-byte RAM-disk mapping command. `.BIN` outputs get a zero byte if
needed to make the length even; the loader uses build-time file sizes.

| File | Contents | Boot destination |
| --- | --- | --- |
| `MUSIC.BIN` | AY stream pointers and compressed streams | RAM-disk bank 2, `$8EE0` |
| `ACTORS.BIN` | Sprite mask/ink stream followed by the palette | Bank 3, `$8000` |
| `FIELD.BIN` | Chunked classic ZX0 room for phases 1–3 | Bank 2, after effects |
| `BONUS.BIN` | Chunked classic ZX0 bonus room | Bank 2, after `FIELD.BIN` |
| `GOLD.BIN` | Chunked classic ZX0 gold room | Bank 1, `$8002` |
| `EFFECTS.BIN` | Sprite stream for the skid, splash and compressed POW poses | Bank 2, `$9600` |

Each room file contains sixteen independent, even-padded classic ZX0
streams, each covering 2 KiB of the planar data. Smaller chunks free
main RAM for the clipping tables. Two reserved bytes between streams and
before each file's RAM-disk destination let the stack-based copy
overwrite the preceding word safely. `rooms.asm`
records the compressed lengths and sizes the shared main-RAM buffer to
the largest chunk.

## Planar rooms

A decompressed room is 256×256 pixels, with four 8 KiB planes storing
palette-index bits **8, 4, 2, 1** in that order. Each plane has 32 byte
columns of 256 scanlines. Bit 7 is the leftmost pixel of a byte, and
scanline addresses increase from the bottom of the image. For pixel `x`
at bottom-origin height `y`, the plane-0 address is
`$8000 + (x >> 3) * 256 + y`. Add `$2000` per plane; the pixel mask is
`$80 >> (x & 7)`. `FIELD.raw`, `BONUS.raw` and `GOLD.raw` are the
uncompressed room bytes used by the test.

The build splits the supplied [background sheet](../refs/Pixel%20Art%20Worlds_%20Countryside,%20City,%20and%20Moonlit%20Forest.png)
at its white dividers and saves the full-height crops as `countryside.png`,
`city.png` and `moonlit-forest.png` in `build`. The same panels supply the
classic, bonus and gold backdrops, respectively. For the game, the generator
omits the sheet's ground, resamples the scenery directly to the native
256×200 playfield and uses ordered checkerboard dithering to blend nearby
colors from the shared 16-color palette. The fixed pattern compresses
better than error diffusion. Only the backdrops are dithered; the existing
HUD, floor and platform artwork are retained. The background adds no sprite
draws and doesn't change the dirty-region copy sizes.

Collision is defined in C, not encoded in the room bitmap: changes to
ledges must be coordinated with `supported()` and the bend art.

## Sprite stream and code tables

Sprites are quantized without dithering to 16 colors. Source RGB transparency
keys are handled separately from quantization; in particular, opaque
black is not transparent. Moving art is generated at four horizontal
preshifts (0, 2, 4, 6 pixels). Width is measured in byte columns after
shifting, height in scanlines.

- `sprites.h` exports the start ID of each named pose group. The hero
  starts at ID 0. Group strides are part of pose selection: e.g. hero shift
  IDs are consecutive; rolling coin IDs are grouped by shift, then spin.
- In `sprites.asm`, `sprite_sizes` is a pair of bytes per ID:
  **height, width**. `sprite_table` is a pair of words per ID:
  **stream address, shape pointer**. `EFFECTS_START` distinguishes the two
  stream banks. A shape is a sequence of column routine addresses and
  plane transitions, ending at `finish_blit`.
- Immediately before each column routine is a clipped-draw table with
  `height / 2 + 1` bytes. Each byte's low two bits mark occupied rows
  in that pair; the remaining bits store the number of packed words
  preceding it. The final entry gives the total words in the column.
- Stream bytes are ordered in plane/column/scanline order. Each byte with
  visible pixels contributes `keep, ink`: a set bit in `keep` preserves
  the existing pixel bit. A fully transparent byte (`keep = $FF`) has no
  stream entry. Opaque bytes (`keep = 0`) write ink directly; partial
  bytes use `(destination & keep) | ink`. `POP B` reads keep into C and
  ink into B. Each sprite bank starts with a reserved word for the
  clipped kernel's IRQ-safe stack seek.
- The last 16 bytes of `ACTORS.BIN` are the palette. A palette entry
  packs red in bits 0–2, green in 3–5 and blue in 6–7. `EFFECTS.BIN`
  has no palette.

`ACTORS.raw` includes **both** sprite banks in pose order. Each entry is
576 bytes: a 24×24 array of palette indices in top-down row-major order,
bottom-aligned within the canvas and filled with index 16 for transparency.
It is a test reference, not included in the floppy. See
[Rendering](rendering.md) for how the target consumes these formats.

## Sound

`MUSIC.BIN` begins with 14 little-endian absolute addresses for AY
registers 0–13. Each points into the remainder of the file as mapped at
`$8EE0`. The generator packs each 512-byte register stream with classic ZX0
and a 256-byte compression window. `MUSIC.raw` concatenates the same
uncompressed streams in register order for verification.

Sound effects are not AY files on disk. They are word sequences in
`main.asm` passed to v6gel's timer effect player, terminated by a zero
word. See [Boot, hardware and audio](runtime.md) for playback.
