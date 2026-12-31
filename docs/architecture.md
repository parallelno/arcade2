# Project structure

[Documentation index](README.md)

Pipe Relay is an 8080 program with a Windows-hosted asset pipeline and
emulator test harness. The host Python code is not part of the game binary.

| Path | Responsibility |
| --- | --- |
| [src/assets.py](../src/assets.py) | Crops and quantizes art, generates sprite code and tables, and packs rooms and music |
| [src/game.c](../src/game.c) | Game loop, phase rules, player and enemy movement, collision, scoring and sprite layout |
| [src/main.asm](../src/main.asm) | Startup, file loading, input hook, room initialization, sound cues and low-level sprite and rectangle transfers |
| [src/beam.asm](../src/beam.asm) | Dirty-band planning, PIT admission, and direct VRAM restore/draw; included by `main.asm` |
| [src/compose.asm](../src/compose.asm) | Original back-buffer compositor, not linked in the experiment |
| [src/test.py](../src/test.py) | Host-side keyboard-driven test and independent pixel checks |
| [Makefile](../Makefile), [make.cmd](../make.cmd) | Build graph, local Windows entry point, run and test targets |
| [scripts/](../scripts/) | Toolchain setup and Python dependency pins |
| [refs/](../refs/) | Art inputs and visual references; only the four named PNGs are build inputs |
| [fdd/](../fdd/) | Checked-in bootable floppy image; normal builds do not update it |
| `build/`, `tools/local/`, `.venv/` | Ignored generated outputs, local tools and host Python environment |

## Target code boundaries

**v6gel**, fetched by setup, provides the freestanding startup, interrupt
handler, keyboard scanning, native floppy reader, RAM-disk helpers, palette
and scroll output, ZX0 decoder and sound runtime. The Makefile assembles its
`engine/v6.asm` into `v6.o`. The demo does not use v6gel's room system or its
hero simulation for collision and movement.

**The demo's assembly** owns the floppy resource list, RAM-disk placement,
loading bar, input history hook and rendering backend. It unpacks each room
into the clean field bank, copies it to the work bank and VRAM, and provides
the C-callable `load_room`, `compose`, `draw_actor`, `blit` and sound entry
points.

**The C game** consumes the IRQ clock and sampled controls. It decides what
is visible by filling sprite positions and pose IDs; the assembly compositor
decides how to update the buffers. The assembly/C interface shares the four
slot arrays (`old`, `next`, `previous`, `poses`) and the draw parameters
(`sprite_index`, `columns`, `rows`). Assembly relies on the slot count and
ordering, which the test's reference renderer also uses.

## From art to a frame

```text
PNG sheets -> asset generator -> binaries and generated pose tables
game.c + main.asm (including beam.asm) + v6gel -> linked boot program
boot program + six resources -> FDD -> Vector 06C or emulator
IRQ input -> game update -> sprite slots -> work bank -> VRAM
```

For the on-target startup sequence and bank map, see [Boot, hardware and
audio](runtime.md). For the build prerequisites and outputs, see
[Build and run](build.md).
