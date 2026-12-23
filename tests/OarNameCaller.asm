option casemap:none
extern OarEntryBX:proc
extern OarEntryDI:proc
extern OarEntryBX_R14:proc
extern OarEntryDI_RDX:proc
.code
RawName proc
    mov rax,[rcx]
    and rax,-2
    ret
RawName endp

WipeVolatile proc
    xor ecx,ecx
    xor edx,edx
    xor r8d,r8d
    xor r9d,r9d
    xor r10d,r10d
    xor r11d,r11d
    pxor xmm0,xmm0
    pxor xmm1,xmm1
    pxor xmm2,xmm2
    pxor xmm3,xmm3
    pxor xmm4,xmm4
    pxor xmm5,xmm5
    ret
WipeVolatile endp

runTest macro member, destination
    public Return&member
Run&member proc frame
    push r12
    .pushreg r12
    push rbx
    .pushreg rbx
    push rsi
    .pushreg rsi
    push rdi
    .pushreg rdi
    push r14
    .pushreg r14
    push r15
    .pushreg r15
    sub rsp,28h
    .allocstack 28h
    .endprolog
    mov r12,rcx
    mov rcx,[r12]
    mov rdx,[r12+8]
    mov r8,[r12+10h]
    mov r9,[r12+18h]
    mov r10,[r12+20h]
    mov r11,[r12+28h]
    mov rbx,[r12+30h]
    mov rsi,[r12+38h]
    mov rdi,[r12+40h]
    mov r14,[r12+48h]
    mov r15,[r12+50h]
    movups xmm0,[r12+58h]
    movups xmm1,[r12+68h]
    movups xmm2,[r12+78h]
    movups xmm3,[r12+88h]
    movups xmm4,[r12+98h]
    movups xmm5,[r12+0a8h]
    call destination
Return&member label byte
    mov [r12],rcx
    mov [r12+8],rdx
    mov [r12+10h],r8
    mov [r12+18h],r9
    mov [r12+20h],r10
    mov [r12+28h],r11
    mov [r12+30h],rbx
    mov [r12+38h],rsi
    mov [r12+40h],rdi
    mov [r12+48h],r14
    mov [r12+50h],r15
    movups [r12+58h],xmm0
    movups [r12+68h],xmm1
    movups [r12+78h],xmm2
    movups [r12+88h],xmm3
    movups [r12+98h],xmm4
    movups [r12+0a8h],xmm5
    add rsp,28h
    pop r15
    pop r14
    pop rdi
    pop rsi
    pop rbx
    pop r12
    ret
Run&member endp
endm
runTest BX, OarEntryBX
runTest DI, OarEntryDI
runTest BX_R14, OarEntryBX_R14
runTest DI_RDX, OarEntryDI_RDX
runTest Attached, RawName
end
