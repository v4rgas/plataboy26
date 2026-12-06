# Glacier card: the game's own title screen (the reclining BipBop penguin and the GLACIER
# lettering), captured from the simulator, without the help lines (A JUMP B DASH, PRESS A)
# and the drifting snow (single pixels).
# Source: games/glacier/bin/glacier.bin (make -C games/glacier), run in sim/chsim.
import os, subprocess, tempfile
from PIL import Image
from common import *

ROOT = os.path.join(HERE, "..", "..")
pgm = os.path.join(tempfile.mkdtemp(), "title.pgm")
subprocess.run([os.path.join(ROOT, "sim", "chsim"), os.path.join(ROOT, "games/glacier/bin/glacier.bin"),
                "-t", "1000", "-q", "-s", "999:" + pgm], check=True)
src = Image.open(pgm).convert("L").resize((128, 64), Image.NEAREST)
lit = lambda x, y: 0 <= x < 128 and 0 <= y < 64 and src.getpixel((x, y)) > 64
scr = Image.new("1", (128, 64))
for y in range(64):
    for x in range(128):
        if y >= 48 and (x < 25 or x >= 99): continue  # controls
        if not lit(x, y): continue
        if not any(lit(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy):
            continue                                     # a snowflake
        scr.putpixel((x, y), 1)
os.makedirs(os.path.join(HERE, "preview"), exist_ok=True)
save_card(scr, "glacier")
