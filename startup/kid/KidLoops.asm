; In the 19 fingerprinted KID loops RSI is the current std::string.
; The frame is aligned and contains the home area for memchr/memcmp and
; AddDependency. No volatile register or flags live across either boundary.
; Keep all nonvolatiles except RBX (the original first iterator).
option casemap:none
extern KidSelect:proc
extern KidObserve:proc
extern KidResume:qword
extern KidAdvance:qword

loopStub macro n
.code
select&n proc
    mov rcx, rsi
    call KidSelect
    mov rbx, rax
    jmp qword ptr [KidResume + 8*n]
select&n endp
observe&n proc
    mov rcx, rbx
    call KidObserve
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
