# Pipe Relay for Vector 06C

A six-phase 8080 platform demo with three arena styles. The field, font,
platform bends, coins and actors come from the supplied sheets in
[refs](refs/). The recording is a movement and gameplay reference, not a
build dependency. The encounters and AY music are original to this demo.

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

- **Left / Right** walk and wrap at the edges. **Space**, **Up** or **Tab**
  jumps. Release before jumping again. Jump through gaps to climb; hitting
  a ledge from underneath stops the jump and bends three tiles.
- Jump immediately to flip the first shell. A local hit earns **10** points.
  Touch an overturned enemy to kick it away for **800**. Bumping it again
  can set it upright. Enemies recover after six seconds and move faster.
- Walk under POW, jump, then steer left onto the first ledge. POW flips
  grounded enemies once per phase. Climb through the gap near the left
  wall, then through the center gap to reach the top.
- Moving enemies cost a life. You blink briefly after respawning. Press
  **Space** at `NEXT` to continue with your score and lives, or at `CLEAR`
  or `LOST` to start a new run.

| Phases | Challenge |
| --- | --- |
| 1–3 | Shells walk off ledges, fall to lower tiers and return through the pipes. The last survivor speeds up. Kicks can release a rolling coin worth 800 points. |
| 4 | Collect eight spinning coins in 20 seconds. Each is worth 800 points. A perfect room grants one extra life; timeout still advances the game. |
| 5–6 | Gold platforms with crabs, then a mixed wave. The first local bump angers a crab; the second flips it. |

## Implementation and tests

[assets.py](src/assets.py) converts sheet crops to 16-color planar graphics,
generates pre-shifted mask/ink pairs and packs the field and 14 AY register
streams with classic ZX0. [main.asm](src/main.asm) boots via v6gel, loads six
files and starts interrupt-driven music. Compressed rooms stay in main RAM
for transitions without further disk reads. RAM-disk allocation:

| Bank | Contents |
| --- | --- |
| 0 | Clean 32 KiB playfield |
| 1 | Composited 32 KiB back buffer |
| 2 | AY decoder workspace, score at `$8EE0`, extra frames at `$A000` |
| 3 | Masked frames and palette |

[game.c](src/game.c) runs physics every two 50 Hz interrupts (100 pixels per
second walking), independently of rendering. Each bend shows three poses
and can strike each enemy once. Old rectangles are restored from bank 0;
all overlapping objects are drawn in bank 1 before the 24x24 blits to
VRAM. Only changed HUD digits are redrawn. Bumps, kicks, pickups and damage
use timer sound effects alongside AY music.

`.\make.cmd test` runs [test.py](src/test.py) against the boot firmware and
FDD in headless v6emul. It sends keyboard presses and releases over loopback
IPC without patching game state. It checks the disk load, RAM banks, VRAM,
walking speed, bend and restoration pixels, POW, kicks, score, coin pickup,
bonus timeout, crab hits, all six phases, restart, life loss and decoded AY
streams. Screenshots include `build\bend.png`, `build\bonus.png`,
`build\crab.png` and `build\clear.png`. Use `.\make.cmd -B test` for a full
rebuild.