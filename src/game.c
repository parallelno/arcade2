typedef unsigned char u8;
typedef unsigned short u16;
#include "build/sprites.h"

extern volatile u8 v6_action_code, game_updates_required, v6_scr_offset_y;
volatile u8 input_history[256];
extern void compose(void), draw_actor(u16), blit(u16), load_room(u8);
extern void bump_sound(void), coin_sound(void), kick_sound(void), hurt_sound(void);
enum { RIGHT = 1, LEFT = 2, JUMP = 4 | 16 | 32 };
enum { BEND, BLOCK, FIRST, COINS = FIRST + 3, HERO = COINS + 8, KICK, EFFECT, MESSAGE,
       SLOTS = MESSAGE + 4 };
enum { BONUS = 4, FINAL = 6 };
static const u8 platforms[] = {80, 120, 128, 176};
static const u8 bonus_x[] = {72, 184, 40, 208, 88, 160, 64, 184};
static const u8 bonus_y[] = {32, 32, 80, 80, 128, 128, 176, 176};
static const u8 arc[] = {0, 5, 9, 12, 15, 17, 19, 20, 20, 20, 19, 17, 15, 12, 9, 5};
static const u8 wave[] = {0, 0, 2, 1};

u8 sprite_index, ready, render_id, player_x, height, grounded, lives, remaining, power;
u8 phase, room, seconds, score[6], tick, facing, jump, motion;
u8 enemy_x[3], enemy_y[3], flipped[3], gone[3], angry[3];
u8 bend, bend_x, bend_y, coins[8], coin_x, coin_y;
static u8 backwards[3], bounce[3], falling[3], struck[3], held, walk, shield;
u8 dirty;
static u8 popup, effect_x, effect_y, effect_frame, subsecond;
static u8 kick_left[3], kick_age[3];
u8 splash[3], recharge, skid, momentum, phase_done;
static u8 travel;
static u8 speed, descent;
u8 air_step;
u16 old[SLOTS], next[SLOTS];
u8 previous[SLOTS], poses[SLOTS];
_Static_assert(SLOTS == 20, "Keep compositor slot count in sync");
u8 columns, rows;
static u8 displayed[32];

static void spawn(void) {
    player_x = 48;
    height = 32;
    grounded = 1;
    speed = descent = air_step = facing = walk = skid = momentum = travel = 0;
}

