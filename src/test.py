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
        raise AssertionError((name, target, {s: value(s) for s in (
            "ready", "height", "player_x", "grounded", "power", "remaining",
            "lives", "enemy_x", "flipped", "v6_action_code")}))

    def walk(x):
        direction = RIGHT if x > value("player_x") else LEFT
        key(direction, True)
        until("player_x", x)
        key(direction, False)
        until("ready", 1)

    def jump(code=SPACE):
        key(code, True)
        until("grounded", 0)
        key(code, False)

    def capture(name):
        until("ready", 1)
        assert memory(0x58000, 32768) == (BUILD / "FIELD.raw").read_bytes()
        assert memory(0x68000, 32768) == memory(0x8000, 32768), "incomplete blit"
        raw = request(-3)
        image = Image.frombytes("RGBA", (raw["width"], raw["height"]), raw["pixels"])
        image.resize((256, 256), Image.Resampling.NEAREST).save(BUILD / (name + ".png"))
        colors = {color for _, color in image.getcolors(256)}
        assert len(colors) >= 11
        shell_green = (0, 128, 0, 255)
        assert (shell_green in colors) == bool(value("remaining"))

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
    for name, addr in [("ACTORS", 0x88000), ("MUSIC", 0x78EE0)]:
        blob = (BUILD / (name + ".BIN")).read_bytes()
        assert memory(addr, len(blob)) == blob, name

    jump()
    until("remaining", 2)
    assert value("height") == 80 and value("lives") == 3
    walk(120)
    until("height", 32)
    jump(UP)
    until("power", 0)
    until("ready", 1)
    assert all(memory(SYMBOLS["flipped"] + 1, 2))
    walk(80)
    until("grounded", 1)
    assert value("height") == 80
    jump()
    until("height", 128)
    until("grounded", 1)
    walk(168)
    assert value("remaining") == 1
    jump()
    until("grounded", 1)
    if value("remaining"):
        key(RIGHT, True)
        until("remaining", 0)
        key(RIGHT, False)
    capture("clear")
    assert value("lives") == 3
    key(SPACE, True)
    until("remaining", 3)
    key(SPACE, False)
    until("ready", 1)
    assert (value("player_x"), value("height"), value("power")) == (48, 32, 1)
    # Jump away from the patrol, then walk into it without bumping it.
    for lives in (2, 1, 0):
        walk(0)
        jump()
        until("grounded", 1)
        assert value("height") == 80
        key(RIGHT, True)
        until("lives", lives)
        key(RIGHT, False)
        until("ready", 1)
    capture("lost")
    assert value("remaining") == 3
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
print("Firmware boot, RAM banks, blits, patrols, POW, clear, replay, loss and AY passed.")
