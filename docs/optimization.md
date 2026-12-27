# Optimization techniques

[Documentation index](README.md)

The 8080 has roughly 60,000 cycles per 50 Hz refresh at 3 MHz. The
same CPU handles gameplay, composition, transfers and interrupt work.
50 Hz movement does not imply 50 visible frames per second under load.

| Technique | Work avoided | Tradeoff |
| --- | --- | --- |
| Persistent back buffer and dirty rectangles | Full-screen composition and copies in the gameplay loop | Requires correct restoration and redraw order when layers overlap |
| Rectangle unions and variable-size transfers | Repeated blits for overlapping old/new bounds; unused rows and byte columns | A union can copy pixels outside both footprints, and its height must be even |
| Assembly compositor | Register spills and stack-relative bookkeeping that the 8080 compiler emitted in the hot C path | Fixed slot layout and shared globals couple it to the C renderer |
| Stack reads and unrolled row pairs | Byte-at-a-time source address maintenance and a branch for every copied pair | Requires IRQ repair and temporarily repurposes SP |
| Generated column routines | Checking transparency and applying masks to every byte at runtime | Extra code in main RAM; dispatch and shared-tail jumps still cost cycles |
| Shared shapes, columns and suffixes | Repeated column code across poses, shifts or planes | Tail sharing is safe only after the initial stack read, with a compatible row reset |
| Four horizontal preshifts | Runtime shifting or carrying bits across screen bytes | Costs sprite data space and usually a third column for a shifted 16-pixel sprite |
| Decimal score digits and cached HUD | Decimal division for score display and repeated digit draws | Score arithmetic manages decimal carries explicitly; HUD is separate from the compositor |
| Compressed rooms and music streams | Main-RAM storage for all rooms and RAM-disk song payload | Rooms still unpack and copy on entry; AY data is decoded during playback |
| IRQ-driven simulation with render coalescing | Rendering obsolete intermediate states during catch-up | Some updates are not shown; polling still consumes spare CPU when caught up |

## Measure CPU, cadence and memory separately

- Compare the same room, route, inputs and number of **video refreshes**.
  Include movement and coin-heavy bonus scenes; idle can hide expensive
  updates. FPS from `render_id` is a count of render starts, not proof of
  completed or even-paced presentation. Inspect `ready` or pixel checks
  as well. Report long gaps between frames, not just mean FPS.
- Count serviced interrupts separately from video refreshes. Use modular
  differences on both `game_updates_required` and `render_id`; take
  readings before a counter can wrap an entire 256-count interval.
- For a hot-path investigation, compare compiler listings or sample 8080
  PCs against the matching `arcade.map`. Static instruction counts reveal
  code size and spill sites, not how often those instructions execute.
- Check `__bss_end` for main-RAM headroom and the size of each packed
  resource against its bank window. More preshifted art can increase
  both the packed streams and generated code.
- Run the [pixel oracle and keyboard route](testing.md) on the same
  build before trusting a speedup. Skipped drawing can look fast in a
  timing-only measurement. This matters when changing compiler flags
  or register-heavy C: `supported()` already documents one compiler
  workaround for the platform-height comparison.

See [Rendering](rendering.md) for invariants and [Build and run](build.md)
for the build-time guards.
