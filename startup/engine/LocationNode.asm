; At the pinned 69914 call site RBX still holds the locked list node.
; Copy the original fifth argument and pass RBX and caller PC separately.
option casemap:none
extern ObserveLocation:proc
.code
LocationNode proc frame
    sub rsp, 38h
    .allocstack 38h
    .endprolog
    mov al, [rsp+60h]
    mov [rsp+20h], al
    mov [rsp+28h], rbx
    mov rax, [rsp+38h]
    mov [rsp+30h], rax
    call ObserveLocation
    add rsp, 38h
    ret
LocationNode endp
end
