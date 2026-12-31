; PIT channel 2 is unused by the game SFX (channels 0 and 1).
; The frame is 312 * 96 PIT ticks. Compare its high byte (512 CPU cycles).
beam_sync:
            mvi a, 0xb4
            out PORT_TIMER
            mvi a, 0
            out TIMER_PORT_CH2
            mvi a, 117
            out TIMER_PORT_CH2
            ret

; Start and deadline are remaining timer ticks, in high-byte units.
; Admit only after the beam has passed the group, or before its next visit
; with enough time to finish the entire restore/draw transaction.
beam_wait:
            call beam_try
            ora a
            jz beam_wait
            ret

beam_try:
            mvi a, 0x80
            out PORT_TIMER
            in TIMER_PORT_CH2
            in TIMER_PORT_CH2
            mov b, a
            lda beam_after
            cmp b
            jnc beam_after_scan
            lda beam_deadline
            cmp b
            jnc beam_blocked
            mov c, a
            mov a, b
            sub c
            jmp beam_check_cost
beam_after_scan:
            lda beam_deadline
            cma
            adi 118
            add b
            dcr a
            dcr a
beam_check_cost:
            mov b, a
            lda beam_cost
            cmp b
            sbb a
            ret
beam_blocked:
            xra a
            ret

.global compose
BEAM_OVERHEAD = 24
BAND_BUDGET = 95
SLICE_BUDGET = 104
FINE_BUDGET = 105

compose:
            xra a
            sta dirty_bands
            sta overlap_only
            sta estimate_only
            lxi h, slice_costs
            mvi b, 64
            call fill_bands
            lxi h, band_costs
            mvi b, 16
            call fill_bands
            cma
            mvi b, 8
            call fill_bands
            lxi b, 0
plan_slot:
            xra a
            sta slot_changed
            sta erase_mask
            sta draw_mask_plan
            lxi h, old
            call slot_address
            xchg
            shld prior_address + 1
            lxi h, next
            call slot_address
            lhld prior_address + 1
            mov a, e
            cmp l
            jnz plan_changed
            mov a, d
            cmp h
            jnz plan_changed
            ora a
            jz save_masks
            lxi h, previous
            dad b
            mov a, m
            lxi h, poses
            dad b
            cmp m
            jz save_masks
plan_changed:
            mvi a, 1
            sta slot_changed
prior_address:
            lxi d, 0
            mov a, d
            ora a
            jz plan_draw
            sta plan_left + 1
            lxi h, previous
            dad b
            mov a, m
            mvi d, 0
            push b
            call plan_footprint
            pop b
            sta erase_mask
plan_draw:
            lxi h, next
            call slot_address
            mov a, d
            ora a
            jz save_masks
            sta plan_left + 1
            lxi h, poses
            dad b
            mov a, m
            mvi d, 1
            push b
            call plan_footprint
            pop b
            sta draw_mask_plan
save_masks:
            lxi h, old_bands
            dad b
            lda erase_mask
            mov m, a
            lxi h, new_bands
            dad b
            lda draw_mask_plan
            mov m, a
            lda slot_changed
            ora a
            jz plan_next
            lda erase_mask
            ora m
            lxi h, dirty_bands
            ora m
            mov m, a
plan_next:
            inr c
            mov a, c
            cpi 20
            jnz plan_slot

            ; Stationary layers only need repainting where a dirty slice
            ; touches them. A repaint can extend damage for higher layers.
            mvi a, 1
            sta overlap_only
            lxi b, 0
plan_stationary:
            lxi h, new_bands
            dad b
            mov a, m
            ora a
            jnz stationary_next
            lxi h, next
            call slot_address
            mov a, d
            ora a
            jz stationary_next
            sta plan_left + 1
            lxi h, poses
            dad b
            mov a, m
            mvi d, 1
            push b
            call plan_footprint
            pop b
            lxi h, new_bands
            dad b
            mov m, a
stationary_next:
            inr c
            mov a, c
            cpi 20
            jnz plan_stationary

            ; Reject an oversized frame before making any VRAM writes.
            lxi b, 0
