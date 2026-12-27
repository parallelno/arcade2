# Rendering

[Documentation index](README.md)

Pipe Relay uses a persistent RAM-disk back buffer and dirty rectangles.
It does not swap completed full-screen buffers every frame. After loading
a room, bank 0 stays clean, bank 1 accumulates the composited image, and
only the affected rectangles are transferred from bank 1 to VRAM.

## Sprite slots and compositing

[game.c](../src/game.c) produces byte-column addresses and pose IDs
(`next`, `poses`). Address zero means hidden. The compositor tracks the
previously rendered positions and poses (`old`, `previous`). The fixed
20-slot list assigns draw order: the bend and POW slots are below enemies
and coins, then the player, score effect and message. The slot originally
reserved for a kicked sprite remains in the layout; kicked enemies and
their splashes now use their respective enemy slots.

[compose.asm](../src/compose.asm) runs three passes:

1. **Compare and restore.** A change in address, visibility or pose queues
   the slot on the normal stack. If it previously existed, restore its
   old footprint from bank 0 into bank 1. Build conservative X and Y
   damage masks from the affected 32-pixel bands.
2. **Draw in layer order.** Draw changed visible sprites and any
   stationary sprite whose bands might overlap damage. A draw expands
   those masks so later, higher layers are restored over it. The masks
   combine damage across sprites, so they can trigger harmless extra
   redraws; they are not exact per-sprite intersection tests.
3. **Present.** Pop the changed rectangles, commit new addresses and
   blit either an old/new union (if the ranges overlap on both axes) or
   the separate footprints. Hidden or newly visible sprites have only
   one footprint. The union height is rounded up to an even scanline count.

HUD digits are outside this pass. The C HUD code caches displayed values
and draws only changed digits at scanline 232. The frame is observable as
complete when `ready` is set, after composition and HUD transfers.

## Two stack-based paths

In [main.asm](../src/main.asm), `copy_rect` backs both `restore` and
`blit`; only their mapping commands differ. It redirects SP to the source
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

## Interrupt safety

These routines run only on the main thread. They save the normal stack
and patch dispatch or loop parameters in writable program RAM. While SP
is reading data, v6gel's IRQ repair restores the word overwritten by the
interrupt's return address using BC, so only `POP B` advances the data
stack and BC must keep the last word. Mapping and initial SP setup happen
with interrupts disabled; `EI` before the first read lets the first
`POP B` complete before an IRQ can run. `finish_blit` restores the normal
SP and mapping before returning. Do not insert calls using the mapped
stack or clobber BC between reads.
