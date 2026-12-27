# Pipe Relay for Vector 06C

A six-phase 8080 platform demo with three arena styles. The field, font,
platform bends, coins and actors come from the supplied sheets in
[refs](refs/). The recording is a movement and gameplay reference, not a
build dependency. The encounters and AY music are original to this demo.

See the [documentation hub](docs/README.md) for architecture, build and
tooling, data formats, rendering, optimization techniques and tests.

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

## Technical overview

C handles movement and gameplay. Handwritten 8080 assembly composites
dirty rectangles in RAM-disk back buffers, using generated routines that
specialize sprite transparency. v6gel provides startup, interrupts,
input, floppy I/O and sound. Start with
[Project structure](docs/architecture.md) or [Rendering](docs/rendering.md).

`.\make.cmd test` boots the floppy in headless v6emul, plays all six
phases with keyboard input and checks screen pixels and machine state.
See [Tests](docs/testing.md) for coverage and diagnostics.