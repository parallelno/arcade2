"""Boot the actual floppy; interact only through v6emul's keyboard."""
import re
import socket
import struct
import subprocess
import time
from pathlib import Path

import msgpack
from PIL import Image

BUILD = Path("build")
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
            s: list(memory(SYMBOLS[s], 3)) for s in ("enemy_x", "enemy_y", "flipped", "gone")}

    def frame():
        # A render can finish and the next update start within one video scan.
        previous = value("render_id")
        for _ in range(20):
            run(1)
            if value("render_id") != previous:
                return
        raise AssertionError(("render stalled", state()))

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
            frame()
            peak = max(peak, value("height"))
        else:
            raise AssertionError((x, state()))
        key(direction, False)
        return peak

    def jump(code=SPACE):
        key(code, True)
        # A redraw can already be in flight when the key goes down.
        for _ in range(5):
            frame()
            if not value("grounded"):
                break
        key(code, False)
        assert not value("grounded"), state()

    def land(y):
        wait_state("grounded", 1)
        assert value("height") == y, state()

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
        walk(112)
        elapsed = (value("game_updates_required") - clock) % 256
        # Two pixels per serviced interrupt, allowing for render latency.
        assert abs(value("player_x") - x - 2 * elapsed) <= 16, (elapsed, state())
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
        peak = walk(40)
        assert 95 <= peak <= 96, (peak, state())
        land(80)
        if value("phase") == 1:
            assert value("remaining") == 2 and points() == 810, state()
            wait_state("momentum", 0)
            for _ in range(25):
                frame()
                if 5 <= value("splash") <= 8:
                    break
            assert 5 <= value("splash") <= 8 and not value("enemy_y")
            capture("splash")
            assert memory(SYMBOLS["old"] + 4, 1)[0] == 16
            # Let the coin roll ahead of the second shell on the middle tier.
            until("coin_x", 116)
        if value("phase") in (3, 5):
            key(LEFT, True)
            wait_state("remaining", 1)
            key(LEFT, False)
            if value("phase") == 3:
                walk(204)
        elif value("phase") != 1:
            # Leave room for the skid before reversing at the left screen edge.
            walk(24)
            wait_state("momentum", 0)
            walk(34)
            wait_state("momentum", 0)
        jump()
        if value("phase") == 5:
            walk(104)
            assert not value("remaining"), state()
            return
        if value("phase") == 3:
            walk(144)
        else:
            walk(88)
        land(128)
        if value("phase") == 1:
            key(RIGHT, True)
            until("coin_y", 0, 55)
            assert not value("coin_y") and points() == 2410, state()
            assert value("player_x") + 14 < value("coin_x"), state()
        walk(168)
        walk(130)
        wait_state("momentum", 0)
        jump()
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
        screen = memory(0x8000, 32768)
        assert memory(0x68000, 32768) == screen, ("incomplete blit", name, state())
        # Recompose from uncompressed pixels, independent of masks and dirty regions.
        sprites = (BUILD / "ACTORS.raw").read_bytes()
        positions = struct.unpack("<20H", memory(SYMBOLS["old"], 40))
        poses = memory(SYMBOLS["previous"], len(positions))
        assert positions == struct.unpack("<20H", memory(SYMBOLS["next"], 40)), name
        requested = memory(SYMBOLS["poses"], len(positions))
        for slot, (addr, pose) in enumerate(zip(positions, poses)):
            if not addr:
                continue
            assert pose == requested[slot], (name, slot, pose, requested[slot])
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
        for column in range(0, 32768, 256):
            # The HUD is rendered separately above the sprite area.
            assert screen[column:column + 232] == expected[column:column + 232], (name, column)

    def capture(name):
        check_pixels(name)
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
    flat = strip()
    for name, addr in [("ACTORS", 0x88000), ("MUSIC", 0x78EE0), ("EFFECTS", 0x79600)]:
        blob = (BUILD / (name + ".BIN")).read_bytes()
        assert memory(addr, len(blob)) == blob, name
    room_addr = 0x79600 + (BUILD / "EFFECTS.BIN").stat().st_size
    first_lengths = dict(re.findall(r"^(\w+)_FIRST_LEN = (\d+)$",
                                    (BUILD / "rooms.asm").read_text(), re.M))
    for name in ("FIELD", "BONUS", "GOLD"):
        room_addr += 2  # Initial reserved word is outside the file.
        blob = (BUILD / (name + ".BIN")).read_bytes()
        loaded = memory(room_addr, len(blob))
        split = int(first_lengths[name])
        assert loaded[:split] == blob[:split], (name, "first chunk")
        assert loaded[split + 2:] == blob[split + 2:], (name, "second chunk")
        room_addr += len(blob)

    jump()
    capture("jump")
    wait_state("bend", 3)
    assert value("flipped") and points() == 10 and value("height") <= 52
    wait_state("bend", 2)
    capture("bend")
    assert strip() != flat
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
    walk(112)
    wait_state("momentum", 0)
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
        run(min(200, 990 - elapsed))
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

    # Sample at render entry: physics can advance again just after the blit.
    key(RIGHT, True)
    shifts = set()
    hero = 13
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
        address, = struct.unpack("<H", memory(SYMBOLS["old"] + 2 * hero, 2))
        shift = (memory(SYMBOLS["previous"] + hero, 1)[0] & 3) * 2
        assert x == ((address >> 8) - 128) * 8 + shift, state()
        shifts.add(shift)
    key(RIGHT, False)
    assert shifts == {0, 2, 4, 6}, shifts
    elapsed = (value("game_updates_required") - clock) & 255
    assert steps >= 20 and abs(steps - elapsed) <= 4 and elapsed < 40, (steps, elapsed)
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
print("Boot, blits, speed, bends, score, coins, POW, six phases, loss, replay and AY passed.")
