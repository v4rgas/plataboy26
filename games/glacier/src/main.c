// ===================================================================================
// Glacier - a precision platformer for the Plataboy 26 (CH32V003 Mini Game Console)
// ===================================================================================
//
// Climb nine small rooms as the BipBop penguin. Run, jump, slide down and jump off walls,
// and dash in eight directions. One dash per jump: landing, a crystal or a spring gives
// it back. A solid penguin has its dash; a dithered one has used it.
//
//   Left / Right   run              A   jump (hold for higher, tap for shorter)
//   Up / Down      dash direction   B   dash
//   UP + DOWN held 2 s: back to the menu (games/common/sysx.c)
//
// Movement: grace frames after leaving a ledge, a jump buffer, wall slide and wall jump, a
// dash with a short freeze and screen shake. Positions in pixels plus a 1/256 remainder,
// speeds in 1/256 px per frame, 30 frames per second.

#include "driver.h"
#include "sysx.h"
#include "gfx.h"
#include "title_penguin.h"

#define FRAME_TIME  (33 * DLY_MS_TIME)

// ---- input --------------------------------------------------------------------------
#define B_L 1
#define B_R 2
#define B_U 4
#define B_D 8
#define B_A 16
#define B_B 32
static const uint8_t PAD[11] = {0, B_R, B_U, B_U|B_R, B_D, B_D|B_R, B_U|B_D, B_L, B_U|B_L, B_D|B_L, 0};
static uint8_t btn, pbtn;
static void input(void) {
  pbtn = btn;
  uint8_t b = PAD[SYS_poll(ADC_read())];
  if(JOY_act_pressed()) b |= B_A;
  else if(JOY_b_pressed()) b |= B_B;
  btn = b;
}
#define HELD(m)    (btn & (m))
#define PRESSED(m) ((btn & (m)) && !(pbtn & (m)))

// ---- frame buffer -------------------------------------------------------------------
static uint8_t fb[128 * 8];
static uint8_t oled_off;

static void fb_clear(void) { for(uint16_t i = 0; i < sizeof(fb); i++) fb[i] = 0; }

static void pixel(int16_t x, int16_t y) {
  if(x < 0 || x > 127 || y < 0 || y > 63) return;
  fb[((y >> 3) << 7) + x] |= 1 << (y & 7);
}

static void rect(int16_t x, int16_t y, int16_t w, int16_t h, uint8_t on) {
  for(int16_t j = y; j < y + h; j++) {
    if(j < 0 || j > 63) continue;
    for(int16_t i = x; i < x + w; i++) {
      if(i < 0 || i > 127) continue;
      uint8_t *p = &fb[((j >> 3) << 7) + i], m = 1 << (j & 7);
      if(on) *p |= m; else *p &= ~m;
    }
  }
}

// w columns of 8 px at any (x, y); flip mirrors, dither keeps every other pixel
static void blit(int16_t x, int16_t y, const uint8_t *s, uint8_t w, uint8_t flip, uint8_t dither) {
  int16_t p = y >> 3; uint8_t sh = y & 7;
  for(uint8_t i = 0; i < w; i++) {
    int16_t cx = x + (flip ? w - 1 - i : i);
    if(cx < 0 || cx > 127) continue;
    uint8_t b = s[i];
    if(dither) b &= ((cx + y) & 1) ? 0xAA : 0x55;
    if(!b) continue;
    if(p >= 0 && p < 8) fb[(p << 7) + cx] |= b << sh;
    if(sh && p + 1 >= 0 && p + 1 < 8) fb[((p + 1) << 7) + cx] |= b >> (8 - sh);
  }
}

static void text(int16_t x, int16_t y, const char *s) {
  for(; *s; s++, x += 4) {
    uint8_t c = *s;
    if(c >= 'a' && c <= 'z') c -= 32;
    if(c < 32 || c > 90) c = 32;
    blit(x, y, FONT[c - 32], 3, 0, 0);
  }
}

