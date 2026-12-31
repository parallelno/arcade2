# Boot, hardware and audio

[Documentation index](README.md)

## Boot and room loading

1. Firmware boots the floppy in drive A and loads the program at `$0100`.
   v6gel startup clears BSS, disables RAM-disk mapping, installs the IRQ
   entry and transfers control to the demo.
2. [main.asm](../src/main.asm) uses `$7E00` for the main stack and draws a
   temporary loading bar in one video plane. It waits for the startup
   palette update and advances the bar after each successful file read.
   On read failure it signals an error through the border and halts.
3. The demo starts music and hooks the keyboard scan, then enters
   [game.c](../src/game.c). `load_room` stages one compressed chunk at a
   time from bank 1 or 2 in a shared main-RAM scratch buffer, decompressing each
   into its plane range in bank 0. It copies the clean room to VRAM and requests
   the game palette. Transitions do not read the floppy again.

## RAM-disk allocation

The four banks are mapped into the CPU's `$8000`–`$FFFF` window.
RAM-disk commands select stack access separately from ordinary memory
access, so a copy can read from one bank using `POP B` while writing to
another bank (or to VRAM) at the same logical addresses.

| Bank | Contents | v6emul test memory address |
| --- | --- | --- |
| 0 | Clean, decompressed room | `$58000` |
| 1 | Compressed gold room, no work buffer | `$68002` |
| 2 | AY decompression workspace and music, extra sprite streams, compressed classic/bonus rooms | AY buffers `$78000`, song `$78EE0`, effects `$79600`, then rooms |
| 3 | Main sprite stream and palette | `$88000` |

The last column is the emulator's memory inspection address, not the
8080 address. Live VRAM is inspected at `$8000`.

## Interrupt and game clocks

At nominal 50 Hz, v6gel reads controls and services palette, border,
vertical scroll and sound. The demo's hook records each key sample at
the current byte-sized IRQ counter index, before v6gel increments that
counter. The main loop consumes pending samples in order using its own
wrapping cursor; a jump is detected on the rising edge of the sampled
jump controls. Movement and collisions advance per serviced IRQ.
Animation and timers such as the bonus second counter mostly use every
second update. POW recharge and splash motion use the movement clock.

After consuming the pending steps the main loop renders the latest state
once, without showing the intervening simulation states or waiting for a
fixed 25 FPS boundary. The gameplay loop polls if it has caught up;
rendering is CPU-limited and can miss a display refresh. The byte counter
wraps after 256 interrupts and is not a long-duration timestamp. Tests
distinguish serviced IRQs from video refreshes because short masked
sections can prevent servicing an IRQ.

POW shake changes `v6_scr_offset_y`, which the interrupt handler writes to
the hardware scroll port. This shifts the displayed scanlines, including
the HUD, without changing the artwork in VRAM or collision coordinates.
The neutral value is 255.

## Audio

v6gel advances the AY player on interrupts. Its decoder uses a 256-byte
ring for each of the 14 register streams in bank 2, below the loaded song
data. Timer effects for bumps, pickups, kicks and damage play alongside
the AY song. The graphics streams sharing bank 2 start at `$9600`, outside
the song window; the build rejects a song that grows across that boundary.

For the stack rules that let the IRQ run during drawing, see
[Rendering](rendering.md).
