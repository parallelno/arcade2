typedef unsigned char u8;
typedef unsigned short u16;
#include "build/sprites.h"

extern volatile u8 v6_action_code, game_updates_required;
extern void restore(u16), draw_actor(u16), blit(u16), load_room(u8);
extern void bump_sound(void), coin_sound(void), kick_sound(void), hurt_sound(void);
enum { RIGHT = 1, LEFT = 2, JUMP = 4 | 16 | 32 };
enum { BEND, BLOCK, FIRST, COINS = FIRST + 3, HERO = COINS + 8, KICK, EFFECT, MESSAGE,
       SLOTS = MESSAGE + 4 };
enum { BONUS = 4, FINAL = 6 };
static const u8 platforms[] = {80, 120, 128, 176};
static const u8 bonus_x[] = {72, 184, 40, 208, 88, 160, 64, 184};
static const u8 bonus_y[] = {32, 32, 80, 80, 128, 128, 176, 176};
static const u8 arc[] = {0, 9, 15, 19, 20, 19, 15, 9};
static const u8 wave[] = {0, 0, 2, 1};

u8 sprite_index, ready, render_id, player_x, height, grounded, lives, remaining, power;
u8 phase, room, seconds, score[6], tick, facing, jump;
u8 enemy_x[3], enemy_y[3], flipped[3], gone[3], angry[3];
u8 bend, bend_x, bend_y, coins[8], coin_x, coin_y;
static u8 backwards[3], bounce[3], falling[3], struck[3], held, walk, shield;
u8 dirty;
static u8 popup, effect_x, effect_y, effect_frame, subsecond;
static u8 kick_x, kick_y, kick_pose, kick_left;
static signed char kick_speed;
static signed char speed;
static u16 old[SLOTS], next[SLOTS];
static u8 previous[SLOTS], poses[SLOTS];
u8 columns, rows;
static u8 displayed[32];

static void spawn(void) {
    player_x = 48;
    height = 32;
    grounded = 1;
    speed = facing = walk = 0;
}

static void start_phase(void) {
    ready = 0;
    if (!lives || phase == FINAL) {
        phase = 0;
        lives = 3;
        for (u8 i = 0; i < 6; ++i) score[i] = 0;
    }
    ++phase;
    room = phase < BONUS ? 0 : phase == BONUS ? 1 : 2;
    load_room(room);
    for (u8 i = 0; i < SLOTS; ++i) old[i] = 0;
    for (u8 i = 0; i < 32; ++i) displayed[i] = 255;
    spawn();
    remaining = phase == BONUS ? 8 : 3;
    power = dirty = 1;
    seconds = 20;
    tick = bend = popup = subsecond = shield = coin_y = kick_y = 0;
    for (u8 i = 0; i < 8; ++i) coins[i] = 1;
    for (u8 i = 0; i < 3; ++i) {
        enemy_x[i] = 48 + i * 72;
        enemy_y[i] = 80 + i * 48;
        if (phase == 2 && i == 0) enemy_y[i] = 176;
        if (phase == 3 && i == 1) enemy_y[i] = 80;
        backwards[i] = i != 1;
        flipped[i] = gone[i] = angry[i] = bounce[i] = falling[i] = 0;
    }
    if (phase == 3) enemy_x[1] = 176;
}

static void award(u8 frame, u8 x, u8 y) {
    popup = 12;
    effect_frame = frame;
    effect_x = x;
    effect_y = y;
    dirty = 1;
    if (frame == EXTRA_LIFE) {
        ++lives;
        return;
    }
    // Decimal digits keep division out of the 8080 HUD path.
    u8 i = frame == TEN ? 4 : 3;
    score[i] += frame == TEN ? 1 : 8;
    while (score[i] >= 10) {
        score[i] -= 10;
        if (!i) break;
        ++score[--i];
    }
}

static void place(u8 slot, u8 x, u8 y, u8 frame) {
    next[slot] = ((u16)(128 + (x >> 3)) << 8) | y;
    poses[slot] = frame;
}

