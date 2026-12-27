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

- **Left / Right** accelerate and wrap at the edges. Release or reverse
  to skid to a stop. **Space**, **Up** or **Tab** jumps up to 64 pixels.
  Release before jumping again. Jump through gaps to climb; hitting
  a ledge from underneath stops the jump and bends three tiles.
- Jump immediately to flip the first shell. A local hit earns **10** points.
  Touch an overturned enemy to kick it away for **800**. Bumping it again
  can set it upright. Enemies recover after six seconds and move faster.
- Walk under POW and jump to shake the screen and flip grounded enemies.
  The block compresses and recharges in three seconds. Step just left of
  POW, jump again and steer onto the first ledge. Climb through the gap near the left
  wall, then through the center gap to reach the top.
- Falling enemies collect rolling coins for you for **800** points each.
  Kicked enemies fall through the platforms and splash at the bottom.
- Moving enemies cost a life. You blink briefly after respawning. `NEXT`
  advances after two seconds or a new game-control press, keeping your
  score and lives. Press **Space** at `CLEAR` or `LOST` to start a new run.

| Phases | Challenge |
| --- | --- |
| 1–3 | Shells walk off ledges, fall to lower tiers and return through the pipes. The last survivor speeds up. Kicks can release a rolling coin worth 800 points. |
| 4 | Collect eight spinning coins in 20 seconds. Each is worth 800 points. A perfect room grants one extra life; timeout still advances the game. |
| 5–6 | Gold platforms with crabs, then a mixed wave. The first local bump angers a crab; the second flips it. |

## Implementation and tests

[assets.py](src/assets.py) converts sheet crops to 16-color planar graphics,
generates shared 8080 column routines and packs the fields and 14 AY register
streams with classic ZX0. [main.asm](src/main.asm) boots via v6gel, loads six
files and starts interrupt-driven music. After firmware boot, the loading
bar advances once per file. Compressed rooms stay in main RAM
for transitions without further disk reads. RAM-disk allocation:

| Bank | Contents |
| --- | --- |
| 0 | Clean 32 KiB playfield |
| 1 | Composited 32 KiB back buffer |
| 2 | AY decoder workspace, music at `$8EE0`, skid, splash and POW frames at `$A000` |
| 3 | Packed mask/ink pairs for all four horizontal shifts and the palette |

[game.c](src/game.c) steps movement and collisions once per serviced 50 Hz
interrupt (two pixels per step, 100 pixels per second walking). Timers and
animation advance at 25 Hz. The IRQ saves a keyboard sample for each step.
If rendering spans several interrupts, the main loop replays those inputs
in order, then draws the latest state once. Rendering can reach 50 FPS. Each
bend shows three poses and can strike each enemy once. Bumps, kicks, pickups
and damage use timer sound effects alongside AY music.

[compose.asm](src/compose.asm) compares positions and poses, stacks changed
rectangles and restores their old backgrounds from bank 0. A conservative
overlap check redraws affected foreground layers in bank 1. Overlapping
old and new positions share one VRAM blit. The stack routines copy byte
columns in row pairs: coins use 8x16, enemies 16x16 and the player 16x24,
with preshifts of 0, 2, 4 and 6 pixels. Nonzero shifts add one byte column.
HUD digits use 8x8. Generated
code specializes the transparency pattern, not the pixel values: `POP B`
reads mask and ink from bank 3 or 2. Transparent bytes are skipped, opaque bytes
stored directly and partial bytes masked. The uncompressed sprite reference
is used only by tests.

`.\make.cmd test` runs [test.py](src/test.py) against the boot firmware and
FDD in headless v6emul. It sends keyboard presses and releases over loopback
IPC without patching game state. It checks the disk load, RAM banks, VRAM
against an independent pixel-by-pixel composition,
movement and timer cadence, all four walking shifts, bend and restoration
pixels, jump height, braking, POW shake and recharge, kicks, splashes, score,
player and enemy coin pickup,
bonus timeout, crab hits, all six phases, restart, life loss and decoded AY
streams. Screenshots include `build\bend.png`, `build\bonus.png`,
`build\crab.png` and `build\clear.png`. Use `.\make.cmd -B test` for a full
rebuild.