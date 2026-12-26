; BC indexes the 20 slots. Save changed rectangles on the normal stack
; (address, size, index), below the SP saved by the RAM-disk routines.
compose:
            lxi b, 255
            push b
            inr c
            lxi h, 0
            shld damage
compare_slot:
            lxi h, old
            dad b
            dad b
            mov e, m
            inx h
            mov d, m
            lxi h, next
            dad b
            dad b
            mov a, e
            cmp m
            jnz changed_slot
            inx h
            mov a, d
            cmp m
            jnz changed_slot
            ora a
            jz compare_next
            lxi h, poses
            dad b
            mov a, m
            lxi h, previous
            dad b
            cmp m
            jz compare_next
changed_slot:
            push d
            lxi h, previous
            dad b
            mov a, m
            mvi m, 255
            mov h, a
            mov a, d
            ora a
            jz new_slot
            mov a, h
            call sprite_size
            push h
            push b
            call set_size
            call slot_bands
            call mark_damage
            xchg
            call restore
            pop b
            push b
            jmp compare_next
new_slot:
            push d
            push b
compare_next:
            inr c
            mov a, c
            cpi 20
            jnz compare_slot
            pop b
            mov a, c
            cpi 255
            rz
            push b

; Draw in layer order. A redraw may itself cover a stationary higher layer.
            lxi b, 0
draw_slot:
            lxi h, next
            dad b
            dad b
            mov e, m
            inx h
            mov d, m
            mov a, d
            ora a
            jz draw_next
            push b
            lxi h, previous
            dad b
            mov a, m
            push psw
            call slot_bands
            pop psw
            cpi 255
            jz redraw
            lhld damage
            mov a, h
            ana b
            jz draw_skip
            mov a, l
            ana c
            jz draw_skip
redraw:
            call mark_damage
            pop b
            push b
            lxi h, poses
            dad b
            mov a, m
            sta sprite_index
            lxi h, previous
            dad b
            mov m, a
            xchg
            call draw_actor
draw_skip:
            pop b
draw_next:
            inr c
            mov a, c
            cpi 20
            jnz draw_slot

; Consume the dirty list in reverse. Commit the new address, then transfer
; either one union rectangle or both disjoint rectangles from bank 1.
present_slot:
            pop b
            mov a, c
            cpi 255
            rz
            pop h
            shld old_size
            pop h
            shld old_addr
            lxi h, next
            dad b
            dad b
            mov e, m
            inx h
            mov d, m
            lxi h, old
            dad b
            dad b
            mov m, e
            inx h
            mov m, d
            mov a, d
            ora a
            jz removed_slot
            lxi h, poses
            dad b
            mov a, m
            call sprite_size
            shld new_size
            xchg
            shld new_addr
            lda old_addr + 1
            ora a
            jz present_new
            mov b, a
            mov c, h
            lda old_size + 1
            mov e, a
            call axis_span
            jz separate_slots
            sta columns
            mov a, b
            sta union_left
            lda old_addr
            mov b, a
            lda new_addr
            mov c, a
            lda old_size
            mov e, a
            lda new_size
            mov d, a
            call axis_span
            jz separate_slots
            inr a
            ani 254
            sta rows
            lda union_left
            mov h, a
            mov l, b
            call blit
            jmp present_slot
removed_slot:
            call present_old
            jmp present_slot
separate_slots:
            call present_old
present_new:
            lhld new_size
            call set_size
            lhld new_addr
            call blit
            jmp present_slot
present_old:
            lhld old_size
            call set_size
            lhld old_addr
            jmp blit

; Starts B,C and lengths E,D. Return minimum in B, span in A or Z
; for disjoint intervals. Compare distances so neither endpoint wraps.
axis_span:
            mov a, c
            sub b
            jnc span_ordered
            mov b, c
            cma
            inr a
            mov c, d
            mov d, e
            mov e, c
span_ordered:
            cmp e
            jnc span_empty
            add d
            cmp e
            jnc span_result
            mov a, e
span_result:
            ora a
            ret
span_empty:
            xra a
            ret

; Pose A -> width H and height L. Preserve screen address DE.
sprite_size:
            mov l, a
            mvi h, 0
            dad h
            push d
            lxi d, sprite_sizes
            dad d
            mov a, m
            inx h
            mov h, m
            mov l, a
            pop d
            ret
set_size:
            mov a, h
            sta columns
            mov a, l
            sta rows
            ret

; DE -> conservative 32-pixel X/Y bands in B/C for up to 24x24.
slot_bands:
            mov a, d
            ani 31
            mov c, a
            mvi b, 0
            lxi h, bands
            dad b
            mov a, m
            mov b, a
            mov a, e
            rrc
            rrc
            rrc
            ani 31
            mov l, a
            mvi h, 0
            push d
            lxi d, bands
            dad d
            mov c, m
            pop d
            ret
mark_damage:
            lhld damage
            mov a, h
            ora b
            mov h, a
            mov a, l
            ora c
            mov l, a
            shld damage
            ret
bands:
            .byte 1,3,3,3, 2,6,6,6, 4,12,12,12, 8,24,24,24
            .byte 16,48,48,48, 32,96,96,96, 64,192,192,192, 128,128,128,128
damage:     .word 0
old_addr:   .word 0
old_size:   .word 0
new_addr:   .word 0
new_size:   .word 0
union_left: .byte 0