static void digit(u8 column, u8 n) {
    if (displayed[column] == n) return;
    displayed[column] = n;
    u16 address = ((u16)(128 + column) << 8) | 232;
    sprite_index = DIGITS + n;
    draw_actor(address);
    columns = 1;
    rows = 8;
    blit(address);
}

// Conservative 32-pixel bands for up to 24 pixels starting in each byte.
static const u8 bands[] = {
    1,3,3,3, 2,6,6,6, 4,12,12,12, 8,24,24,24,
    16,48,48,48, 32,96,96,96, 64,192,192,192, 128,128,128,128
};
static u8 damage_x, damage_y;

static u8 span(u8 a, u8 w, u8 b, u8 size) {
    if (a + w <= b || b + size <= a) return 0;
    u8 end = a + w > b + size ? a + w : b + size;
    return end - (a < b ? a : b);
}

static void copy_sprite(u16 address, u8 pose) {
    columns = widths[pose];
    rows = heights[pose];
    blit(address);
}

static void present(u8 i) {
    u16 a = old[i], b = next[i];
    if (a && b) {
        columns = span(a >> 8, widths[previous[i]], b >> 8, widths[poses[i]]);
        if (columns) {
            rows = span(a, heights[previous[i]], b, heights[poses[i]]);
            if (rows) {
                rows += rows & 1;
                u16 left = (a < b ? a : b) & 0xff00;
                u8 bottom = (u8)a < (u8)b ? (u8)a : (u8)b;
                blit(left | bottom);
                return;
            }
        }
    }
    if (a) copy_sprite(a, previous[i]);
    if (b) copy_sprite(b, poses[i]);
}

static void compose(void) {
    static u8 changed[SLOTS];
    u8 i, count = 0;
    damage_x = damage_y = 0;
    for (i = 0; i < SLOTS; ++i) {
        u16 a = old[i];
        if (a == next[i] && (!a || previous[i] == poses[i])) continue;
        changed[count++] = i;
        if (!a) continue;
        columns = widths[previous[i]];
        rows = heights[previous[i]];
        restore(a);
        damage_x |= bands[(a >> 8) & 31];
        damage_y |= bands[(u8)a >> 3];
    }
    if (!count) return;
    // Redrawing a lower layer can cover a stationary foreground sprite.
    for (i = 0; i < SLOTS; ++i) {
        u16 b = next[i];
        if (!b) continue;
        u8 x = bands[(b >> 8) & 31], y = bands[(u8)b >> 3];
        if (old[i] == b && previous[i] == poses[i] &&
            (!(damage_x & x) || !(damage_y & y))) continue;
        sprite_index = poses[i];
        draw_actor(b);
        damage_x |= x;
        damage_y |= y;
    }
    while (count) {
        i = changed[--count];
        present(i);
        old[i] = next[i];
        previous[i] = poses[i];
    }
}

static u8 crab(u8 i) {
    return phase == 5 || (phase == FINAL && i != 1);
}

static void render(void) {
    u8 i;
    ready = 0;
    ++render_id;
    for (i = 0; i < SLOTS; ++i) next[i] = 0;
    if (bend) place(BEND, bend_x, bend_y - 8, TILES + room * 3 + wave[bend]);
    if (power) place(BLOCK, 120, 72, POW_FRAME);
    u8 spin = COIN + (((tick >> 1) + 2) & 3);
    if (phase == BONUS) {
        for (i = 0; i < 8; ++i)
            if (coins[i]) place(COINS + i, bonus_x[i], bonus_y[i], spin);
    } else {
        if (coin_y) place(COINS, coin_x, coin_y, spin);
        if (remaining && kick_y) place(KICK, kick_x, kick_y, kick_pose + ((kick_x >> 2) & 1));
        for (i = 0; i < 3; ++i) {
            if (gone[i]) continue;
            u8 pose = flipped[i] ? FLIPPED : (backwards[i] ? SHELL : SHELL + 4) + ((tick >> 1) & 2);
            if (crab(i))
                pose = CRAB + (flipped[i] ? 8 : angry[i] ? 4 : 0) + ((tick >> 1) & 2);
            place(FIRST + i, enemy_x[i], enemy_y[i] + arc[bounce[i]],
                  pose + ((enemy_x[i] >> 2) & 1));
        }
    }
    u8 pose = !grounded ? 6 : walk ? (tick & 4 ? 2 : 4) : 0;
    if (!(shield & 2)) place(HERO, player_x, height, facing + pose + ((player_x >> 2) & 1));
    if (popup) place(EFFECT, effect_x, effect_y + 12 - popup, effect_frame);
    if (!remaining || !lives) {
        u8 message = !lives ? LOST : phase == FINAL ? CLEAR : NEXT;
        for (i = 0; i < 4; ++i)
            place(MESSAGE + i, 80 + i * 24, 208, message + i);
    }
    compose();
    if (dirty) {
        for (i = 0; i < 6; ++i) digit(3 + i, score[i]);
        digit(18, phase);
        if (phase == BONUS) {
            u8 tens = seconds >= 20 ? 2 : seconds >= 10 ? 1 : 0;
            digit(27, tens);
            digit(28, seconds - tens * 10);
        } else digit(28, lives);
        dirty = 0;
    }
    ready = 1;
}