static void text_big(int16_t x, int16_t y, const char *s, uint8_t k, uint8_t outline) {
  for(; *s; s++, x += 4 * k) {
    const uint8_t *g = FONT[*s - 32];
    for(uint8_t i = 0; i < 3; i++)
      for(uint8_t j = 0; j < 5; j++)
        if(g[i] & (1 << j)) rect(x + i * k - outline, y + j * k - outline,
                                 k + 2 * outline, k + 2 * outline, !outline);
  }
}

// "mm:ss" or a number, right into buf
// writes before end (the caller puts the terminator), so calls chain right to left
static char *fmt_num(char *end, uint16_t n, uint8_t digits) {
  do { *--end = '0' + n % 10; n /= 10; } while(--digits || n);
  return end;
}

static void oled_offset(uint8_t v) {
  if(v == oled_off) return;
  oled_off = v;
  OLED_command_start(); I2C_write(OLED_OFFSET); I2C_write(v); I2C_stop();
}

static void fb_show(int8_t sx) {
  OLED_setpos(0, 0);
  OLED_data_start();
  if(!sx) { SYS_i2c_dma(fb, sizeof fb); I2C_stop(); return; }   // by DMA, the core asleep
  for(uint8_t p = 0; p < 8; p++)
    for(int16_t c = 0; c < 128; c++) {
      int16_t s = c - sx;
      I2C_write((s >= 0 && s < 128) ? fb[(p << 7) + s] : 0);
    }
  I2C_stop();
}

// ---- sound (JOY_sound busy-waits: keep every effect a few ms long) -------------------
static void sfx_jump(void)   { JOY_sound(200, 14); }
static void sfx_wall(void)   { JOY_sound(215, 18); }
static void sfx_dash(void)   { JOY_sound(120, 12); JOY_sound(170, 14); }
static void sfx_nodash(void) { JOY_sound(40, 6); }
static void sfx_refill(void) { JOY_sound(225, 20); JOY_sound(240, 24); }
static void sfx_spring(void) { JOY_sound(150, 14); JOY_sound(210, 20); }
static void sfx_crumble(void){ JOY_sound(30, 6); }
static void sfx_death(void)  { JOY_sound(90, 20); JOY_sound(50, 24); }

// ---- rooms --------------------------------------------------------------------------
// 16 x 8 tiles of 8 px.  # rock   ^ v > < spikes (pointing up, down, right, left)
// P start   o crystal (dash refill)   s spring   c crumbling block   F summit flag
// Leaving through the right edge or the top goes to the next room; falling off dies.
#define NROOMS 9
static const char ROOMS[NROOMS][8][17] = {
  { "################",
    "#...............",
    "#...............",
    "#...............",
    "#.........######",
    "#......##.######",
    "#P..##.##.######",
    "################" },
  { "################",
    "#...............",
    "#...............",
    "#P..............",
    "######....######",
    "######....######",
    "######^^^^######",
    "################" },
  { "#########..#####",
    "#########..#####",
    "#########..#####",
    "#########..#####",
    "#.............##",
    "#.............##",
    "#P.......##...##",
    "################" },
  { "################",
    "#...............",
    "#...............",
    "#P.....o........",
    "####............",
    "####.........###",
    "####^^^^^^^^^###",
    "################" },
  { "################",
    "#...............",
    "#...............",
    "#...............",
    "#...............",
    "#.......########",
    "#P...s..########",
    "################" },
  { "################",
    "#...............",
    "#...............",
    "#...............",
    "#...............",
    "#...............",
    "#P.cc..cc..cc..c",
    "####............" },
  { "################",
    "#....vvvvvvvvvv.",
    "#...............",
    "#P...o....o.....",
    "####...........#",
    "####...........#",
    "####^^^^^^^^^^^#",
    "################" },
  { "#######...######",
    "#######...######",
    "#######>..######",
    "#######>..######",
    "#..........#####",
    "#..........#####",
    "#P.......s.#####",
    "################" },
  { "################",
    "#..............#",
    "#..........F...#",
    "#.........####.#",
    "#..............#",
    "#.....cc.......#",
    "#P..##^^^^^^^^.#",
    "################" },
};
typedef struct { uint8_t x, y; const char *s; } Hint;
static const Hint HINTS[NROOMS] = {
  {12, 10, "A: JUMP"}, {12, 10, "B + ARROWS: DASH"}, {12, 35, "JUMP OFF WALLS"},
  {12, 10, "CRYSTALS REFILL DASH"}, {12, 10, "SPRINGS"}, {12, 10, "IT CRUMBLES!"},
  {0, 0, 0}, {0, 0, 0}, {0, 0, 0},
};

