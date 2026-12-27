# Tooling

[Documentation index](README.md)

[setup-dev.ps1](../scripts/setup-dev.ps1) is the source of truth for tool
versions, download URLs and archive checksums.

| Tool | Repository-local location | Used for |
| --- | --- | --- |
| GNU Make | `tools\local\make\bin\make.exe` | Incremental build, run and test targets; invoked by [make.cmd](../make.cmd) |
| v6asm and v6fdd | `tools\local\v6asm\target\release\` | Assemble relocatable 8080 objects and create the bootable MicroDOS floppy |
| v6clang | `tools\local\v6clang\bin\` | Compile freestanding 8080 C, link objects and produce a symbol map |
| v6gel | `tools\local\v6gel\engine\` | Target-side engine source assembled into the boot program |
| Salvador | `tools\local\zx0\salvador.exe` | Classic ZX0 compression for rooms and AY register streams |
| uv and CPython | `tools\local\uv\uv.exe`, `.venv\env\Scripts\python.exe` | Local Python provisioning and development environment |
| Devector | `tools\local\devector\devector.exe` | Interactive play and debugging; its `boot\boots.bin` is also used in tests |
| v6emul | `tools\local\v6emul\v6emul.exe` | Headless execution and loopback IPC for automated tests |

## Setup behavior

Setup checks expected files in existing archive installations. Downloads
handled by its archive helper are verified with SHA-256 before extraction.
For the assembler and floppy tools it installs a local Rust toolchain,
vendors the crates from the pinned `Cargo.lock` with checksum checks, then
builds in locked, offline release mode. Rust, Cargo and its cache stay under
`tools\local`; uv's managed Python and cache stay under `.venv`.

uv installs CPython 3.12.12 and synchronizes
[requirements-dev.txt](../scripts/requirements-dev.txt). Pillow is used
for asset conversion and test screenshots; msgpack encodes emulator IPC.
Setup does not need to add these tools to the system `PATH`. If setup
reports an incomplete installation, repair or remove only the named local
tool directory and rerun it.

## Working below Make

Use Make for ordinary builds so the generated tables and disk stay in
sync. For a compiler investigation, listing the assembly is enough to
inspect generated branches and register spills without editing the build:

```powershell
.\tools\local\v6clang\bin\clang.exe -target i8080-unknown-v6clang -I. -ffreestanding -Os -fno-inline-functions -S src\game.c -o -
```

Generate the sprite header with `.\make.cmd` first. Use the map from the
matching build before making statements about program-counter addresses.
For graphics or timing changes, prefer the emulator route in
[Tests](testing.md) over timing Windows wall-clock execution.