check_band:
            call is_dirty
            jz check_next
            sta active_bit
            lxi h, band_costs
            dad b
            mov a, m
            cpi BAND_BUDGET - BEAM_OVERHEAD + 1
            jc check_next
            push b
            mov a, c
            rrc
            rrc
            rrc
            sta beam_low
            call plan_slices
            pop b
            jc compose_overload
            lda active_bit
            lxi h, dirty_bands
            xra m
            mov m, a
check_next:
            inr c
            mov a, c
            cpi 8
            jnz check_band
            mvi a, 32
            call set_window
schedule:
            lda dirty_bands
            ora a
            jz schedule_slices
            lxi b, 0
schedule_band:
            call is_dirty
            jz schedule_next
            sta active_bit
            mov a, c
            rrc
            rrc
            rrc
            sta beam_low
            lxi h, band_starts
            dad b
            mov a, m
            sta beam_after
            adi 18
            sta beam_deadline
            lxi h, band_costs
            dad b
            mov a, m
            adi BEAM_OVERHEAD
            sta beam_cost
            push b
            cpi 90
            jc try_coarse_band
            call beam_wait
            jmp draw_coarse_band
try_coarse_band:
            call beam_try
            ora a
            jz not_admitted
draw_coarse_band:
            lda active_bit
            call beam_draw_group
            lda active_bit
            lxi h, dirty_bands
            xra m
            mov m, a
not_admitted:
            pop b
schedule_next:
            inr c
            mov a, c
            cpi 8
            jnz schedule_band
            jmp schedule

; Reuse the band slot scans in estimate mode: no VRAM is written until
; every slice has a budget that fits its raster window.
plan_slices:
            lda beam_low
            sta split_base + 1
            mvi a, 1
            sta estimate_only
            mvi a, 8
            call set_window
            mvi a, SLICE_BUDGET + 1
            sta slice_cap + 1
plan_slice:
            mvi a, BEAM_OVERHEAD
            sta beam_cost
            lda active_bit
            call process_band
            lda beam_cost
slice_cap:
            cpi SLICE_BUDGET + 1
            jnc slice_overload
            cpi BEAM_OVERHEAD
            jz next_slice
            mov e, a
            lda beam_height
            cpi 4
            jnz slice_store_index
            mov a, e
            ori 0x80
            mov e, a
slice_store_index:
            lda beam_low
            rrc
            rrc
            mov c, a
            mvi b, 0
            lxi h, slice_costs
            dad b
            mov m, e
next_slice:
            lda beam_height
            mov e, a
            lda beam_low
            add e
            sta beam_low
            ani 31
            jnz plan_slice
            sta estimate_only
            ret
slice_overload:
            lda beam_height
            cpi 4
            jz fine_overload
split_base:
            mvi a, 0
            sta beam_low
            rrc
            rrc
            mov e, a
            mvi d, 0
            lxi h, slice_costs
            dad d
            xra a
            mvi b, 8
            call fill_bands
            mvi a, 4
            call set_window
            mvi a, FINE_BUDGET + 1
            sta slice_cap + 1
            jmp plan_slice
fine_overload:
            stc
            ret

schedule_slices:
            lxi b, 0
schedule_slice:
            lxi h, slice_costs
            dad b
            mov a, m
            ora a
            jz schedule_slice_next
            ani 0x7f
            sta beam_cost
            mvi e, 9
            ; The sign bit marks a 4-row job.
            mov a, m
            ora a
            mvi a, 8
            jp slice_window_ready
            mvi e, 8
            mvi a, 4
slice_window_ready:
            call set_window
            mov a, c
            rlc
            rlc
            sta beam_low
            mov a, c
            add a
            add c
            ora a
            rar
            adi 3
            sta beam_after
            add e
            sta beam_deadline
            push b
            call beam_wait
            pop b
            push b
            mov a, c
            ora a
            rar
            rar
            rar
            ani 7
            mov c, a
            lxi h, band_bits
            dad b
            mov a, m
            call beam_draw_slice
            pop b
schedule_slice_next:
            inr c
            mov a, c
            cpi 64
            jnz schedule_slice
            jmp commit_frame

compose_overload:
            lxi h, beam_overloads
            inr m
            ret
commit_frame:
            lxi h, next
            lxi d, old
            mvi b, 40
            call commit_bytes
            lxi h, poses
            lxi d, previous
            mvi b, 20
