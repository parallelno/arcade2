# Pipe Relay for Vector 06C

A single-screen 8080 platform demo. Clear three patrolling shells with three
lives and one POW block. The demo uses the field, font, tiles and actors from
the supplied sheets in [refs](refs/). The recording is a visual reference,
not a build dependency. The route, patrol rules and AY score are new.

## Build and play (Windows x64)

From the repository root in 64-bit PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
.\make.cmd
.\make.cmd run
.\make.cmd test
```

Setup needs internet access, `curl.exe` and `tar.exe`. It uses the Arcade1
tool versions and archive checksums, builds v6asm and v6fdd with local Rust,
and installs GNU Make, v6clang, v6gel, Salvador, Devector, v6emul and a
managed Python environment under `tools\local` and `.venv`. No Arcade1
checkout, global compiler or system Python is required. Keep the four PNG
inputs named in the [Makefile](Makefile) in `refs\`.

The default target writes `build\arcade.fdd`, `build\arcade.rom` and
`build\arcade.map`. **Boot the FDD**, not the ROM alone: graphics and
music load from drive A. `run` opens Devector with the disk mounted.
Use a Vector 06C with a 256 KiB RAM disk, floppy boot firmware and AY sound.

## Controls and first moves

- **Left / Right** walk. **Space**, **Up** or **Tab** jumps. Release before
  the next jump. Platforms are one-way; walk off an edge to drop.
- Jump immediately under the first shell to flip it. Touch a flipped shell
  on its platform to kick it away. A moving shell costs one life on contact.
- Walk right into the gap, land below POW, then jump and steer left back
  onto the lower platform. POW flips every patrol temporarily, once per
  round. Climb the middle and upper-right platforms to finish.
- `LIFE` counts lives and `LEFT` counts remaining shells. Press **Space**
  after `CLEAR` or `LOST` to reset the round.

## Implementation and tests

[assets.py](src/assets.py) converts sheet crops to 16-color planar graphics,
generates pre-shifted mask/ink pairs and packs the field and 14 AY register
streams with classic ZX0. [main.asm](src/main.asm) boots via v6gel, loads the
three disk files and starts interrupt-driven music. RAM-disk allocation:

| Bank | Contents |
| --- | --- |
| 0 | Clean 32 KiB playfield |
| 1 | Composited 32 KiB back buffer |
| 2 | AY decoder workspace and score at `$8EE0` |
| 3 | Masked frames and palette |

[game.c](src/game.c) updates the patrols and player, restores old rectangles
from bank 0, draws all overlapping objects in bank 1 and blits old and new
24x24 rectangles to VRAM after a frame interrupt. The linker map check
reserves space below the stack.

`.\make.cmd test` runs [test.py](src/test.py) against the boot firmware and
FDD in headless v6emul. It sends keyboard presses and releases over loopback
IPC without patching game state. It checks the disk load, RAM banks, VRAM,
platform landings, POW, kicks, victory, restart, life loss and decoded AY
streams. Screenshots are saved as `build\start.png`, `build\clear.png` and
`build\lost.png`. Use `.\make.cmd -B test` for a full rebuild.