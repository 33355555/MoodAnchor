ENTRY(wa_start)
MEMORY
{
    RESULT (rw) : ORIGIN = 0x08020000, LENGTH = 256
    SRAM (rwx)  : ORIGIN = 0x08020100, LENGTH = 0x5CF00
}
SECTIONS
{
    .result (NOLOAD) : { KEEP(*(.result)) } > RESULT
    .text : { *(.text*) *(.rodata*) } > SRAM
    .data : { *(.data*) } > SRAM
    .bss (NOLOAD) : { *(.bss*) *(COMMON) } > SRAM
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
    __replay_stack = 0x0807E000;
}
