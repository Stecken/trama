# Tiny RISC-V-like Subset

TRAMA v2.5 adds a tiny RISC-V-like structured-token layer on top of the
TestCPU demonstrator. This is not full RISC-V and not a binary instruction
decoder. It is a compatibility-shaped fixture format that lets the artifact
exercise familiar integer, memory, and branch operations through the existing
TestCPU methodology.

## Scope

Supported structured op tokens:

- `ADD rd rs1 rs2`
- `ADDI rd rs1 imm`
- `SUB rd rs1 rs2`
- `AND rd rs1 rs2`
- `OR rd rs1 rs2`
- `XOR rd rs1 rs2`
- `LW rd base offset`
- `SW rs2 base offset`
- `BEQ rs1 rs2 target`
- `BNE rs1 rs2 target`

`JAL` is intentionally deferred. Binary encodings, compressed instructions,
CSRs, privilege, traps, atomics, fences, byte lanes, and a full RISC-V memory
model are not implemented.

## Structured Token Mapping

The reference decoder maps each tiny RISC-V-like token to an existing TestCPU
operation:

- `ADD` -> `Add`
- `ADDI` -> `AddImm`
- `SUB` -> `Sub`
- `AND` -> `And`
- `OR` -> `Or`
- `XOR` -> `Xor`
- `LW` -> `Load`
- `SW` -> `Store`
- `BEQ` -> `Beq`
- `BNE` -> `Bne`

The original source opcode remains visible in `instruction_trace`. The
normalized TestCPU opcode drives execution.

## Example

`examples/tiny_riscv.trama` uses the same TestCPU MVP pipeline with an explicit
`mem0: MemoryService`. The fixture `examples/tiny_riscv.inputs.json` executes a
small arithmetic/load-store/branch program, checks final registers and memory
against the reference interpreter, and reports activity/energy per executed
instruction.

## Validation

The same validation stack applies:

- abstract TNet simulation
- reference final RegFile and MemoryService comparison
- HDL simulation/equivalence when tools are available
- Yosys synthesis when available
- local formal checks with honest `incomplete` status when obligations remain
  report-only or placeholder
- weighted activity/energy estimates in abstract units

## Obligations

- `TINY_RISCV_STRUCTURED_TOKEN_MAPPING`
- `TINY_RISCV_REFERENCE_MATCH`
- `TINY_RISCV_BINARY_ENCODING_DEFERRED`

These are report-only in v2.5. They document the mapping and claims boundary;
they do not assert full ISA correctness in SVA.

## Limitations

- Not full RISC-V.
- No binary instruction encoding or decoding.
- No ABI, ELF, assembler, linker, traps, privilege, CSR, or compressed
  instruction support.
- `JAL` and jump-and-link semantics are deferred.
- Correctness is reference/simulation-level for this subset and workload, not a
  complete formal ISA proof.