static uint8_t tmap[8][16];
static uint8_t room;

static uint8_t tile(int16_t tx, int16_t ty) {
  if(tx < 0) return '#';
  if(tx > 15 || ty < 0 || ty > 7) return '.';
  return tmap[ty][tx];
}
static uint8_t solid_c(uint8_t c) { return c == '#' || c == 'c' || c == 'k'; }
static uint8_t solid(int16_t x, int16_t y, int16_t w, int16_t h) {
  for(int16_t ty = y >> 3; ty <= (y + h - 1) >> 3; ty++)
    for(int16_t tx = x >> 3; tx <= (x + w - 1) >> 3; tx++)
      if(solid_c(tile(tx, ty))) return 1;
  return 0;
}

// timers of the tiles that change: crumbling (k -> C -> c), crystal (O -> o), spring (S -> s)
typedef struct { uint8_t tx, ty, t; } Timer;
#define NTIMERS 16
static Timer tm[NTIMERS];
static void timer_add(uint8_t tx, uint8_t ty, uint8_t t) {
  for(uint8_t i = 0; i < NTIMERS; i++) if(!tm[i].t) { tm[i].tx = tx; tm[i].ty = ty; tm[i].t = t; return; }
}

// ---- particles ----------------------------------------------------------------------
typedef struct { int16_t x, y; int8_t vx, vy; uint8_t life, big; } Part;   // x, y in 1/4 px
#define NPARTS 16
static Part pt[NPARTS];
static uint8_t pnext;
static void puff(int16_t x, int16_t y, int8_t vx, int8_t vy, uint8_t life, uint8_t big) {
  Part *p = &pt[pnext]; pnext = (pnext + 1) & (NPARTS - 1);
  p->x = x << 2; p->y = y << 2; p->vx = vx; p->vy = vy; p->life = life; p->big = big;
}
static void dust(int16_t x, int16_t y) {
  puff(x - 1, y, -2 - (JOY_random() & 1), -1, 8, 0);
  puff(x + 1, y, 2 + (JOY_random() & 1), -1, 8, 0);
}

typedef struct { uint8_t x, y, spd; } Flake;     // x in 1/4 px
#define NFLAKES 10
static Flake flakes[NFLAKES];

// ---- player -------------------------------------------------------------------------
#define HX 1
#define HY 2
#define HW 6
#define HH 6
#define PS(ox, oy) solid(px + HX + (ox), py + HY + (oy), HW, HH)

#define MAXRUN   256
#define ACC_GND  154
#define ACC_AIR  102
#define DECCEL    38
#define GRAVITY   54
#define MAXFALL  512
#define SLIDE    102
#define JUMP_V   512
#define DASH_V  1280
#define DASH_D   905      // DASH_V / sqrt(2)
#define SPRING_V 768

static int16_t px, py, rx, ry, vx, vy, dtx, dty, dax, day;
static uint8_t grace, jbuf, djump, dash_t, jcut, facing, was_ground, squash, anim, spr;
static uint8_t alive, restart_t, freeze, shake, banner, done;
static uint16_t deaths;
static uint32_t frames;