static void start_phase(void) {
    ready = 0;
    phase_done = 0;
    v6_scr_offset_y = 255;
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
    motion = tick = bend = popup = subsecond = shield = coin_y = recharge = 0;
    for (u8 i = 0; i < 8; ++i) coins[i] = 1;
    for (u8 i = 0; i < 3; ++i) {
        enemy_x[i] = 48 + i * 72;
        enemy_y[i] = 80 + i * 48;
        if (phase == 2 && i == 0) enemy_y[i] = 176;
        if (phase == 3 && i == 1) enemy_y[i] = 80;
        backwards[i] = i != 1;
        flipped[i] = gone[i] = angry[i] = bounce[i] = falling[i] = 0;
    }
    for (u8 i = 0; i < 3; ++i) kick_age[i] = splash[i] = 0;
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

static u8 crab(u8 i) {
    return phase == 5 || (phase == FINAL && i != 1);
}

static void render(void) {
    u8 i;
    ready = 0;
    ++render_id;
    for (i = 0; i < SLOTS; ++i) next[i] = 0;
    if (bend) place(BEND, bend_x, bend_y - 8, TILES + room * 3 + wave[bend]);
    place(BLOCK, 120, 72, power ? POW_FRAME : PRESSED + (recharge > 50));
    u8 spin = COIN + (((tick >> 1) + 2) & 3);
    if (phase == BONUS) {
        for (i = 0; i < 8; ++i)
            if (coins[i]) place(COINS + i, bonus_x[i], bonus_y[i], spin);
    } else {
        if (coin_y) place(COINS, coin_x, coin_y, spin + ((coin_x & 6) << 1));
        for (i = 0; i < 3; ++i) {
            if (splash[i]) {
                place(FIRST + i, enemy_x[i], 16, SPLASH + ((12 - splash[i]) >> 2));
                continue;
            }
            if (gone[i] && !kick_age[i]) continue;
            u8 pose = flipped[i] ? FLIPPED : (backwards[i] ? SHELL : SHELL + 8) + (tick & 4);
            if (crab(i))
                pose = CRAB + (flipped[i] ? 16 : angry[i] ? 8 : 0) + (tick & 4);
            place(FIRST + i, enemy_x[i], enemy_y[i] + arc[bounce[i]],
                  pose + ((enemy_x[i] >> 1) & 3));
        }
    }
    u8 pose = !grounded ? 12 : walk ? (tick & 4 ? 4 : 8) : 0;
    pose = skid && grounded ? SKID + (facing >> 2) : facing + pose;
    if (!(shield & 2)) place(HERO, player_x, height, pose + ((player_x >> 1) & 3));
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
    bounce[i] = 14;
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

static void steer(u8 direction) {
    skid = 0;
    if (momentum && (!walk || direction != facing)) {
        skid = 1;
        --momentum;
    } else if (walk) {
        facing = direction;
        if (momentum < 8) ++momentum;
    }
}

static void fall(void) {
    if (air_step && descent < 7) ++descent;
    for (u8 n = descent; n; --n) {
        --height;
        if (supported(player_x, height) ||
            (height == 88 && close_to(player_x, 120, 8))) {
            grounded = 1;
            descent = air_step = 0;
            return;
        }
    }
}

static void move(u8 keys) {
    walk = keys & (LEFT | RIGHT);
    steer(keys & LEFT ? 16 : 0);
    if (!momentum) travel = 0;
    travel += momentum;
    if (travel >= 8) {
        travel -= 8;
        if (facing) player_x = player_x ? player_x - 2 : 232;
        else player_x = player_x < 232 ? player_x + 2 : 0;
    }
    if (grounded && jump) {
        speed = 8;
        grounded = 0;
    }
    if (grounded && (supported(player_x, height) ||
        (height == 88 && close_to(player_x, 120, 8)))) return;
    grounded = 0;
    // 8, 7, 7, ... 1, 1 gives a 64-pixel free jump.
    air_step ^= 1;
    if (speed > 0) {
        u8 before = height;
        height += speed;
        if (air_step) --speed;
        if (height > 200) {
            height = 200;
            speed = air_step = 0;
        }
        if (close_to(player_x, 120, 8) && before < 52 && height >= 52) {
            height = 52;
            speed = air_step = 0;
            if (power) {
                power = 0;
                recharge = 150;
                bump_sound();
                if (phase != BONUS)
                    for (u8 i = 0; i < 3; ++i) hit(i, 1);
            }
            return;
        }
        for (u8 i = 0; i < 4; ++i) {
            u8 y = platforms[i];
            u8 ceiling = y - 28;
            if (before < ceiling && height >= ceiling && supported(player_x, y)) {
                height = ceiling;
                speed = air_step = 0;
                deform(y);
                break;
            }
        }
    } else fall();
}

static void move_enemy(u8 i) {
    if (flipped[i]) {
        if (!(motion & 1) && !--flipped[i]) angry[i] = 1;
    } else if (falling[i]) {
        enemy_y[i] -= 4;
        if (supported(enemy_x[i], enemy_y[i])) falling[i] = 0;
    } else if (angry[i] || remaining == 1 || !(motion & (phase == 1 ? 3 : 1))) {
        if (enemy_x[i] == 0 || enemy_x[i] == 232) {
            if (enemy_y[i] == 32) {
                enemy_y[i] = 176;
                enemy_x[i] = enemy_x[i] ? 192 : 48;
            }
            backwards[i] = enemy_x[i] > 112;
        }
        enemy_x[i] += backwards[i] ? -2 : 2;
        falling[i] = !supported(enemy_x[i], enemy_y[i]);
    }
}

static void take_coin(u8 x, u8 y) {
    coin_sound();
    award(EIGHT_HUNDRED, x, y + 16);
}

static void falling_coin(u8 i) {
    if (!coin_y || !close_to(enemy_x[i] + 8, coin_x + 4, 10) ||
        !close_to(enemy_y[i], coin_y, 14)) return;
    take_coin(coin_x, coin_y);
    coin_y = 0;
}

static void drift(u8 i) {
    if (kick_left[i]) {
        if (enemy_x[i]) enemy_x[i] -= 2;
    } else if (enemy_x[i] < 232) enemy_x[i] += 2;
}

static void sink(u8 i, u8 drop) {
    enemy_y[i] -= drop;
    if (enemy_y[i] <= 16) {
        kick_age[i] = 0;
        splash[i] = 12;
        enemy_y[i] = 0;
    }
    falling_coin(i);
}

static void fly(u8 i) {
    if (splash[i]) {
        --splash[i];
        return;
    }
    if (!kick_age[i]) return;
    drift(i);
    u8 age = kick_age[i]++;
    if (age <= 6) enemy_y[i] += (8 - age) >> 1;
    else sink(i, age >= 22 ? 8 : (age - 6) >> 1);
}

static void patrols(void) {
    for (u8 i = 0; i < 3; ++i) {
        if (gone[i]) {
            fly(i);
            continue;
        }
        if (bend && !struck[i] && enemy_y[i] == bend_y &&
            close_to(enemy_x[i] + 8, bend_x + 12, 16)) {
            struck[i] = 1;
            hit(i, 0);
        }
        if (bounce[i]) {
            --bounce[i];
            continue;
        }
        u8 dropping = falling[i];
        move_enemy(i);
        if (dropping) falling_coin(i);
        if (shield || !close_to(player_x, enemy_x[i], 12) ||
            !close_to(height, enemy_y[i], 12)) continue;
        if (flipped[i]) {
            gone[i] = 1;
            --remaining;
            kick_age[i] = 1;
            kick_left[i] = facing;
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
    take_coin(x, y);
    return 1;
}

static void update(u8 keys) {
    if (recharge && !--recharge) power = 1;
    if (!(++motion & 1)) {
        ++tick;
        if (popup) --popup;
        if (shield) --shield;
        if (bend) --bend;
    }
    move(keys);
    if (recharge >= 126) {
        u8 shake = (recharge - 126) >> 2;
        v6_scr_offset_y = (recharge & 4) ? 255 - shake : 255 + shake;
    }
    if (phase == BONUS) {
        for (u8 i = 0; i < 8; ++i) {
            if (coins[i] && collect(bonus_x[i], bonus_y[i])) {
                coins[i] = 0;
                if (!--remaining) award(EXTRA_LIFE, player_x, height + 16);
            }
        }
        if (!(motion & 1) && ++subsecond == 25) {
            dirty = 1;
            subsecond = 0;
            if (!--seconds) remaining = 0;
        }
    } else {
        patrols();
        if (coin_y) {
            if (collect(coin_x, coin_y) || coin_x == 232) coin_y = 0;
            else if (!supported(coin_x - 4, coin_y)) coin_y -= 4;
            else if (!(motion & 1)) coin_x += 2;
        }
    }
}

static void finish_phase(void) {
    u8 start = game_updates_required, clock = start;
    phase_done = 1;
    u8 down = v6_action_code;
    v6_scr_offset_y = 255;
    while (phase == FINAL || (u8)(clock - start) < 100) {
        if (clock == game_updates_required) continue;
        u8 keys = input_history[clock++];
        if ((keys & ~down) & (phase == FINAL ? JUMP : 255)) return;
        down = keys;
        // Keep the last kick moving under NEXT/CLEAR without advancing play.
        if (phase == BONUS) continue;
        u8 active = 0;
        for (u8 i = 0; i < 3; ++i) {
            if (!kick_age[i] && !splash[i]) continue;
            active = 1;
            fly(i);
        }
        if (active) render();
    }
}

void play(void) {
    u8 clock = 0;
    for (;;) {
        if (!remaining || !lives) {
            if (phase && lives) finish_phase();
            else if (phase) {
                v6_scr_offset_y = 255;
                while (v6_action_code & JUMP) {}
                while (!(v6_action_code & JUMP)) {}
            }
            held = v6_action_code & JUMP;
            start_phase();
            render();
            clock = game_updates_required;
        }
        // Consume each pending 50 Hz step, then draw only the latest state.
        u8 now = game_updates_required;
        if (now == clock) continue;
        while (now != clock && lives && remaining) {
            u8 keys = input_history[clock++];
            jump = (keys & JUMP) && !held;
            held = keys & JUMP;
            update(keys);
        }
        render();
    }
}