// Keep equality checks separate: v6clang's signed switch split overflows at 128.
static u8 supported(u8 x, volatile u8 y) {
    u8 center = x + 8;
    if (y == 32) return 1;
    if (y == 80) return center < 96 || center >= 160;
    if (y == 120) return center < 32 || center >= 224;
    if (y == 128) return center >= 64 && center < 192;
    if (y == 176) return center < 112 || center >= 144;
    return 0;
}

static u8 close_to(u8 a, u8 b, u8 radius) {
    return a <= b + radius && b <= a + radius;
}

static void hit(u8 i, u8 shock) {
    if (gone[i] || falling[i] || bounce[i]) return;
    bounce[i] = 7;
    backwards[i] ^= 1;
    if (flipped[i] && !shock) flipped[i] = 0;
    else if (!shock && crab(i) && !angry[i]) angry[i] = 1;
    else flipped[i] = 150;
    if (!shock) award(TEN, enemy_x[i], enemy_y[i] + 24);
}

static void deform(u8 y) {
    bend = 3;
    bend_y = y;
    bend_x = player_x & 248;
    // Keep the entire three-tile wave on the same continuous ledge.
    if (!supported(bend_x, y)) bend_x -= 8;
    if (!supported(bend_x + 12, y)) bend_x -= 8;
    if (!supported(bend_x - 4, y)) bend_x += 8;
    for (u8 i = 0; i < 3; ++i) struck[i] = bounce[i];
    bump_sound();
}

static void move(u8 keys) {
    walk = keys & (LEFT | RIGHT);
    if (keys & LEFT) {
        facing = 8;
        player_x = player_x ? player_x - 4 : 232;
    } else if (keys & RIGHT) {
        facing = 0;
        player_x = player_x < 232 ? player_x + 4 : 0;
    }
    if (grounded && jump) {
        speed = 16;
        grounded = 0;
    }
    if (grounded && (supported(player_x, height) ||
        (power && height == 88 && close_to(player_x, 120, 8)))) return;
    grounded = 0;
    if (speed > 0) {
        u8 before = height;
        height += speed;
        speed -= 2;
        if (height > 200) {
            height = 200;
            speed = 0;
        }
        if (power && close_to(player_x, 120, 8) && before < 52 && height >= 52) {
            power = 0;
            bump_sound();
            if (phase != BONUS)
                for (u8 i = 0; i < 3; ++i) hit(i, 1);
        }
        for (u8 i = 0; i < 4; ++i) {
            u8 y = platforms[i];
            u8 ceiling = y - 28;
            if (before < ceiling && height >= ceiling && supported(player_x, y)) {
                height = ceiling;
                speed = 0;
                deform(y);
                break;
            }
        }
    } else {
        if (speed > -14) speed -= 2;
        for (signed char n = speed; n < 0; ++n) {
            --height;
            if (supported(player_x, height) ||
                (power && height == 88 && close_to(player_x, 120, 8))) {
                grounded = 1;
                speed = 0;
                break;
            }
        }
    }
}