static int16_t appr(int16_t v, int16_t target, int16_t amount) {
  return v > target ? (v - amount > target ? v - amount : target)
                    : (v + amount < target ? v + amount : target);
}

static void load_room(uint8_t r) {
  room = r;
  for(uint8_t y = 0; y < 8; y++)
    for(uint8_t x = 0; x < 16; x++) {
      uint8_t c = ROOMS[r][y][x];
      if(c == 'P') { px = x * 8; py = y * 8; c = '.'; }
      tmap[y][x] = c;
    }
  for(uint8_t i = 0; i < NTIMERS; i++) tm[i].t = 0;
  for(uint8_t i = 0; i < NPARTS; i++) pt[i].life = 0;
  rx = ry = vx = vy = 0;
  grace = jbuf = dash_t = jcut = facing = squash = 0;
  djump = 1; was_ground = 1; alive = 1; restart_t = 0; freeze = 0;
  banner = 45;
  squash = 4;
  puff(px + 4, py + 4, 0, -2, 10, 1);
}

static void kill(void) {
  alive = 0; deaths++; shake = 8; restart_t = 18; dash_t = 0;
  static const int8_t DX[8] = {12, 8, 0, -8, -12, -8, 0, 8}, DY[8] = {0, 8, 12, 8, 0, -8, -12, -8};
  for(uint8_t i = 0; i < 8; i++) puff(px + 4, py + 4, DX[i], DY[i], 10, 1);
  sfx_death();
}

static void move(void) {
  int16_t a;
  rx += vx; a = (rx + 128) >> 8; rx -= a * 256;
  while(a) { int8_t s = a > 0 ? 1 : -1; if(PS(s, 0)) { vx = 0; rx = 0; break; } px += s; a -= s; }
  ry += vy; a = (ry + 128) >> 8; ry -= a * 256;
  while(a) { int8_t s = a > 0 ? 1 : -1; if(PS(0, s)) { vy = 0; ry = 0; break; } py += s; a -= s; }
}

static uint8_t spiked(void) {
  int16_t x = px + HX, y = py + HY;
  for(int16_t ty = y >> 3; ty <= (y + HH - 1) >> 3; ty++)
    for(int16_t tx = x >> 3; tx <= (x + HW - 1) >> 3; tx++) {
      int16_t X = tx * 8, Y = ty * 8;
      switch(tile(tx, ty)) {
        case '^': if(vy >= 0 && y + HH > Y + 5) return 1; break;
        case 'v': if(vy <= 0 && y < Y + 3) return 1; break;
        case '>': if(vx <= 0 && x < X + 3) return 1; break;
        case '<': if(vx >= 0 && x + HW > X + 5) return 1; break;
      }
    }
  return 0;
}

// crystals, springs, flag (inside the hitbox) and crumbling blocks (touched from above or the sides)
static void touch(void) {
  int16_t x = px + HX, y = py + HY;
  for(int16_t ty = y >> 3; ty <= (y + HH) >> 3; ty++)
    for(int16_t tx = (x - 1) >> 3; tx <= (x + HW) >> 3; tx++) {
      if(tx < 0 || tx > 15 || ty < 0 || ty > 7) continue;
      uint8_t *c = &tmap[ty][tx];
      if(*c == 'c') {                                   // the extended box: stand or push
        *c = 'k'; timer_add(tx, ty, 15); sfx_crumble();
        puff(tx * 8 + 4, ty * 8, 0, -1, 8, 0);
        continue;
      }
      uint8_t inside = (tx * 8 < x + HW) && (tx * 8 + 8 > x) && (ty * 8 < y + HH);
      if(!inside) continue;
      if(*c == 'o' && !djump) {
        djump = 1; *c = 'O'; timer_add(tx, ty, 75); sfx_refill(); freeze = 1;
        puff(tx * 8 + 4, ty * 8 + 4, -4, -4, 8, 0); puff(tx * 8 + 4, ty * 8 + 4, 4, -4, 8, 0);
      } else if(*c == 's' && vy >= 0 && py + 8 > ty * 8 + 4) {
        py = ty * 8 - 4; ry = 0;
        vy = -SPRING_V; vx = (vx * 51) >> 8; djump = 1; dash_t = 0; jcut = 0; grace = 0; jbuf = 0;
        *c = 'S'; timer_add(tx, ty, 10); sfx_spring();
        dust(px + 4, py + 8);
      } else if(*c == 'F' && !done) {
        done = 1;
        JOY_sound(180, 30); JOY_sound(210, 30); JOY_sound(235, 50);
      }
    }
}

