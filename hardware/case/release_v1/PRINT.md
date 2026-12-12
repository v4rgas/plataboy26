# Plataboy 26 case: print and assembly

## For the printer (Bambu Lab P1S)

**File:** `plataboy26_case_plate.3mf`, one plate with all 12 parts, already oriented and spaced.

1. Open it in Bambu Studio. If it asks, load the geometry only. Don't rotate, scale or rearrange the parts: each one is oriented on purpose.
2. Printer P1S, 0.4 mm nozzle, **PLA** (any colour; avoid mixing in PETG).
3. Profile **0.20 mm Standard**. The design is built on 0.2 mm layers, so don't change the layer height.
4. **Supports: off.** Nothing needs them.
5. **Brim: auto.** The small buttons and the slider get a brim; remove it with a fingernail.
6. Walls, infill and elephant-foot compensation: leave the defaults.
7. Textured PEI plate. The back of the case, with the penguin, is printed against the bed and takes its texture.

The plate includes 3 D-pads, a spare A, a spare B and a spare slider. They are intentional: please print everything.

## Display stand (`10_stand.stl`)

One extra part on the same plate: a stand that holds the console screen up at about 60 degrees, with or without the case. Print it like the rest: base on the bed, supports off, default settings.

- **With the case:** stand the console on the ledge, back against the rest.
- **Bare board:** push the bottom edge of the board into the narrow slot in the ledge. It leans back a few degrees more.
- **Spare coin cell:** press a CR2032 into the round pocket at the back. To take it out, put a fingernail in the notch and lift.
- **Underneath:** a QR code for https://santiaguito.cl/ and the text "santiaguito.cl". The plastic is all one colour, so the QR shows only as shadows: light it from a low angle (a phone torch held flat to the side) to scan it.

## For the person assembling it

Parts:
- **front:** the face
- **tray:** the back
- **door:** the coin cell door
- **D-pad ×3:** the variants have 1, 2 or 3 dots underneath
- **A, B, slider:** the A and B button caps and the power slider, plus spares

1. Lay the **front** face down on the table.
2. Drop the **slider** in from inside, knob first, through the slot next to the screen.
3. Put the **D-pad with 1 dot** and the **A and B caps** into their holes from inside. The letters face out.
4. Lower the **board** face down into the front. The power-switch lever goes into the fork of the slider: move the slider to the same end as the lever first.
5. Press the **tray** on until it clicks all the way round. To open it, put a fingernail in the notch at the top or the bottom edge and pry.
6. Put the CR2032 in the holder. Set the **door** in with its tabs in the notches. Turn it 25° with a coin until it clicks.

**D-pad variants:**
- If pressing the centre of the D-pad fires a direction, use the one with **2 dots**.
- If the D-pad feels dead or hard to press, use the one with **3 dots**.

**Leaving a game:** a rocking D-pad can't press UP and DOWN together, so use the power switch to go back to the menu.

## What simulation cannot guarantee

Everything was checked in CAD: 90 automatic checks and 5 independent review rounds. These depend on the real parts and the real printer:

- the travel of the power switch lever (the slot allows 1.1–2.0 mm);
- the real height of the hand-soldered OLED: if it sits more than 1.2 mm above the model, it touches the window frame;
- the actuation height of the tact switches, which is why there are 3 D-pad variants;
- a board 1.76 mm thick (the maximum tolerance) leaves a 0.16 mm line at the seam;
- the D-pad and the caps can rattle slightly;
- coins thicker than about 1.9 mm don't fit the door slot (use a flat screwdriver instead);
- opening and closing the snap many times wears it.
