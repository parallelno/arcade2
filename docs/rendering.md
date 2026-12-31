# Rendering

[Documentation index](README.md)

On `experiment/beam-raced-renderer`, Pipe Relay writes gameplay sprites
directly to VRAM. Bank 0 keeps a clean copy of the room for restoration.
The base branch retains the original dirty-rectangle back buffer.

## Sprite slots and compositing

[game.c](../src/game.c) produces byte-column addresses and pose IDs
(`next`, `poses`). Address zero means hidden. The compositor tracks the
previously rendered positions and poses (`old`, `previous`). The fixed
20-slot list assigns draw order: the bend and POW slots are below enemies
and coins, then the player, score effect and message. The slot originally
reserved for a kicked sprite remains in the layout; kicked enemies and
their splashes now use their respective enemy slots.

The experiment follows the band and timer admission idea in v6gel's
`11_sprite_frame_onscr2` sample. [beam.asm](../src/beam.asm) divides the
screen into independent 32-scanline bands. A sprite crossing a boundary
is restored and redrawn in slices; it no longer merges those bands.
Each transaction restores old footprints from bank 0, then draws new or
overlapping sprites in layer order. Horizontal damage bounds keep
unrelated stationary sprites out of the transaction. A restored
footprint is rounded out to even rows before clipping for the stack copy.

The scheduler polls PIT channel 2, synchronized by the video IRQ,
and leaves channels 0 and 1 available for sound effects. It budgets
setup, sprite work and IRQ time against each band's raster window.
If a band is too expensive, the planner tries 8-row slices, then 4-row
slices. If even a 4-row slice is over budget, it rejects the entire
update before writing to VRAM and increments `beam_overloads`. The
compositor commits its sprite slots only after all transactions finish.
This preserves per-band safety, not whole-screen atomic presentation:
different bands may display the new state on different refreshes.

HUD digits use a separate timed window. Room loads still copy the full
clean room to VRAM outside the gameplay scheduler.

The reference sample's asset generation completed, but its standalone
ROM build stopped at the unresolved `../../engine/common/v6_consts.asm`
include. The timings below compare the two Pipe Relay builds, not the
standalone sample.

## Phase-one comparison

The builds booted their real floppy in v6emul. The walker held Right
after the opening capture; the benchmark took 20 consecutive render-start
intervals at 3 MHz, including game logic and beam waits.

| Renderer | Average | Range | Starts per second |
| --- | ---: | ---: | ---: |
| Original back buffer | 30.54 ms | 10.67–55.29 ms | 32.75 |
| Direct VRAM, merged bands | 92.55 ms | 48.65–102.60 ms | 10.81 |
| Direct VRAM, clipped bands | 50.57 ms | 20.52–69.83 ms | 19.77 |

Run `src\test.py --bench-render` with the local Python interpreter; pass
`--build <directory>` for a saved original build with its floppy, map,
ROM, and raw phase-one assets. The [raster tests](testing.md) verify
selected walking, bend, and crowded-enemy transactions in v6emul,
including 8- and 4-row fallback. They do not establish tear-free
operation for every game state or on physical hardware.

## Two stack-based paths

In [main.asm](../src/main.asm), `copy_rect` copies from the clean room
straight to VRAM. It redirects SP to the source
column and uses `POP B` and consecutive byte stores to copy row pairs.
The selected entry into the unrolled tail copies up to 48 scanlines.
`HL` advances byte columns, with a stride correction at the end of each
plane. Inputs are `HL` (destination address), `columns` (byte columns)
and `rows` (positive even scanline count).

`draw_actor` selects a stream bank by `sprite_index`, redirects SP to the
packed sprite data, then walks the generated column routine addresses.
Generated instructions specialize transparency: skip transparent bytes,
store opaque ink directly, and read/modify/write partial bytes. **The
graphics bytes are data, not immediates baked into instructions.** The
stream format is described in [Data formats](data-formats.md).

For a partial draw, the compositor instead uses the generated row-pair
prefix table to seek directly into the existing packed column stream.
The clipped kernel handles odd first and last rows and reuses unrolled
row-pair writes between them. No extra sprite copies are stored in RAM disk.

## Interrupt safety

These routines run only on the main thread. They save the normal stack
and patch dispatch or loop parameters in writable program RAM. While SP
is reading data, v6gel's IRQ repair restores the word overwritten by the
interrupt's return address using BC, so only `POP B` advances the data
stack and BC must keep the last word. Mapping and initial SP setup happen
with interrupts disabled; `EI` before the first read lets the first
`POP B` complete before an IRQ can run. After repositioning SP within a
clipped sprite, the kernel reads the preceding word to seed BC even when
the slice is fully transparent. `finish_blit` restores the normal SP and
mapping before returning. Do not insert calls using the mapped stack or
clobber BC between reads.
