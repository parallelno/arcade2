# Build and run

[Documentation index](README.md)

Use 64-bit PowerShell on Windows x64. Setup needs internet access,
`curl.exe` and `tar.exe`. No global compiler, Python or Arcade1 checkout
is required. A Vector 06C needs floppy boot firmware, a 256 KiB RAM disk
and AY hardware for music.

From the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
.\make.cmd
.\make.cmd run
.\make.cmd test
```

| Command | Effect |
| --- | --- |
| `.\make.cmd` | Incremental build of the disk and linker map |
| `.\make.cmd run` | Build if needed, write `build\settings.json`, launch Devector with the built disk mounted and the firmware path set |
| `.\make.cmd test` | Build if needed, then run the headless firmware-to-gameplay suite |
| `.\make.cmd -B test` | Force regeneration, reassembly and relinking before the suite |

The checked-in [floppy image](../fdd/arcade.fdd) is a separate snapshot for
playing without a build. Boot the FDD in drive A: the linked ROM alone does
not include the resources the program expects to load from disk.

## Build graph

1. The [Makefile](../Makefile) runs the local Python on
   [assets.py](../src/assets.py) when its inputs change. A grouped rule emits
   all six `.BIN` resources, the `.raw` test data, `rooms.asm`, `sprites.asm` and
   `sprites.h`. Keep the four named source PNGs in [refs/](../refs/);
   the videos, title sheet and screenshots are not build inputs.
2. v6asm assembles the demo and v6gel to `main.o` and `v6.o`. The former
   depends on the resource sizes, generated sprite assembly and compositor.
3. v6clang compiles `game.c` against the generated sprite IDs with
   `-target i8080-unknown-v6clang -ffreestanding -Os -fno-inline-functions`.
   Warnings are errors. It links the three objects with `-nostdlib`, using
   v6gel's startup rather than the standard C runtime.
4. Linking writes `build\arcade.rom` and `build\arcade.map`. The build
   rejects a missing `__bss_end` or an address at or above `$7C00`, reserving
   space below the main stack at `$7E00`. Assembly also checks that resource
   sizes fit their mapped RAM-disk windows.
5. v6fdd puts the boot program and six named resources on
   `build\arcade.fdd`. Neither `all` nor `test` copies it into `fdd\`.

## Diagnostics

- If `make.cmd` asks for setup, check the local Make executable and
  `.venv\env\Scripts\python.exe`; copying a global executable onto `PATH`
  does not satisfy the wrapper.
- For a missing PNG or a stale asset, check the exact names in the grouped
  rule, then force a rebuild with `-B`. Edit the generator, not
  `build\sprites.asm` or `build\sprites.h`.
- For a stack overlap error, inspect the latest `arcade.map` for code and
  BSS growth; for a RAM-disk window error, inspect the sizes of the generated
  `.BIN` files. These are different memory budgets.
- If a disk mounts but doesn't start in an emulator, check that it boots
  the floppy firmware rather than launching the standalone ROM.

See [Tooling](tooling.md) for local paths and [Tests](testing.md) for
emulator diagnostics.
