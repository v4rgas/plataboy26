#!/bin/sh
# Fits the power model's two OLED constants (sim/core/emu.c: emu_oled_base_ma, emu_oled_px_ma)
# to two bench measurements at contrast 127 and 3.3 V:
#   A: the menu (web/roms/plataboy26.bin) idle on a card, MENU_MA (default 17) with
#      MENU_LIT % of the pixels lit (default 16: the provider's measurement)
#   B: Tiny Pacman's title screen (inverted maze, ~77 % lit), PAC_MA (default 33)
# The rest of the model (MCU, ADC, I2C) comes from datasheets; this script subtracts it, as
# the simulator computes it for each case, and solves the two equations
#   I = other + base + px x lit
# Usage: sh tools/power_calibrate.sh   [MENU_MA=.. MENU_LIT=.. PAC_MA=.. as environment]
cd "$(dirname "$0")/.." || exit 1
[ -x chsim ] || make -s chsim || exit 1
MENU_MA=${MENU_MA:-17}; MENU_LIT=${MENU_LIT:-16}; PAC_MA=${PAC_MA:-33}
# power-csv: total, 9 parts (run sleep standby adc oled_base oled_px i2c eeprom buzzer), ...
# other = total - oled base - oled pixels; lit fraction = field 15 (lit_s / T)
a=$(./chsim web/roms/plataboy26.bin -e web/roms/plataboy26.eeprom -q -t 12000 -M 9000 -m | grep '^power-csv')
b=$(./chsim web/roms/tiny_pacman.bin -q -t 900 -M 300 -m | grep '^power-csv')
echo "$a" "$b" | awk -v ma="$MENU_MA" -v ml="$MENU_LIT" -v pa="$PAC_MA" '{
  oa = $2 - $7 - $8;  ob = $18 - $23 - $24;  lb = $31
  la = ml / 100
  px = ((pa - ob) - (ma - oa)) / (lb - la)
  base = (ma - oa) - px * la
  printf "menu: other %.2f mA, lit %.1f %%   pacman title: other %.2f mA, lit %.1f %%\n", oa, la * 100, ob, lb * 100
  printf "emu_oled_base_ma = %.2f;\nemu_oled_px_ma   = %.2f;\n", base, px
}'
