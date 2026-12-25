; Something small for nasm to assemble: gcc links it, and it calls C
bits 32
extern printf
global main

section .rodata
text:	db "assembled here: %d", 10, 0

section .text
main:
	push ebp
	mov ebp, esp
	mov eax, 6
	imul eax, eax, 7
	push eax
	push dword text
	call printf
	xor eax, eax
	leave
	ret

section .note.GNU-stack noalloc noexec nowrite progbits