static void player_update(void) {
  int8_t in = HELD(B_R) ? 1 : HELD(B_L) ? -1 : 0;

  if(spiked() || py > 64) { kill(); return; }

  uint8_t ground = PS(0, 1);
  if(ground && !was_ground) { dust(px + 4, py + 8); squash = 3; }

  if(PRESSED(B_A)) jbuf = 4; else if(jbuf) jbuf--;
  uint8_t dash = PRESSED(B_B);

  if(ground) { grace = 6; if(!djump) djump = 1; }
  else if(grace) grace--;

  if(dash_t) {
    dash_t--;
    if(frames & 1) puff(px + 4, py + 4, 0, 0, 6, 0);
    vx = appr(vx, dtx, dax);
    vy = appr(vy, dty, day);
  } else {
    int16_t acc = ground ? ACC_GND : ACC_AIR;
    if(vx > MAXRUN || vx < -MAXRUN) vx = appr(vx, vx > 0 ? MAXRUN : -MAXRUN, DECCEL);
    else vx = appr(vx, in * MAXRUN, acc);
    if(vx) facing = vx < 0;

    int16_t maxfall = MAXFALL, grav = GRAVITY;
    if(vy >= -38 && vy <= 38) grav >>= 1;              // floaty apex
    if(vy >= 0) jcut = 0;
    else if(jcut && !HELD(B_A)) grav <<= 1;            // short hop when A is let go
    if(in && PS(in, 0)) {                               // wall slide
      maxfall = SLIDE;
      if(vy > 0 && (JOY_random() & 7) == 0) puff(px + 4 + in * 4, py + 4, 0, -1, 6, 0);
    }
    if(!ground) vy = appr(vy, maxfall, grav);

    if(jbuf) {
      if(grace) {
        jbuf = 0; grace = 0; vy = -JUMP_V; jcut = 1;
        dust(px + 4, py + 8); sfx_jump();
      } else {
        int8_t wall = PS(-3, 0) ? -1 : PS(3, 0) ? 1 : 0;
        if(wall) {
          jbuf = 0; vy = -JUMP_V; vx = -wall * (MAXRUN + 256); jcut = 1;
          puff(px + 4 + wall * 4, py + 6, -wall * 3, -1, 8, 0); sfx_wall();
        }
      }
    }

    if(dash && djump) {
      int8_t v = HELD(B_U) ? -1 : HELD(B_D) ? 1 : 0;
      djump = 0; dash_t = 4; jcut = 0;
      if(in) { if(v) { vx = in * DASH_D; vy = v * DASH_D; } else { vx = in * DASH_V; vy = 0; } }
      else if(v) { vx = 0; vy = v * DASH_V; }
      else { vx = facing ? -DASH_V : DASH_V; vy = 0; }
      dtx = vx > 0 ? 512 : vx < 0 ? -512 : 0;
      dty = vy > 0 ? 512 : vy < 0 ? -384 : 0;
      dax = vy ? 271 : 384;
      day = vx ? 271 : 384;
      freeze = 2; shake = 5;
      puff(px + 4, py + 4, 0, 0, 8, 1);
      sfx_dash();
    } else if(dash) {
      puff(px + 4, py + 4, 0, -1, 6, 0); sfx_nodash();
    }
  }

  // sprite
  anim++;
  if(squash) { squash--; spr = P_SQSH; }
  else if(!ground) spr = vy < 0 ? P_JUMP : P_FALL;
  else if(HELD(B_D)) spr = P_SQSH;
  else if(!in || !vx) spr = P_IDLE;
  else spr = (anim & 4) ? P_RUNA : P_RUNB;

  was_ground = ground;
}