commit_bytes:
            mov a, m
            stax d
            inx h
            inx d
            dcr b
            jnz commit_bytes
            ret

fill_bands:
            mov m, a
            inx h
            dcr b
            jnz fill_bands
            ret

slot_address:
            dad b
            dad b
            mov e, m
            inx h
            mov d, m
            ret

is_dirty:
            lxi h, band_bits
            dad b
            lda dirty_bands
            ana m
            ret

; A = pose, E = first row, D = 0 for restore or 1 for draw.
plan_footprint:
            mov b, a
            mov c, d
            mov a, e
            sta plan_row + 1
            call row_band
            sta first_band + 1
            mov l, b
            mvi h, 0
            dad h
            lxi d, sprite_sizes
            dad d
            mov a, m
            sta plan_height + 1
            inx h
            mov a, m
            sta plan_width + 1
            dcr a
            mov d, a
            lda plan_left + 1
            add d
            sta plan_right + 1
            dcx h
plan_row:
            mvi a, 0
            add m
            dcr a
            call row_band
            sta last_band + 1
            mov d, a
first_band:
            mvi a, 0
            cmp d
            jz plan_cost
            mov a, c
            ora a
            jz plan_cost
            lda plan_row + 1
            ani 31
            mov d, a
            mvi a, 32
            sub d
            sta first_rows + 1
            call clipped_cost
            sta first_cost + 1
first_rows:
            mvi e, 0
plan_height:
            mvi a, 0
            sub e
            call clipped_cost
            jmp add_costs
plan_cost:
            mov l, b
            mvi h, 0
            dad h
            lxi d, sprite_costs
            dad d
            mvi b, 0
            dad b
            mov a, m
            sta first_cost + 1
add_costs:
            mvi b, 0
            push psw
first_cost:
            mvi e, 0
            lda first_band + 1
            mov c, a
            call add_band_cost
            mov d, a
            pop psw
            mov e, a
last_band:
            mvi a, 0
            cmp c
            mov c, a
            mov a, d
            rz
            call add_band_cost
            ora d
            ret

clipped_cost:
            mov l, a
            mvi h, 0
            lxi d, clip_row_cost
            dad d
            mov e, m
            xra a
plan_width:
            mvi d, 0
add_column_cost:
            add e
            dcr d
            jnz add_column_cost
            inr a
            ora a
            rar
            adi 2
            ret

row_band:
            ani 0xe0
            rlc
            rlc
            rlc
            ret
add_band_cost:
            lda overlap_only
            ora a
            jz extend_damage
            call is_dirty
            rz
            lxi h, band_right
            dad b
            lda plan_left + 1
            cmp m
            jc extend_damage
            jz extend_damage
            xra a
            ret
extend_damage:
            lxi h, band_left
            dad b
            lda plan_right + 1
            cmp m
            jnc damage_intersects
            lda overlap_only
            ora a
            jz damage_intersects
            ; No overlap when this is a stationary layer.
            xra a
            ret
damage_intersects:
plan_left:
            mvi a, 0
            cmp m
            jnc keep_left
            mov m, a
keep_left:
            lxi h, band_right
            dad b
plan_right:
            mvi a, 0
            cmp m
            jc keep_right
            mov m, a
keep_right:
            lxi h, band_costs
            dad b
            mov a, e
            add m
            jnc store_cost
            mvi a, 255
store_cost:
            mov m, a
            lxi h, band_bits
            dad b
            mov a, m
            ret

.global beam_height
set_window:
            sta beam_height
            sta clip_window_height + 1
            inr a
            sta clip_window_limit + 1
            ret

; A = source height, E = first row. Return intersected height and start in
; A and E, with Z for an empty intersection. The top edge may be at 256.
clip_span:
            mov d, a
            lda beam_low
            cmp e
            jc clip_window
            sub e
            cmp d
            jnc empty_slice
            mov e, a
            mov a, d
            sub e
            mov d, a
            lda beam_low
            mov e, a
clip_window:
            lda beam_low
            sub e
clip_window_height:
            adi 32
clip_window_limit:
            cpi 33
            jnc empty_slice
            ora a
            rz
            cmp d
            rc
            mov a, d
            ora a
            ret
