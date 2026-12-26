typedef unsigned char u8;
typedef unsigned short u16;

extern volatile u8 v6_action_code;
extern void wait_frame(void), restore(u16), draw_actor(u16), blit(u16);
enum { RIGHT = 1, LEFT = 2, JUMP = 4 | 16 | 32 };
enum { HERO, FIRST, SECOND, THIRD, BLOCK, LIFE, LEFT_COUNT, MESSAGE, SLOTS = MESSAGE + 4 };
enum { POW_FRAME = 42, DIGITS, CLEAR = DIGITS + 4, LOST = CLEAR + 4 };
static const u8 level[] = {80, 128, 176};
static const u8 start[] = {24, 72, 152}, end[] = {80, 168, 224};

u8 sprite_index, ready, player_x, height, grounded, lives, remaining, power;
u8 enemy_x[3], flipped[3], gone[3];
u8 facing, jump;
static u8 backwards[3], tick, held, walk;
static signed char speed;
static u16 old[SLOTS], next[SLOTS];

static void spawn(void) {
    player_x = 48;
    height = 32;
    grounded = 1;
    speed = facing = walk = 0;
}

static void restart(void) {
    spawn();
    lives = remaining = 3;
    power = 1;
    tick = 0;
    for (u8 i = 0; i < 3; ++i) {
        enemy_x[i] = start[i] + 24;
        backwards[i] = flipped[i] = gone[i] = 0;
    }
}

static void place(u8 slot, u8 x, u8 y, u8 frame) {
    next[slot] = ((u16)(128 + (x >> 3)) << 8) | y;
    sprite_index = frame;
    draw_actor(next[slot]);
}

static void render(void) {
    u8 i;
    ready = 0;
    for (i = 0; i < SLOTS; ++i) {
        if (old[i]) restore(old[i]);
        next[i] = 0;
    }
    if (power) place(BLOCK, 120, 72, POW_FRAME);
    for (i = 0; i < 3; ++i) {
        if (gone[i]) continue;
        u8 pose = flipped[i] ? 40 : (backwards[i] ? 32 : 36) + ((tick >> 1) & 2);
        place(FIRST + i, enemy_x[i], level[i], pose + ((enemy_x[i] >> 2) & 1));
    }
    u8 pose = !grounded ? 12 : walk ? (tick & 4 ? 4 : 8) : 0;
    place(HERO, player_x, height, facing + pose + ((player_x >> 1) & 3));
    place(LIFE, 48, 224, DIGITS + lives);
    place(LEFT_COUNT, 208, 224, DIGITS + remaining);
    if (!remaining || !lives) {
        for (i = 0; i < 4; ++i)
            place(MESSAGE + i, 80 + i * 24, 208, (lives ? CLEAR : LOST) + i);
    }
    wait_frame();
    for (i = 0; i < SLOTS; ++i) {
        if (old[i] && old[i] != next[i]) blit(old[i]);
        if (next[i]) blit(next[i]);
        old[i] = next[i];
    }
    ready = 1;
}

// Keep equality checks separate: v6clang's signed switch split overflows at 128.
static u8 supported(volatile u8 y) {
    u8 center = player_x + 8;
    if (y == 32) return 1;
    if (y == 80) return center < 96 || center >= 160;
    if (y == 120) return center < 32 || center >= 224;
    if (y == 128) return center >= 64 && center < 192;
    if (y == 176) return center < 112 || center >= 144;
    return 0;
}

static u8 near_enemy(u8 i, u8 radius) {
    return player_x <= enemy_x[i] + radius && enemy_x[i] <= player_x + radius;
}

static void move(u8 keys) {
    walk = keys & (LEFT | RIGHT);
    if (keys & LEFT) {
        facing = 16;
        if (player_x) player_x -= 4;
    } else if (keys & RIGHT) {
        facing = 0;
        if (player_x < 232) player_x += 4;
    }
    if (grounded && jump) {
        speed = 10;
        grounded = 0;
    }
    if (grounded && supported(height)) return;
    grounded = 0;
    if (speed > 0) {
        u8 before = height;
        height += speed;
        --speed;
        if (power && player_x >= 108 && player_x <= 132 && before < 52 && height >= 52) {
            power = 0;
            for (u8 i = 0; i < 3; ++i) flipped[i] = 180;
        }
        for (u8 i = 0; i < 3; ++i) {
            u8 bump = level[i] - 28;
            if (before < bump && height >= bump && near_enemy(i, 20) && !flipped[i])
                flipped[i] = 90;
        }
    } else {
        if (speed > -10) --speed;
        for (signed char n = speed; n < 0; ++n) {
            --height;
            if (supported(height)) {
                grounded = 1;
                speed = 0;
                break;
            }
        }
    }
}

static void patrols(void) {
    for (u8 i = 0; i < 3; ++i) {
        if (gone[i]) continue;
        if (flipped[i]) --flipped[i];
        else if (!(tick & 3)) {
            if (enemy_x[i] == end[i]) backwards[i] = 1;
            if (enemy_x[i] == start[i]) backwards[i] = 0;
            enemy_x[i] += backwards[i] ? -4 : 4;
        }
        if (!grounded || height != level[i] || !near_enemy(i, 12)) continue;
        if (flipped[i]) {
            gone[i] = 1;
            --remaining;
        } else {
            if (--lives) spawn();
            return;
        }
    }
}

void play(void) {
    restart();
    render();
    for (;;) {
        wait_frame();
        u8 keys = v6_action_code;
        jump = (keys & JUMP) && !held;
        held = keys & JUMP;
        if (!remaining || !lives) {
            if (!jump) continue;
            restart();
        } else {
            ++tick;
            move(keys);
            patrols();
        }
        render();
    }
}