static void timers_update(void) {
  for(uint8_t i = 0; i < NTIMERS; i++) {
    Timer *t = &tm[i];
    if(!t->t || --t->t) continue;
    uint8_t *c = &tmap[t->ty][t->tx];
    int16_t X = t->tx * 8, Y = t->ty * 8;
    switch(*c) {
      case 'k': *c = 'C'; t->t = 60; puff(X + 4, Y + 4, 0, 2, 8, 1); break;
      case 'C':
        if(alive && px + HX < X + 8 && px + HX + HW > X && py + HY < Y + 8 && py + HY + HH > Y) t->t = 1;
        else { *c = 'c'; puff(X + 4, Y + 4, 0, -1, 8, 0); }
        break;
      case 'O': *c = 'o'; puff(X + 4, Y + 4, 0, -1, 8, 0); break;
      case 'S': *c = 's'; break;
    }
  }
}

static void game_update(void) {
  frames++;
  if(banner) banner--;
  if(freeze) { freeze--; return; }
  timers_update();
  if(alive) {
    move();
    if(px < -1) { px = -1; vx = 0; }
    player_update();
    if(alive) {
      touch();
      if(!done && room < NROOMS - 1 && (px > 121 || py < -6)) load_room(room + 1);
    }
  } else if(restart_t && !--restart_t) load_room(room);
}

// ---- drawing ------------------------------------------------------------------------
static uint8_t wall_at(int8_t tx, int8_t ty) {
  if(tx < 0 || tx > 15 || ty < 0 || ty > 7) return 1;
  return tmap[ty][tx] == '#';
}

static void draw_rock(uint8_t tx, uint8_t ty) {
  uint8_t *d = &fb[(ty << 7) + (tx << 3)];
  uint8_t up = wall_at(tx, ty - 1), dn = wall_at(tx, ty + 1), lf = wall_at(tx - 1, ty), rt = wall_at(tx + 1, ty);
  uint8_t h = tx * 7 + ty * 13;
  for(uint8_t i = 0; i < 8; i++) {
    uint8_t b = 0;
    if(!up) b |= (i & 1) || ((h + i) & 2) ? 0x03 : 0x01;   // snow on top
    if(!dn) b |= 0x80;
    if(((h + i * 3) & 7) == 0) b |= 0x10 << ((h + i) & 3);   // speckle inside
    if(i == 0 && !lf) b = 0xFF;
    if(i == 7 && !rt) b = 0xFF;
    d[i] |= b;
  }
}

static void draw_world(void) {
  for(uint8_t ty = 0; ty < 8; ty++)
    for(uint8_t tx = 0; tx < 16; tx++) {
      int16_t X = tx * 8, Y = ty * 8;
      const uint8_t *s = 0;
      switch(tmap[ty][tx]) {
        case '#': draw_rock(tx, ty); break;
        case '^': s = SPR_TILE[T_SPIKE_UP]; break;
        case 'v': s = SPR_TILE[T_SPIKE_DN]; break;
        case '>': s = SPR_TILE[T_SPIKE_R]; break;
        case '<': s = SPR_TILE[T_SPIKE_L]; break;
        case 's': s = SPR_TILE[T_SPRING]; break;
        case 'S': s = SPR_TILE[T_SPRING2]; break;
        case 'c': s = SPR_TILE[T_CRUMBLE]; break;
        case 'k': blit(X + (JOY_random() & 2) - 1, Y, SPR_TILE[T_CRUMBLE], 8, 0, 0); break;
        case 'o': blit(X, Y + ((frames >> 3) & 1) - 1 + ((frames >> 4) & 1), SPR_TILE[T_CRYSTAL], 8, 0, 0); break;
        case 'O': s = SPR_TILE[T_CRYSTAL0]; break;
        case 'F': s = SPR_TILE[(frames & 8) ? T_FLAG1 : T_FLAG2]; break;
      }
      if(s) blit(X, Y, s, 8, 0, 0);
    }
}

