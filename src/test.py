"""Boot the actual floppy; interact only through v6emul's keyboard."""
import argparse
import re
import socket
import struct
import subprocess
import time
from pathlib import Path

import msgpack
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument("--build", type=Path, default=Path("build"))
parser.add_argument("--bench-render", action="store_true")
parser.add_argument("--check-beam", nargs="?", const="walk", choices=("walk", "bend", "dense"))
args = parser.parse_args()
BUILD = args.build
TOOLS = Path("tools/local")
SYMBOLS = {name: int(addr, 16) for addr, name in re.findall(
    r"^\s*([0-9a-f]+)\s+\w+\s+\w+\s+\d+\s+(\w+)\s*$",
    (BUILD / "arcade.map").read_text(), re.M)}
LEFT, UP, RIGHT, SPACE = 0x25, 0x26, 0x27, 0x20


def check(sock, stream):
    def request(cmd, **data):
        packet = msgpack.packb(dict(cmd=cmd, data=data))
        sock.sendall(struct.pack("<I", len(packet)) + packet)
        size, = struct.unpack("<I", stream.read(4))
        reply = msgpack.unpackb(stream.read(size), raw=False)
        assert reply["ok"], reply
        return reply.get("data")

    def run(frames):
        request(50, haltExit=False, maxFrames=frames, maxCycles=0)

    def memory(addr, size):
        return bytes(request(93, addr=addr, len=size)["data"])

    def value(name):
        return memory(SYMBOLS[name], 1)[0]

    def key(code, down):
        request(47, scancode=code, action=int(down))

    def until(name, target, limit=250):
        for _ in range(limit):
            if value(name) == target:
                return
            run(1)
        raise AssertionError((name, target, state()))

    def state():
        return {s: value(s) for s in ("phase", "tick", "player_x", "height", "grounded",
                "power", "remaining", "lives", "bend", "v6_action_code")} | {
            s: list(memory(SYMBOLS[s], 3))
            for s in ("enemy_x", "enemy_y", "flipped", "gone", "falling", "bounce")}

    def frame():
        # A render can finish and the next update start within one video scan.
        previous = value("render_id")
        for _ in range(20):
            run(1)
            if value("render_id") != previous:
                return
        raise AssertionError(("render stalled", state(), request(11)))

    def wait_state(name, target):
        for _ in range(100):
            if value(name) == target:
                return
            frame()
        raise AssertionError((name, target, state()))

    def walk(x):
        right = x > value("player_x")
        direction = RIGHT if right else LEFT
        peak = value("height")
        key(direction, True)
        for _ in range(120):
            if not value("remaining") or not value("lives"):
                break
            if (value("player_x") >= x if right else value("player_x") <= x):
                break
            run(1)
            peak = max(peak, value("height"))
        else:
            raise AssertionError((x, state()))
        key(direction, False)
        return peak

    def jump(code=SPACE):
        key(code, True)
        # A redraw can already be in flight when the key goes down.
        for _ in range(12):
            run(1)
            if not value("grounded"):
                break
        key(code, False)
        assert not value("grounded"), state()

    def land(y):
        until("grounded", 1)
        assert value("height") == y, state()

    def rise(y):
        for _ in range(24):
            if value("height") >= y:
                return True
            if not value("remaining"):
                return False
            run(1)
        raise AssertionError(("jump did not reach", y, state()))

    def points():
        return int("".join(map(str, memory(SYMBOLS["score"], 6))))

    def advance(phase, code=SPACE):
        assert not value("remaining") or not value("lives"), state()
        if value("lives"):
            until("phase_done", 1)
        else:
            until("ready", 1)
        if code is None:
            clock = value("game_updates_required")
            until("phase", phase, 105)
            elapsed = (value("game_updates_required") - clock) & 255
            assert 99 <= elapsed <= 101, (elapsed, state())
        else:
            key(code, True)
            if value("lives"):
                until("phase", phase, 8)
            else:
                until("ready", 0, 5)
            key(code, False)
        until("phase", phase)
        until("ready", 1)
        assert value("power") and value("height") == 32

    def sweep():
        x = value("player_x")
        clock = value("game_updates_required")
        motion = value("motion")
        walk(106)
        elapsed = (value("game_updates_required") - clock) % 256
        steps = (value("motion") - motion) % 256
        # Initial acceleration costs pixels; an in-flight frame can lag IRQs.
        assert abs(value("player_x") - x - 2 * steps) <= 12, (steps, state())
        assert abs(steps - elapsed) <= 12, (steps, elapsed, state())
        wait_state("momentum", 0)
        assert 112 <= value("player_x") <= 128, state()
        if value("phase") == 5:
            # POW only reaches grounded crabs; wait for both drops to finish.
            for _ in range(30):
                if memory(SYMBOLS["enemy_y"] + 1, 2) == bytes([80, 128]):
                    break
                frame()
            else:
                raise AssertionError(state())
        jump(UP)
        wait_state("power", 0)
        assert all(memory(SYMBOLS["flipped"], 3)), state()
        assert value("v6_scr_offset_y") != 255
        walk(106)
        land(32)
        wait_state("momentum", 0)
        jump()
        if not rise(53):
            return
        peak = walk(40)
        assert 94 <= peak <= 96, (peak, state())
        land(80)
        if value("phase") == 1:
            assert value("remaining") == 2 and points() == 810, state()
            for _ in range(4000):
                if (value("ready") and not value("enemy_y") and value("splash")
                        and memory(SYMBOLS["next"] + 4, 1)[0] == 16):
                    break
                request(50, haltExit=False, maxFrames=0, maxCycles=600)
            else:
                raise AssertionError(("no rendered splash", state()))
            capture("splash", advance_scan=False)
            assert memory(SYMBOLS["old"] + 4, 1)[0] == 16
            wait_state("momentum", 0)
            # Let the coin roll ahead of the second shell on the middle tier.
            until("coin_x", 116)
        if value("phase") in (3, 5):
            key(LEFT, True)
            wait_state("remaining", 1)
            key(LEFT, False)
            if value("phase") == 3:
                walk(204)
                wait_state("momentum", 0)
                if value("player_x") < 184:
                    walk(194)
                    wait_state("momentum", 0)
        elif value("phase") != 1:
            # Leave room for the skid before reversing at the left screen edge.
            walk(24)
            wait_state("momentum", 0)
            walk(34)
            wait_state("momentum", 0)
        elif value("player_x") < 24:
            walk(34)
            wait_state("momentum", 0)
        jump()
        if value("phase") == 5:
            walk(104)
            assert not value("remaining"), state()
            return
        if not rise(101):
            return
        if value("phase") == 3:
            walk(144)
        else:
            walk(88)
        land(128)
        if value("phase") == 1:
            key(RIGHT, True)
            for _ in range(55):
                if memory(SYMBOLS["gone"] + 1, 1)[0]:
                    break
                run(1)
            else:
                raise AssertionError(("second shell not kicked", state()))
            key(RIGHT, False)
            until("coin_y", 0, 55)
            assert not value("coin_y") and points() == 2410, state()
            assert value("player_x") + 14 < value("coin_x"), state()
        walk(160)
        walk(136)
        wait_state("momentum", 0)
        assert value("height") == 128 and 104 <= value("player_x") < 136, state()
        jump()
        if not rise(176):
            return
        walk(184)
        if value("remaining"):
            key(RIGHT, True)
            wait_state("remaining", 0)
            key(RIGHT, False)
            until("ready", 1)
        assert value("lives") == 3, state()

    def check_pixels(name):
        for _ in range(500):
            if value("ready"):
                break
            request(50, haltExit=False, maxFrames=0, maxCycles=2000)
        else:
            raise AssertionError(("blit timeout", state()))
        field = ("FIELD", "BONUS", "GOLD")[value("room")]
        expected = bytearray((BUILD / (field + ".raw")).read_bytes())
        assert memory(0x58000, 32768) == expected
        background = bytes(expected)
        screen = memory(0x8000, 32768)
        # Recompose from uncompressed pixels, independent of masks and dirty regions.
        sprites = (BUILD / "ACTORS.raw").read_bytes()
        positions = struct.unpack("<20H", memory(SYMBOLS["old"], 40))
        poses = memory(SYMBOLS["previous"], len(positions))
        requested_positions = struct.unpack("<20H", memory(SYMBOLS["next"], 40))
        if "beam_overloads" in SYMBOLS:
            overloads = value("beam_overloads")
        else:
            overloads = 0
        assert positions == requested_positions, (
            name, "deferred bands", overloads, list(memory(SYMBOLS["band_costs"], 8)),
            [(i, a & 255, p) for i, (a, p) in enumerate(zip(positions, poses)) if a],
            [(i, a & 255, p) for i, (a, p) in enumerate(
                zip(requested_positions, memory(SYMBOLS["poses"], len(positions)))) if a])
        requested = memory(SYMBOLS["poses"], len(positions))
        for slot, (addr, pose) in enumerate(zip(positions, poses)):
            if not addr:
                continue
            assert pose == requested[slot], (name, slot, pose, requested[slot], overloads)
            pixels = sprites[pose * 576:(pose + 1) * 576]
            for index, color in enumerate(pixels):
                if color == 16:
                    continue
                y, x = divmod(index, 24)
                offset = addr - 0x8000 + (x // 8) * 256 + 23 - y
                bit = 128 >> (x % 8)
                for plane in (8, 4, 2, 1):
                    expected[offset] = (expected[offset] & ~bit) | (bit if color & plane else 0)
                    offset += 8192
        errors = []
        for column in range(0, 32768, 256):
            # The HUD is rendered separately above the sprite area.
            actual, wanted = screen[column:column + 232], expected[column:column + 232]
            if actual != wanted:
                errors.append((column, [
                    (y, a, b, background[column + y]) for y, (a, b) in
                    enumerate(zip(actual, wanted)) if a != b][:12]))
        assert not errors, (name, errors[:12])

    def capture(name, *, advance_scan=True):
        check_pixels(name)
        if advance_scan:
            run(1)
        raw = request(-3)
        image = Image.frombytes("RGBA", (raw["width"], raw["height"]), raw["pixels"])
        image.resize((256, 256), Image.Resampling.NEAREST).save(BUILD / (name + ".png"))
        colors = {color for _, color in image.getcolors(256)}
        assert len(colors) >= 8

    def strip():
        # Original 24x8 strip directly above the opening position.
        return b"".join(memory(0x8000 + plane * 8192 + col * 256 + 72, 8)
                        for plane in range(4) for col in range(6, 9))

    request(2)
    key(0x70, True)
    key(0x71, True)
    request(5)
    run(220)
    rom = (BUILD / "arcade.rom").read_bytes()
    assert memory(0x100, len(rom)) == rom, "firmware boot failed"
    key(0x70, False)
    key(0x71, False)
    request(6)
    for filled in range(0, 19, 3):
        expected = b"\xff" * filled + bytes(18 - filled)
        for _ in range(250):
            bar = memory(0x877b, 18 * 256)
            if bar[::256] == b"\xff" * 18 and bar[1::256] == expected:
                break
            run(1)
        else:
            raise AssertionError(("missing loading bar step", filled))
    until("ready", 1, 1200)
    capture("start")
    if args.check_beam:
        route = args.check_beam
        control = RIGHT if route == "walk" else SPACE
        held = route != "dense"
        request(51, data=True)
        if held:
            key(control, True)
        else:
            until("lives", 1, 1800)
        first = value("render_id")
        entries = [SYMBOLS["beam_draw_slice"]]
        if route != "dense":
            entries.append(SYMBOLS["beam_draw_group"])
        render_entry = SYMBOLS["render"]
        breakpoints = set()

        def stop_at(*addresses):
            wanted = set(addresses)
            for addr in breakpoints - wanted:
                request(61, addr=addr)
            for addr in wanted - breakpoints:
                request(60, addr=addr, memPages=1, status="ACTIVE", autoDelete=False,
                        operand="A", condition="ANY", value=0, comment="beam timing")
            breakpoints.clear()
            breakpoints.update(wanted)
            request(7)
            cpu = request(11)
            if cpu["pc"] in wanted:
                return cpu
            request(1)
            for _ in range(2000):
                if not request(3)["isRunning"]:
                    cpu = request(11)
                    assert cpu["pc"] in wanted, cpu
                    return cpu
                time.sleep(0.001)
            raise AssertionError(("beam trace timed out", wanted))

        group = None
        checked = 0
        bend_bands = set()
        heights = set()
        for _ in range(400):
            if group is not None:
                cpu = stop_at(group[0])
            elif route == "dense" and not heights:
                cpu = stop_at(*entries)
            else:
                cpu = stop_at(*entries, render_entry)
            if group and cpu["pc"] == group[0]:
                ret, start, raster, lo, hi, scroll, budget = group
                duration = cpu["cc"] - start
                assert duration <= budget * 512, (duration, budget, lo, hi)
                for y in range(lo, hi + 1):
                    line = (40 + ((scroll - y) % 256)) * 192
                    assert (line - raster) % 59904 > duration, (
                        raster, duration, lo, hi, scroll, budget,
                        value("beam_after"), value("beam_deadline"))
                    assert (raster - line) % 59904 >= 192, (raster, lo, hi)
                checked += 1
                group = None
                continue
            if route == "bend" and held and not value("grounded"):
                key(control, False)
                held = False
            if cpu["pc"] == render_entry:
                reached = ({"walk": (value("render_id") - first) % 256 >= 20,
                            "bend": bool(bend_bands), "dense": 4 in heights})[route]
                if reached:
                    break
            else:
                lo = value("beam_low")
                height = value("beam_height")
                assert height in (4, 8, 32) and lo % height == 0
                assert cpu["af"] >> 8 == 1 << (lo // 32)
                heights.add(height)
                if route == "bend" and value("bend"):
                    bend_bands.add(lo // 32)
                raster = request(45)
                group = (request(17, addr=cpu["sp"])["data"], cpu["cc"], raster["frameCc"],
                         lo, lo + height - 1, raster["scrollVert"], value("beam_cost"))
        else:
            raise AssertionError(("beam trace timed out", state()))
        assert checked and not value("beam_overloads"), state()
        if route == "bend":
            assert {1, 2} <= bend_bands, (bend_bands, state())
        check_pixels(f"phase-one {route}")
        print(f"{checked} phase-one {route} transactions stayed outside the active raster "
              f"(band heights: {sorted(heights)}).")
        if held:
            key(control, False)
        return
    if args.bench_render:
        key(RIGHT, True)
        samples = []
        previous = value("render_id")
        for _ in range(24000):
            request(50, haltExit=False, maxFrames=0, maxCycles=600)
            current = value("render_id")
            if current == previous:
                continue
            assert (current - previous) % 256 == 1
            previous = current
            samples.append(request(11)["cc"])
            if len(samples) == 21:
                break
        assert len(samples) == 21 and value("phase") == 1 and value("lives") == 3, state()
        periods = [(end - start) / 3000 for start, end in zip(samples, samples[1:])]
        avg = sum(periods) / len(periods)
        print(f"{BUILD}: {avg:.2f} ms ({min(periods):.2f}–{max(periods):.2f}), "
              f"{1000 / avg:.2f} FPS, 20 intervals")
        if "beam_overloads" in SYMBOLS:
            print(f"Beam overloads: {value('beam_overloads')}")
        return
    flat = strip()
    for name, addr in [("ACTORS", 0x88000), ("MUSIC", 0x78EE0), ("EFFECTS", 0x79600)]:
        blob = (BUILD / (name + ".BIN")).read_bytes()
        assert memory(addr, len(blob)) == blob, name
    room_addr = 0x79600 + (BUILD / "EFFECTS.BIN").stat().st_size
    chunk_lengths = dict(re.findall(r"^(\w+_CHUNK_\d+) = (\d+)$",
                                    (BUILD / "rooms.asm").read_text(), re.M))
    for name in ("FIELD", "BONUS", "GOLD"):
        if name == "GOLD":
            room_addr = 0x68000
        blob = (BUILD / (name + ".BIN")).read_bytes()
        offset = 0
        for chunk in range(1, 17):
            room_addr += 2
            size = int(chunk_lengths[f"{name}_CHUNK_{chunk}"])
            assert memory(room_addr, size) == blob[offset:offset + size], (name, chunk)
            room_addr += size
            offset += size + 2
        assert offset - 2 == len(blob), name

    jump()
    capture("jump", advance_scan=False)
    for _ in range(2500):
        if value("ready") and value("bend") and memory(SYMBOLS["next"], 2) != b"\0\0":
            break
        request(50, haltExit=False, maxFrames=0, maxCycles=600)
    else:
        raise AssertionError(("no rendered bend", state()))
    assert value("height") <= 52, state()
    capture("bend", advance_scan=False)
    assert strip() != flat
    for _ in range(8):
        if value("flipped"):
            break
        frame()
    assert value("flipped") and points() == 10, (points(), state())
    land(32)
    wait_state("bend", 0)
    capture("restored")
    assert strip() == flat
    sweep()
    assert points() >= 2410
    capture("next")
    for phase in (2, 3):
        before = points()
        advance(phase, RIGHT if phase == 2 else None)
        assert points() == before
        sweep()
        assert points() >= before + 2400
    advance(4)
    clock = value("game_updates_required")
    capture("bonus")
    before = points()
    walk(106)
    wait_state("momentum", 0)
    assert 112 <= value("player_x") <= 128, state()
    jump()
    wait_state("power", 0)
    capture("shake")
    assert struct.unpack("<H", memory(SYMBOLS["old"] + 2, 2))[0] == 0x8F48
    land(32)
    until("power", 1, 155)
    assert value("v6_scr_offset_y") == 255
    now = value("game_updates_required")
    elapsed = (now - clock) & 255
    clock = now
    jump()
    wait_state("power", 0)
    land(32)
    walk(184)
    assert value("remaining") == 6 and points() == before + 1600
    for i in range(8):
        frame()
        check_pixels(f"spinning coins {i}")
    # The stack blitter masks IRQs briefly. Count serviced ticks, not scans.
    now = value("game_updates_required")
    elapsed += (now - clock) & 255
    clock = now
    while elapsed < 990:
        run(max(2, min(200, 990 - elapsed)))
        now = value("game_updates_required")
        delta = (now - clock) & 255
        assert delta, "IRQ clock stalled"
        elapsed += delta
        clock = now
    assert value("seconds") == 1 and value("remaining") == 6
    until("remaining", 0, 20)
    assert not value("seconds") and value("lives") == 3
    advance(5)
    capture("crab")
    frame()
    jump()
    land(32)
    assert value("angry") and not value("flipped")
    wait_state("bounce", 0)
    jump()
    land(32)
    assert value("flipped") and points() == before + 1620
    sweep()
    advance(6)
    sweep()
    capture("clear")
    advance(1)
    assert points() == 0 and value("lives") == 3
    # With no keys held, enemies descend, use the pipes and reach the player.
    for lives in (2, 1, 0):
        until("lives", lives, 1800)
    capture("lost")
    advance(1)
    assert value("lives") == value("remaining") == 3

    hero = 13

    def rendered_hero():
        address, = struct.unpack("<H", memory(SYMBOLS["old"] + 2 * hero, 2))
        shift = (memory(SYMBOLS["previous"] + hero, 1)[0] & 3) * 2
        return ((address >> 8) - 128) * 8 + shift, shift

    # A three-IRQ pulse at rest moves two pixels after the skid. Holding
    # Right continuously can legitimately skip a preshift at presentation.
    shifts = set()
    for _ in range(4):
        target = value("player_x") + 2
        clock = value("game_updates_required")
        key(RIGHT, True)
        for _ in range(400):
            if (value("game_updates_required") - clock) % 256 >= 3:
                break
            request(50, haltExit=False, maxFrames=0, maxCycles=600)
        else:
            raise AssertionError(("no preshift input ticks", state()))
        key(RIGHT, False)
        until("player_x", target, 20)
        until("momentum", 0, 20)
        for _ in range(20):
            if value("ready") and rendered_hero()[0] == target:
                break
            run(1)
        else:
            raise AssertionError(("preshift never presented", target, state()))
        check_pixels("preshift pulse")
        x, shift = rendered_hero()
        assert x == target, (x, target, state())
        shifts.add(shift)
    assert shifts == {0, 2, 4, 6}, shifts

    # Sample at render entry: physics can advance again just after the blit.
    key(RIGHT, True)
    start = value("motion")
    tick = value("tick")
    clock = value("game_updates_required")
    for _ in range(20):
        previous = value("render_id")
        for _ in range(500):
            request(50, haltExit=False, maxFrames=0, maxCycles=1000)
            if value("render_id") != previous:
                break
        else:
            raise AssertionError(("render stalled", state()))
        x = value("player_x")
        steps = (value("motion") - start) & 255
        assert ((value("tick") - tick) & 255) == (steps + (start & 1)) // 2
        check_pixels("walking")
        assert x == rendered_hero()[0], state()
    key(RIGHT, False)
    elapsed = (value("game_updates_required") - clock) & 255
    assert steps >= 20 and abs(steps - elapsed) <= 8 and elapsed < 80, (steps, elapsed)
    wait_state("skid", 1)
    capture("skid")
    wait_state("momentum", 0)
    assert x < value("player_x") <= x + 14, state()

    until("v6_gc_buffer_idx", 48, 550)
    assert value("setting_music")
    source = (BUILD / "MUSIC.raw").read_bytes()
    for reg in range(14):
        recent = memory(0x78000 + reg * 256 + 16, 32)
        start = reg * 512 + 16
        assert recent == source[start:start + 32], f"AY register {reg}"


with socket.socket() as reservation:
    reservation.bind(("127.0.0.1", 0))
    port = reservation.getsockname()[1]
with subprocess.Popen([
    TOOLS / "v6emul/v6emul.exe", "--serve", "--tcp-port", str(port),
    "--boot-rom", TOOLS / "devector/boot/boots.bin",
    "--fdd", BUILD / "arcade.fdd", "--frame-mode", "borderless"
]) as emulator:
    try:
        for attempt in range(50):
            try:
                connection = socket.create_connection(("127.0.0.1", port), timeout=20)
                break
            except ConnectionRefusedError:
                if emulator.poll() is not None or attempt == 49:
                    raise
                time.sleep(0.05)
        with connection, connection.makefile("rb") as stream:
            check(connection, stream)
    finally:
        emulator.terminate()
if not (args.bench_render or args.check_beam):
    print("Boot, blits, speed, bends, score, coins, POW, six phases, loss, replay and AY passed.")