empty_slice:
            xra a
            ret

.global beam_draw_group, beam_draw_slice
beam_draw_group:
            jmp process_band
beam_draw_slice:
            jmp process_band
process_band:
            sta group_mask + 1
            sta draw_mask + 1
            lxi b, 0
erase_slots:
            lxi h, old_bands
            dad b
group_mask:
            mvi a, 0
            ana m
            jz erase_next
            push b
            lxi h, previous
            dad b
            mov l, m
            mvi h, 0
            dad h
            lxi d, sprite_sizes
            dad d
            mov a, m
            sta rows
            inx h
            mov a, m
            sta columns
            lxi h, old
            dad b
            dad b
            mov e, m
            inx h
            mov h, m
            mov l, e
            mov a, l
            ani 0xfe
            mov e, a
            lda rows
            inr a
            add l
            ani 0xfe
            sub e
            call clip_span
            jz erase_done
            sta rows
            mov l, e
            lda estimate_only
            ora a
            jnz estimate_erase
            call restore
            jmp erase_done
estimate_erase:
            lda columns
            dcr a
            add a
            add a
            mov e, a
            lda rows
            ora a
            rar
            dcr a
            add e
            mov e, a
            mvi d, 0
            lxi h, slice_restore_cost
            dad d
            mov a, m
            call add_slice_cost
erase_done:
            pop b
erase_next:
            inr c
            mov a, c
            cpi 20
            jnz erase_slots
            lxi b, 0
paint_slots:
            lxi h, new_bands
            dad b
draw_mask:
            mvi a, 0
            ana m
            jz paint_next
            push b
            lxi h, poses
            dad b
            mov a, m
            sta sprite_index
            lxi h, next
            dad b
            dad b
            mov e, m
            inx h
            mov h, m
            mov l, e
            push h
            mov c, l
            lda sprite_index
            mov l, a
            mvi h, 0
            dad h
            lxi d, sprite_sizes
            dad d
            mov e, c
            mov a, m
            call clip_span
            jz paint_empty
            cmp m
            mov c, a
            jnz paint_clipped
            lda estimate_only
            ora a
            jnz estimate_paint
            pop h
            call draw_actor
            jmp paint_done
estimate_paint:
            lda sprite_index
            mov l, a
            mvi h, 0
            dad h
            lxi d, sprite_costs + 1
            dad d
            mov a, m
            jmp estimate_add_paint
paint_clipped:
            lda estimate_only
            ora a
            jnz estimate_clipped
            pop h
            mov a, c
            call draw_actor_clipped
            jmp paint_done
estimate_clipped:
            inx h
            mov a, m
            sta plan_width + 1
            mov a, c
            call clipped_cost
estimate_add_paint:
            call add_slice_cost
paint_empty:
            pop h
paint_done:
            pop b
paint_next:
            inr c
            mov a, c
            cpi 20
            jnz paint_slots
            ret

add_slice_cost:
            lxi h, beam_cost
            add m
            jnc store_slice_cost
            mvi a, 255
store_slice_cost:
            mov m, a
            ret

; Prefix offsets in each column let the stack jump straight to the slice.
draw_actor_clipped:
            mov b, a
            mov c, l
            mov l, e
            shld clip_screen + 1
            mov a, e
            sta clip_reset_y + 1
            sub c
            mov c, a
            lda sprite_index
            mov l, a
            mvi h, 0
            dad h
            lxi d, sprite_sizes
            dad d
            mov a, m
            ora a
            rar
            sta clip_column_end + 1
            cma
            sta clip_prefix_base + 1
            inx h
            mov a, m
            sta clip_width + 1
            cma
            adi 33
            sta clip_plane_step + 1
            mov a, c
            ani 1
            sta clip_head + 1
            sta clip_head_prefix + 1
            mov a, c
            ora a
            rar
            sta clip_column_start + 1
            mov a, b
            add c
            mov d, a
            ani 1
            sta clip_tail + 1
            mov a, d
            ora a
            rar
            mov d, a
            mov a, c
            inr a
            ora a
            rar
            mov e, a
            mov a, d
            sub e
            mov l, a
            mvi h, 0
            dad h
            lxi d, clip_pairs
            dad d
            mov a, m
            sta clip_pair_jump + 1
            inx h
            mov a, m
            sta clip_pair_jump + 2
            lda sprite_index
            mov l, a
            mvi h, 0
            dad h
            dad h
            lxi d, sprite_table
            dad d
            mov a, m
            sta clip_source + 1
            inx h
            mov a, m
            sta clip_source + 2
            inx h
            mov e, m
            inx h
            mov d, m
            xchg
            shld clip_shape + 1
            lxi h, 0
            dad sp
            shld restore_stack + 1
            mvi a, 4
            sta clip_planes + 1
            lda sprite_index
            cpi EFFECTS_START
            mvi a, RAM_DISK_S3
            jc clip_bank_ready
            mvi a, RAM_DISK_S2