static void draw_particles(void) {
  for(uint8_t i = 0; i < NPARTS; i++) {
    Part *p = &pt[i];
    if(!p->life) continue;
    if(!freeze) { p->x += p->vx; p->y += p->vy; p->life--; }
    int16_t x = p->x >> 2, y = p->y >> 2;
    if(p->big) { uint8_t r = p->life >> 2; rect(x - r, y - r, r * 2 + 1, r * 2 + 1, 1); }
    else pixel(x, y);
  }
}

static void draw_flakes(void) {
  for(uint8_t i = 0; i < NFLAKES; i++) {
    Flake *f = &flakes[i];
    if(!freeze) {
      f->x += f->spd;
      if((frames + i * 5) % 16 == 0) f->y += (f->y < 63) ? 1 : -63;
    }
    pixel(f->x >> 1, f->y);
  }
}

// m:ss.t (tenths of a second)
static void draw_time(int16_t x, int16_t y) {
  char buf[12], *s;
  uint32_t secs = frames / 30;
  buf[11] = 0;
  s = fmt_num(buf + 11, (frames % 30) / 3, 1); *--s = '.';
  s = fmt_num(s, secs % 60, 2); *--s = ':';
  s = fmt_num(s, secs / 60, 1);
  text(x, y, s);
}

static void game_draw(void) {
  fb_clear();
  draw_flakes();
  draw_world();
  const Hint *h = &HINTS[room];
  if(h->s) text(h->x, h->y, h->s);
  if(alive) blit(px, py, SPR_PLAYER[spr], 8, facing, !djump);
  draw_particles();
  if(banner && banner < 40) {
    char buf[8], *s;
    buf[7] = 0; s = fmt_num(buf + 7, NROOMS, 1);
    *--s = '/'; s = fmt_num(s, room + 1, 1);
    rect(50, 26, 28, 11, 0);
    text(54 + (room < 9 ? 2 : 0), 29, s);
  }
  // speedrun HUD: time top-left, deaths top-right, on a black strip
  rect(0, 0, 27, 7, 0);
  draw_time(1, 1);
  {
    char buf[8], *s;
    buf[7] = 0; s = fmt_num(buf + 7, deaths, 1);
    *--s = 'X';
    int16_t w = (buf + 7 - s) * 4;
    rect(127 - w, 0, w + 1, 7, 0);
    text(128 - w, 1, s);
  }
  int8_t sx = 0; uint8_t sy = 0;
  if(shake) {
    shake--;
    if(shake) { sx = (JOY_random() % 5) - 2; sy = JOY_random() & 1 ? 1 : 63; }
  }
  oled_offset(sy);
  fb_show(sx);
}

// ---- screens ------------------------------------------------------------------------
static void wait_frame(uint32_t start) { SYS_sleep_until(start + FRAME_TIME); }   // (sysx.c: sleeps)

static void wait_release(void) {
  do { input(); DLY_ms(20); } while(btn & (B_A | B_B));
}

// GLACIER, with clipped shoulders and icicle tips drawn below the baseline.
static const uint8_t glacier_letters[][7] = {
  {14, 17, 16, 23, 17, 17, 15},  // G
  {16, 16, 16, 16, 16, 16, 31},  // L
  {4, 14, 17, 17, 31, 17, 17},   // A
  {14, 17, 16, 16, 16, 17, 14},  // C
  {31, 4, 4, 4, 4, 4, 31},       // I
  {31, 16, 16, 30, 16, 16, 31},  // E
  {30, 17, 17, 30, 20, 18, 17},  // R
};

