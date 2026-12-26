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
        until("ready", 0)
        until("ready", 1)

    def walk(x):
        right = x > value("player_x")
        direction = RIGHT if right else LEFT
        key(direction, True)
        for _ in range(40):
            if not value("remaining") or not value("lives"):
                break
            if (value("player_x") >= x if right else value("player_x") <= x):
                break
            frame()
        else:
            raise AssertionError((x, state()))
        key(direction, False)

    def jump(code=SPACE):
        key(code, True)
        frame()
        key(code, False)
        assert not value("grounded"), state()

    def land(y):
        until("grounded", 1)
        until("ready", 1)
        assert value("height") == y, state()

    def points():
        return int("".join(map(str, memory(SYMBOLS["score"], 6))))

    def advance(phase):
        assert not value("remaining") or not value("lives"), state()
        until("ready", 1)
        key(SPACE, True)
        until("ready", 0)
        until("phase", phase)
        key(SPACE, False)
        until("ready", 1)
        assert value("power") and value("height") == 32

    def sweep():
        x = value("player_x")
        clock = value("game_updates_required")
        walk(112)
        elapsed = (value("game_updates_required") - clock) % 256
        # 4 pixels per two 50 Hz interrupts, within one render of latency.
        assert abs(value("player_x") - x - 2 * elapsed) <= 16, (elapsed, state())
        jump(UP)
        until("power", 0)
        until("ready", 1)
        assert all(memory(SYMBOLS["flipped"], 3)), state()
        walk(40)
        land(80)
        if value("phase") == 1:
            assert value("remaining") == 2 and points() == 810, state()
        if value("phase") in (3, 5):
            key(LEFT, True)
            until("remaining", 1)
            key(LEFT, False)
            until("ready", 1)
            if value("phase") == 3:
                walk(204)
        elif value("phase") != 1:
            walk(12)
            walk(36)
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
        walk(168)
        walk(124)
        jump()
        walk(184)
        if value("remaining"):
            key(RIGHT, True)
            until("remaining", 0)
            key(RIGHT, False)
            until("ready", 1)
        assert value("lives") == 3, state()

    def capture(name):
        until("ready", 1)
        field = ("FIELD", "BONUS", "GOLD")[value("room")]
        assert memory(0x58000, 32768) == (BUILD / (field + ".raw")).read_bytes()
        assert memory(0x68000, 32768) == memory(0x8000, 32768), "incomplete blit"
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
    until("ready", 1, 1200)
    capture("start")
    flat = strip()
    for name, addr in [("ACTORS", 0x88000), ("EXTRA", 0x7A000), ("MUSIC", 0x78EE0)]:
        blob = (BUILD / (name + ".BIN")).read_bytes()
        assert memory(addr, len(blob)) == blob, name

    jump()
    until("bend", 3)
    until("ready", 1)
    assert value("flipped") and points() == 10 and value("height") <= 52
    frame()
    assert value("bend") == 2
    capture("bend")
    assert strip() != flat
    land(32)
    until("bend", 0)
    until("ready", 1)
    assert strip() == flat
    sweep()
    assert points() >= 2410
    capture("next")
    for phase in (2, 3):
        before = points()
        advance(phase)
        assert points() == before
        sweep()
        assert points() >= before + 2400
    advance(4)
    capture("bonus")
    before = points()
    walk(184)
    assert value("remaining") == 6 and points() == before + 1600
    run(900)
    assert value("seconds") == 1 and value("remaining") == 6
    until("remaining", 0, 50)
    assert not value("seconds") and value("lives") == 3
    advance(5)
    capture("crab")
    frame()
    jump()
    land(32)
    assert value("angry") and not value("flipped")
    jump()
    land(32)
    assert value("flipped") and points() == before + 1620
    # Let the other crabs finish dropping onto the lower platforms.
    for _ in range(3):
        frame()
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
