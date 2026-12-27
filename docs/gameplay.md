# Gameplay rules

[Documentation index](README.md)

**Left / Right** accelerate and wrap at the edges. Release or reverse to
skid. **Space**, **Up** or **Tab** jumps on a fresh press while grounded.
From the starting position, jump to flip the first shell. For the wider
route, hit POW from underneath, step just left of it, then jump and steer
onto the first ledge. Use the side gap to reach the middle and the center
gap to reach the top.

| Phase | Arena and objective |
| --- | --- |
| 1–3 | Shell waves on the normal field, with different starting positions and patrol cadence |
| 4 | Collect eight coins in 20 seconds; a perfect room grants an extra life, and timeout still advances |
| 5 | Crabs on gold platforms; a first local hit angers a crab and a second flips it |
| 6 | Mixed shell and crab wave on the gold field |

## Motion, hits and pickups

Movement and collisions use the 50 Hz IRQ-derived clock. Horizontal
inertia accumulates travel in fractions of a two-pixel step; at full
speed the player travels 100 pixels per second. The player can skid
on the ground. The free jump rises 64 pixels: collision with the
underside of a ledge or POW cuts it short. Descending collision checks
scan each crossed height so the player does not skip a landing surface.
Playfield support is checked against platform spans using the player's
center, not by reading VRAM.

A ledge hit deforms three tiles and can strike an enemy on that ledge
once per wave. A local hit awards 10 points. A flipped enemy recovers in
roughly six seconds of simulation; the last survivor speeds up. Enemies
can walk off ledges, fall and return through a pipe. A grounded enemy
touched while flipped is kicked away for 800 points once its bounce has
finished. Kicked enemies fall through ledges and splash at the bottom.

Kicks can release a rolling coin outside the bonus room. The player or a
falling enemy can collect it for 800 points. POW flips eligible grounded
enemies and shakes the displayed screen vertically. It remains solid and
visible while compressed; it recharges after 150 movement steps (three
seconds at 50 Hz).

Contact with an active enemy costs a life. A surviving player respawns
with brief immunity. `NEXT` retains score and lives and advances after
two seconds of serviced IRQs or a fresh game-control press. Kicks and
splashes can finish behind the phase-end message. `CLEAR` and `LOST`
wait for a fresh jump-control press and start a new run.

See [game.c](../src/game.c) for the rules and [Tests](testing.md) for the
automated route through them.
