; The original getter clears bit zero of a pointer and changes RAX and
; flags only. Leave all unrelated call sites on that same getter.
option casemap:none
extern OarNameNative:qword
extern OarNameReturn:qword
extern OarSelectPrefix:proc
.code

nameLoop macro member, index, source, path, lengthReg
    public OarEntry&member
    public OarSearch&member
    public OarResume&member
OarEntry&member proc
    mov rax,[rsp]
    cmp rax,OarNameReturn
    je OarSearch&member
    jmp qword ptr [OarNameNative]
OarEntry&member endp

OarSearch&member proc frame
    sub rsp,0c8h
    .allocstack 0c8h
    .endprolog
    mov [rsp+30h],rcx
    mov [rsp+38h],rdx
    mov [rsp+40h],r8
    mov [rsp+48h],r9
    mov [rsp+50h],r10
    mov [rsp+58h],r11
    movaps [rsp+60h],xmm0
    movaps [rsp+70h],xmm1
    movaps [rsp+80h],xmm2
    movaps [rsp+90h],xmm3
    movaps [rsp+0a0h],xmm4
    movaps [rsp+0b0h],xmm5
    mov [rsp+20h],index
    lea rdx,[source+30h]
    mov r8,path
    mov r9,lengthReg
    call OarSelectPrefix
OarResume&member label byte
    movaps xmm5,[rsp+0b0h]
    movaps xmm4,[rsp+0a0h]
    movaps xmm3,[rsp+90h]
    movaps xmm2,[rsp+80h]
    movaps xmm1,[rsp+70h]
    movaps xmm0,[rsp+60h]
    mov r11,[rsp+58h]
    mov r10,[rsp+50h]
    mov r9,[rsp+48h]
    mov r8,[rsp+40h]
    mov rdx,[rsp+38h]
    mov rcx,[rsp+30h]
    ; Nonzero advances are legal only from index zero. Set the whole
    ; zero-extended index and use the selected element for the pure getter.
    test eax,eax
    jz @F
    mov eax,eax  ; uint32_t return values have unspecified high bits
    mov index,rax
    mov rax,[rcx+rax*8]
    and rax,-2
    add rsp,0c8h
    ret
@@:
    add rsp,0c8h
    jmp qword ptr [OarNameNative]
OarSearch&member endp
endm
nameLoop BX, rbx, rdx, r15, rdi
nameLoop DI, rdi, rbx, r14, rsi
nameLoop BX_R14, rbx, rdx, r14, rdi
nameLoop DI_RDX, rdi, rdx, rsi, rbx

; AVX2, called only for a private, terminated query with at least 64
; nonzero bytes. rcx = tagged slots, edx = exclusive bound, r8 = query.
; As in a vectorized strcmp, read only within the same accessible page.
; A NUL anywhere in the first block necessarily makes it unequal. Never
; look at the next slot before ruling out the current one.
public OarBlockPrefix
OarBlockPrefix proc
    vmovdqu ymm0,ymmword ptr [r8]
    vmovdqu ymm1,ymmword ptr [r8+32]
    xor eax,eax
blockLoop:
    cmp eax,edx
    jae blockDone
    mov r9,[rcx+rax*8]
    and r9,-2
    jz blockInvalid
    mov r10d,r9d
    and r10d,4095
    cmp r10d,4032
    ja blockNarrow
    vpcmpeqb ymm2,ymm0,[r9]
    vpcmpeqb ymm3,ymm1,[r9+32]
    vpand ymm2,ymm2,ymm3
    vpmovmskb r10d,ymm2
    cmp r10d,-1
    jne blockNext
    mov r10d,64
    jmp blockTail
blockNarrow:
    xor r10d,r10d
blockTail:
    mov r11b,[r8+r10]
    cmp r11b,[r9+r10]
    jne blockNext
    test r11b,r11b
    je blockDone
    inc r10d
    jmp blockTail
blockNext:
    inc eax
    jmp blockLoop
blockInvalid:
    mov eax,-1
blockDone:
    vzeroupper
    ret
OarBlockPrefix endp
end