clip_bank_ready:
            di
            RAM_DISK_ON_BANK()
clip_plane:
clip_width:
            mvi a, 0
            sta clip_columns + 1
clip_shape:
            lxi h, 0
            shld clip_column + 1
clip_next_column:
clip_column:
            lxi h, 0
            mov e, m
            inx h
            mov d, m
            inx h
            shld clip_column + 1
            xchg
clip_prefix_base:
            lxi d, -1
            dad d
            shld clip_meta_start + 1
clip_column_end:
            lxi d, 0
            dad d
            mov a, m
            rrc
            mov e, a
clip_source:
            lxi h, 0
            shld clip_current_source + 1
            dad d
            shld clip_source + 1
clip_meta_start:
            lxi h, 0
clip_column_start:
            lxi d, 0
            dad d
            shld clip_metadata + 1
clip_head_prefix:
            mvi a, 0
            ana m
            add a
            add a
            mov e, a
            mov a, m
            ani 0xfc
            add e
            rrc
            mov e, a
clip_current_source:
            lxi h, 0
            dad d
            ; Seed BC from the preceding word so an empty slice is IRQ-safe.
            dcx h
            dcx h
            di
            sphl
            ei
            pop b
clip_metadata:
            lxi d, 0
clip_screen:
            lxi h, 0
clip_head:
            mvi a, 0
            ora a
            jz clip_pair_jump
            ldax d
            ani 2
            jz clip_head_skip
            ei
            pop b
            mov a, m
            ana c
            ora b
            mov m, a
clip_head_skip:
            inx d
            inr l
clip_pair_jump:
            jmp 0
clip_pairs_done:
clip_tail:
            mvi a, 0
            ora a
            jz clip_column_done
            ldax d
            rrc
            jnc clip_column_done
            ei
            pop b
            mov a, m
            ana c
            ora b
            mov m, a
clip_column_done:
clip_reset_y:
            mvi l, 0
            inr h
            shld clip_screen + 1
clip_columns:
            mvi a, 0
            dcr a
            sta clip_columns + 1
            jnz clip_next_column
clip_planes:
            mvi a, 0
            dcr a
            sta clip_planes + 1
            jz finish_blit
            mov a, h
clip_plane_step:
            adi 0
            mov h, a
            shld clip_screen + 1
            jmp clip_plane

.global beam_hud
beam_hud:
            mvi a, 18
            sta beam_cost
            mvi a, 15
            sta beam_after
            mvi a, 106
            sta beam_deadline
            jmp beam_wait

.global beam_low, beam_cost, beam_after, beam_deadline, beam_overloads, band_costs
band_bits:      .byte 1, 2, 4, 8, 16, 32, 64, 128
band_starts:    .byte 3, 15, 27, 39, 51, 63, 75, 87
band_costs:     .byte 0, 0, 0, 0, 0, 0, 0, 0
band_right:     .storage 8
band_left:      .storage 8
old_bands:      .storage 20
new_bands:      .storage 20
dirty_bands:    .byte 0
slot_changed:   .byte 0
erase_mask:     .byte 0
draw_mask_plan: .byte 0
active_bit:     .byte 0
overlap_only:   .byte 0
estimate_only:  .byte 0
slice_costs:    .storage 64
beam_low:       .byte 0
beam_height:    .byte 32
beam_after:     .byte 0
beam_deadline:  .byte 0
beam_cost:      .byte 0
beam_overloads: .byte 0
