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
end