static void patrols(void) {
    if (kick_y) {
        kick_x += kick_left ? -4 : 4;
        kick_y += kick_speed;
        kick_speed -= 2;
        if (kick_x > 232 || kick_y < 24) kick_y = 0;
    }
    for (u8 i = 0; i < 3; ++i) {
        if (gone[i]) continue;
        if (bend && !struck[i] && enemy_y[i] == bend_y &&
            close_to(enemy_x[i] + 8, bend_x + 12, 16)) {
            struck[i] = 1;
            hit(i, 0);
        }
        if (bounce[i]) {
            --bounce[i];
            continue;
        }
        if (flipped[i]) {
            if (!--flipped[i]) angry[i] = 1;
        } else if (falling[i]) {
            enemy_y[i] -= 8;
            if (supported(enemy_x[i], enemy_y[i])) falling[i] = 0;
        } else if (angry[i] || remaining == 1 || !(tick & (phase == 1 ? 3 : 1))) {
            if (enemy_x[i] == 0 || enemy_x[i] == 232) {
                if (enemy_y[i] == 32) {
                    enemy_y[i] = 176;
                    enemy_x[i] = enemy_x[i] ? 192 : 48;
                }
                backwards[i] = enemy_x[i] > 112;
            }
            enemy_x[i] += backwards[i] ? -4 : 4;
            falling[i] = !supported(enemy_x[i], enemy_y[i]);
        }
        if (shield || !close_to(player_x, enemy_x[i], 12) ||
            !close_to(height, enemy_y[i], 12)) continue;
        if (flipped[i]) {
            gone[i] = 1;
            --remaining;
            kick_x = enemy_x[i];
            kick_y = enemy_y[i];
            kick_left = facing;
            kick_pose = crab(i) ? CRAB + 8 : FLIPPED;
            kick_speed = 6;
            kick_sound();
            award(EIGHT_HUNDRED, enemy_x[i], enemy_y[i] + 16);
            if (remaining && !coin_y) {
                coin_x = 48;
                coin_y = 176;
            }
        } else {
            hurt_sound();
            dirty = 1;
            if (--lives) {
                spawn();
                shield = 40;
            }
            return;
        }
    }
}

static u8 collect(u8 x, u8 y) {
    if (!close_to(player_x + 8, x + 4, 10) || !close_to(height, y, 16)) return 0;
    coin_sound();
    award(EIGHT_HUNDRED, x, y + 16);
    return 1;
}

static void update(u8 keys) {
    ++tick;
    if (popup) --popup;
    if (shield) --shield;
    move(keys);
    if (phase == BONUS) {
        for (u8 i = 0; i < 8; ++i) {
            if (coins[i] && collect(bonus_x[i], bonus_y[i])) {
                coins[i] = 0;
                if (!--remaining) award(EXTRA_LIFE, player_x, height + 16);
            }
        }
        if (++subsecond == 25) {
            dirty = 1;
            subsecond = 0;
            if (!--seconds) remaining = 0;
        }
    } else {
        patrols();
        if (coin_y) {
            if (collect(coin_x, coin_y) || coin_x == 232) coin_y = 0;
            else if (!supported(coin_x - 4, coin_y)) coin_y -= 8;
            else if (!(tick & 3)) coin_x += 8;
        }
    }
}

void play(void) {
    u8 clock = 0;
    for (;;) {
        if (!remaining || !lives) {
            if (phase) {
                while (v6_action_code & JUMP) {}
                while (!(v6_action_code & JUMP)) {}
            }
            held = v6_action_code & JUMP;
            start_phase();
            render();
            clock = game_updates_required;
        }
        // Advance physics at 25 Hz even when a busy blit spans several IRQs.
        u8 now = game_updates_required;
        if ((u8)(now - clock) < 2) continue;
        u8 keys = v6_action_code;
        // Show every deformation pose, even when several physics steps are due.
        if (bend) --bend;
        jump = (keys & JUMP) && !held;
        held = keys & JUMP;
        while ((u8)(now - clock) >= 2 && lives && remaining) {
            clock += 2;
            update(keys);
            jump = 0;
        }
        render();
    }
}
