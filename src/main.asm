.global main, wait_frame, restore, blit, draw_actor
.include "common/v6_consts.asm"
.include "common/v6_macros.asm"
.include "os/v6_fdd_macros.asm"
.include "sound/v6_gc_consts.asm"

FIELD_LEN .filesize "build/FIELD.BIN"
ACTORS_LEN .filesize "build/ACTORS.BIN"
MUSIC_LEN .filesize "build/MUSIC.BIN"
WORK = RAM_DISK_M_BACKBUFF | RAM_DISK_M_8F
.if FIELD_LEN > 0x8000 || ACTORS_LEN > 0x8000 || MUSIC_LEN + 0x8ee0 > 0x10000
    .error "asset exceeds RAM-disk window"
.endif

main:
            lxi sp, 0x7e00
            mvi a, PALETTE_UPD_REQ_YES
            sta v6_palette_update_request
            hlt
            call v6_sfx_player_init
            lxi h, files
            mvi e, 3
            call fdd_load_files
            jc disk_error
            lxi d, SCR_BUFF0_ADDR
            lxi b, SCR_BUFF0_ADDR
            di
            mvi a, RAM_DISK_M_BACKBUFF2 | RAM_DISK_M_8F
            call dzx0_rd
            ei
            mvi a, RAM_DISK_S_BACKBUFF2 | WORK
            call copy_room
            mvi a, RAM_DISK_S_BACKBUFF
            call copy_room
            lxi h, 0x8000 + ACTORS_LEN - 16
            mvi a, RAM_DISK_S3
            call copy_palette_request_update
            CALL_RAM_DISK_FUNC(v6_gc_init_song, RAM_DISK_MUSIC, true)
            CALL_RAM_DISK_FUNC(v6_gc_start, RAM_DISK_MUSIC)
            jmp play

copy_room:
            lxi h, SCR_BUFF0_ADDR
            lxi d, SCR_BUFF0_ADDR
            lxi b, 0x8000
            jmp mem_copy_from_ram_disk

wait_frame:
            hlt
            ret

restore:
            mvi a, RAM_DISK_S_BACKBUFF2 | WORK
            jmp copy_rect
blit:
            mvi a, RAM_DISK_S_BACKBUFF
copy_rect:
            di
            xchg
            lxi h, 0
            dad sp
            shld restore_stack + 1
            RAM_DISK_ON_BANK()
            xchg
            mvi d, 4
copy_plane:
            mvi e, 3
copy_column:
            ; v6gel's IRQ repairs the word below SP from BC after POP B.
            di
            sphl
            ei
            .loop 12
                pop b
                mov m, c
                inr l
                mov m, b
                inr l
            .endloop
            mov a, l
            sui 24
            mov l, a
            inr h
            dcr e
            jnz copy_column
            mov a, h
            adi 29
            mov h, a
            dcr d
            jnz copy_plane
            jmp finish_blit

draw_actor:
            xchg
            ; 24x24, four planes, mask + ink = 576 bytes per frame.
            lda sprite_index
            mov l, a
            mvi h, 0
            .loop 6
                dad h
            .endloop
            add a
            add h
            adi 0x80
            mov h, a
            di
            shld sprite_sp + 1
            lxi h, 0
            dad sp
            shld restore_stack + 1
            mvi a, RAM_DISK_S3 | WORK
            RAM_DISK_ON_BANK()
sprite_sp:
            lxi sp, 0
            xchg
            mvi d, 4
draw_plane:
            mvi e, 3
draw_column:
            ei
            .loop 24
                pop b
                mov a, m
                ana c
                ora b
                mov m, a
                inr l
            .endloop
            mov a, l
            sui 24
            mov l, a
            inr h
            dcr e
            jnz draw_column
            mov a, h
            adi 29
            mov h, a
            dcr d
            jnz draw_plane
finish_blit:
            di
restore_stack:
            lxi sp, 0
            RAM_DISK_OFF()
            ei
            ret

disk_error:
            di
            mvi a, PORT0_OUT_OUT
            out 0
            xra a
            out 2
            mvi a, 7
            out 0x0c
            hlt

music_name:  .text "MUSIC   BIN"
actors_name: .text "ACTORS  BIN"
field_name:  .text "FIELD   BIN"
files:
            FDD_LOAD_PARAMS(music_name, RAM_DISK_S2, _gc_song_data, MUSIC_LEN)
            FDD_LOAD_PARAMS(actors_name, RAM_DISK_S3, 0x8000, ACTORS_LEN)
            FDD_LOAD_PARAMS(field_name, RAM_DISK_OFF_CMD, SCR_BUFF0_ADDR, FIELD_LEN)
