# Pipe Relay documentation

Technical guide for the Vector 06C demo. Start with [Build and run](build.md)
for a fresh checkout, or [Project structure](architecture.md) to find where a
change belongs.

## Table of contents

| Guide | What it covers |
| --- | --- |
| [Project structure](architecture.md) | Repository layout, v6gel versus game code, and how the host and target pieces fit together |
| [Build and run](build.md) | Windows setup, Make targets, dependency graph, outputs and build diagnostics |
| [Tooling](tooling.md) | Local toolchain, pinned dependencies, Devector and headless v6emul |
| [Data formats](data-formats.md) | Floppy resources, planar images, sprite streams, generated tables and AY music |
| [Boot, hardware and audio](runtime.md) | Firmware handoff, RAM-disk banks, IRQ/input scheduling, scroll and sound |
| [Rendering](rendering.md) | Sprite slots, beam scheduling, stack drawing, HUD and back-buffer comparison |
| [Optimization techniques](optimization.md) | CPU and memory tradeoffs, timing pitfalls and how to measure changes |
| [Gameplay](gameplay.md) | Controls, phases, movement, collisions, enemies, POW and scoring |
| [Tests](testing.md) | Firmware boot, keyboard playthrough, pixel oracle, timing and failure diagnostics |

Back to the [project README](../README.md).