static void glacier_wordmark(uint8_t outline) {
  for(uint8_t g = 0; g < 7; g++) {
    int x = 23 + g * 12;
    for(uint8_t y = 0; y < 7; y++)
      for(uint8_t col = 0; col < 5; col++)
        if(glacier_letters[g][y] & (16 >> col))
          rect(x + 2 * col - outline, 11 + 2 * y - outline,
               2 + 2 * outline, 2 + 2 * outline, !outline);
  }
  static const uint8_t tips[] = {30, 36, 56, 63, 77, 84, 103};
  for(uint8_t i = 0; i < sizeof tips; i++)
    rect(tips[i] - outline, 25 - outline, 1 + 2 * outline,
         2 + (i % 3) + 2 * outline, !outline);
}

// Seven-pixel snow crystal and a smaller four-point glint for the title margins.
static const uint8_t title_crystal[] = {0x08, 0x2a, 0x1c, 0x7f, 0x1c, 0x2a, 0x08};
static const uint8_t title_glint[] = {0x04, 0x04, 0x1b, 0x04, 0x04};

static void title(void) {
  wait_release();
  for(uint8_t i = 0; i < NFLAKES; i++) {
    flakes[i].x = JOY_random(); flakes[i].y = JOY_random() & 63; flakes[i].spd = 1 + (JOY_random() & 1);
  }
  for(uint16_t t = 0; ; t++) {
    uint32_t start = STK->CNT;
    input();
    JOY_random();
    if(PRESSED(B_A)) break;
    fb_clear();
    draw_flakes();
    frames = t;
    blit(8, 10, title_crystal, sizeof title_crystal, 0, 0);
    blit(18, 36, title_glint, sizeof title_glint, 0, 0);
    blit(110, 5, title_glint, sizeof title_glint, 0, 0);
    blit(115, 31, title_crystal, sizeof title_crystal, 0, 0);
    for(uint8_t x = 0; x < sizeof title_penguin / sizeof title_penguin[0]; x++)
      for(uint8_t p = 0; p < sizeof title_penguin[0]; p++) {
        // Start at row 12, halfway through the second OLED page.
        uint8_t bits = title_penguin[x][p];
        fb[((p + 1) << 7) + 27 + x] |= bits << 4;
        fb[((p + 2) << 7) + 27 + x] |= bits >> 4;
      }
    glacier_wordmark(1);
    glacier_wordmark(0);
    text(1, 48, "A JUMP");
    text(1, 57, "B DASH");
    if(t & 16) text(99, 58, "PRESS A");
    fb_show(0);
    wait_frame(start);
  }
  JOY_sound(200, 20); JOY_sound(235, 30);
}

static void ending(void) {
  // let the scene run a moment, then the summary over it
  for(uint8_t t = 0; t < 45; t++) {
    uint32_t start = STK->CNT;
    input(); frames++;
    game_draw();
    wait_frame(start);
  }
  frames -= 45;
  uint32_t total = frames;
  wait_release();
  for(uint16_t t = 0; ; t++) {
    uint32_t start = STK->CNT;
    input();
    if(PRESSED(B_A) && t > 30) break;
    frames = total;
    fb_clear();
    text_big(22, 4, "SUMMIT!", 3, 0);
    text(34, 30, "TIME");
    draw_time(66, 30);
    char buf[8];
    buf[7] = 0;
    text(34, 40, "DEATHS");
    text(66, 40, fmt_num(buf + 7, deaths, 1));
    if(t & 16) text(50, 54, "PRESS A");
    oled_offset(0);
    fb_show(0);
    wait_frame(start);
  }
}

int main(void) {
  JOY_init();
  while(1) {
    title();
    deaths = 0; frames = 0; done = 0;
    load_room(0);
    while(!done) {
      uint32_t start = STK->CNT;
      input();
      game_update();
      game_draw();
      wait_frame(start);
    }
    ending();
  }
}
