; Test-only Win64 forwarding cost. No self-modification or SKSE dependency.
EXTERN sliced32:QWORD
EXTERN sliced64:QWORD

.code
ALIGN 16
relay32 PROC
    jmp NEAR PTR forward32
relay32 ENDP
ALIGN 16
relay64 PROC
    jmp NEAR PTR forward64
relay64 ENDP
ALIGN 16
forward32:
    jmp QWORD PTR [sliced32]
ALIGN 16
forward64:
    jmp QWORD PTR [sliced64]
END
