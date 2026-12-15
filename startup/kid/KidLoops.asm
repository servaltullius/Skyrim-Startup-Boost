; In the 19 fingerprinted KID loops RSI is the current std::string.
; Entered by JMP with aligned RSP, not CALL. Supply the native loop PC
; as the unwind return address, then reserve 32 home bytes + 8 alignment.
; Discard both on normal exit and JMP (no synthetic RET on a shadow stack).
; Keep all nonvolatiles except RBX (the original first iterator).
option casemap:none
extern KidSelect:proc
extern KidObserve:proc
extern KidResume:qword
extern KidAdvance:qword

loopStub macro n
.code
select&n proc frame
    push qword ptr [KidResume + 8*n]
    sub rsp, 28h
    .allocstack 28h
    .endprolog
    mov rcx, rsi
    call KidSelect
    mov rbx, rax
    add rsp, 30h
    jmp qword ptr [KidResume + 8*n]
select&n endp
observe&n proc frame
    ; Past the patched increment: E9 looks like a tail epilogue to v1 unwind.
    mov r11, qword ptr [KidResume + 8*n]
    lea r11, [r11 + 10dh + 9 - 7]
    push r11
    sub rsp, 28h
    .allocstack 28h
    .endprolog
    mov rcx, rbx
    call KidObserve
    nop ; keep the return PC outside the tail jump epilogue
    add rsp, 30h
    jmp qword ptr [KidAdvance + 8*n]
observe&n endp
.const
    dq select&n, observe&n
endm

.const
public KidLoops
KidLoops label qword
irp id, <0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18>
    loopStub id
endm
end
