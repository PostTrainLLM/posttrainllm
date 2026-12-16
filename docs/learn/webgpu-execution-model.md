---
title: WebGPU compute in WGSL — memory layout and concurrency
description: Trace a 256×256 matrix multiply through WGSL buffers, workgroups and barriers. Compare WebGPU and WebAssembly in your browser.
---

# WebGPU compute in WGSL — memory layout and concurrency

In our matrix multiplication shader, a **16×16 workgroup** computes a **64×64 output tile**.
Each of its 256 invocations writes a different 4×4 block. These writes can run concurrently
because their addresses never overlap. Two barriers per K tile protect the shared inputs.

[Run the WebGPU matrix benchmark](https://posttrainllm.com/playground#bench). On a first visit, choose **Just explore**,
then **Run WebGPU benchmark**. It uses local matrices and WebAssembly (WASM). You can do the
address calculation below without a GPU or a model.

## Trace one output address

Find `blocked4` in the **size 256** row. This is the
[blocked WGSL shader](https://github.com/PostTrainLLM/posttrainllm/blob/7bf140cea77dd0f9d817d34c708b744fb87b6697/webgpu/matmul_blocked.wgsl#L22-L59).
Its [WebGPU host code](https://github.com/PostTrainLLM/posttrainllm/blob/7bf140cea77dd0f9d817d34c708b744fb87b6697/webgpu/kernels.ts#L412-L466)
binds row-major `f32` arrays A, B and C at slots 0, 1 and 2. A has M rows and K columns,
B has K rows and N columns, and C has M rows and N columns. Slot 3 holds four `u32` values
in a 16-byte uniform buffer, with M, K, N and padding at byte offsets 0, 4, 8 and 12.

```js
const M = 256, K = 256, N = 256;
const dims = new Uint32Array([M, K, N, 0]);
const row = 1 * 64 + 2 * 4;
const col = 2 * 64 + 3 * 4;
const index = row * dims[2] + col;
console.log(row, col, index, index * 4);
```

**Predict the first write.** This kernel maps workgroup `(1, 2)` to row tile 1 and column
tile 2. Local invocation `(2, 3)` starts two blocks down and three across. The snippet
prints `72 140 18572 74288`. Each `f32` occupies four bytes, so C[72, 140] starts at
byte 74,288 **relative to the start of C**. Change the local column from 3 to 4 and
the first write moves 16 bytes. Other types can have different
[alignment and stride](https://www.w3.org/TR/WGSL/#alignment-and-size).

The host dispatches `ceil(M/64) × ceil(N/64)` workgroups, here a 4×4 grid. Each walks 16 slices of K. Its
[inner loop](https://github.com/PostTrainLLM/posttrainllm/blob/7bf140cea77dd0f9d817d34c708b744fb87b6697/webgpu/matmul_blocked.wgsl#L66-L143)
loads a 64×16 tile of A and a 16×64 tile of B into two 4 KiB workgroup arrays.
The first `workgroupBarrier()` makes the shared writes visible to the group. The second prevents the next
slice from overwriting data another invocation still needs. Both barriers must be
reached in uniform control flow. At an edge, the shader substitutes zeros for missing
inputs and guards the final stores.

**Read the result.** The initial 384×384 parity check compares a separate kernel with
WASM. In the sweep, compare the `naive` and `blocked4` times at 256 and 512. Lower is
faster. The row reports a shared parity result for several variants, including
`blocked4`. Check it before interpreting the timings. The 1024 and 2048 rows skip
parity. Times include readback and depend on your device.

## The six nouns

1. **Adapter / Device / Queue.** An *adapter* represents a GPU implementation. A *device* gives you
   access to its resources. Record commands and submit them with `queue.submit()`.
2. **Compute pipeline.** A compiled WGSL `@compute` entry point plus its layout. It says "run *this*
   shader function over a grid."
3. **Dispatch.** `dispatchWorkgroups(gx, gy, gz)` launches a 3-D grid of **workgroups**. This is how
   you say "do this kernel that many times." The grid size is *your* tiling decision.
4. **Workgroup.** One cell of the dispatch grid. It is a group of **invocations** that may run concurrently,
   can share **workgroup memory**, and can synchronize with `workgroupBarrier()`. Declared in the
   shader with `@workgroup_size(x, y, z)`.
5. **Invocation.** One thread running the shader once. It knows its position via built-ins:
   `@builtin(global_invocation_id)` (where am I in the whole grid), `@builtin(local_invocation_id)`
   (where am I in my workgroup). Map these to the output element(s) this thread is responsible for.
6. **Bind group.** The shader's argument list: the buffers (and textures/samplers) it reads and
   writes, declared as `@group(g) @binding(b) var<...>`. You bind concrete GPU buffers to those slots
   before dispatch.

## The one rule + the memory hierarchy

A [workgroup barrier](https://www.w3.org/TR/WGSL/#workgroupBarrier-builtin) coordinates
invocations in one group. Workgroups have no guaranteed execution order or dispatch-wide
barrier. They can share [atomic counters](https://www.w3.org/TR/WGSL/#atomic-builtin-functions)
in storage, but an atomic increment alone does not order unrelated writes. If a phase needs
every group's completed output, put that phase in a later dispatch.

- **Function variables** hold per-invocation values. The compiler decides which fit in registers.
- **Workgroup memory** (`var<workgroup>`) holds scratch data shared within a group.
- **Storage buffers** (`var<storage, read>` or `var<storage, read_write>`) carry inputs and outputs across groups.

The host binding type for `var<storage, read>` is `read-only-storage`. In a
[previous vec4 experiment](../guides/study_guide.md#9-vec4-loads--and-why-the-standalone-benchmark-lied),
a mismatch on Apple hardware went undetected and training loss reached 88.67.
That observation was specific to the tested stack. Check both validation errors and numerical parity.

## How our shaders map onto it

**Blocked matrix multiplication.** At each inner K step, an invocation reads four values from
each shared tile. Those eight scalar reads supply the 16 multiply-adds for its 4×4 output.
The [4×4 and 8×8 comparison](../guides/study_guide.md#8-the-blocked-44-matmul-kernel)
shows why more accumulators can hurt performance.

**`webgpu/attention_fa2.wgsl`** (the [§7](../guides/study_guide.md#7-flash-attention-2-in-wgsl--what-shipped-and-why) / [online-softmax](../performance/online_softmax_in_attention.md) walkthrough):
- One **workgroup per `(batch, head, Q-tile)`**. The 16 invocations cooperatively load the Q-tile into
  workgroup memory once, then **stream K/V in blocks**, maintaining the online-softmax running state
  `(m, l, O)` and merging each block — never materializing the `[B,H,T,T]` matrix.
- The [backward pass](https://github.com/PostTrainLLM/posttrainllm/blob/7bf140cea77dd0f9d817d34c708b744fb87b6697/webgpu/ops.ts#L1537-L1561)
  uses `attn_dscores_fa2` and `attn_dv_fa2` when it has the saved per-row value `L = m + log(l)`.
  Otherwise it uses `attn_dscores` and `attn_dv`.

## Explaining it to another engineer (the 30-second version)

In this kernel, a dispatch divides the output into tiles. Each workgroup loads inputs into shared memory,
then its invocations reuse those inputs to compute disjoint outputs. A barrier keeps the
group together at each handoff. The buffer layout tells you which bytes an invocation
owns, and the parity check tells you whether the kernel agrees with a reference.

## References

- Canonical: [WebGPU Fundamentals](https://webgpufundamentals.org/), [WebGPU spec](https://www.w3.org/TR/webgpu/), [WGSL spec](https://www.w3.org/TR/WGSL/).
- Our kernels: `webgpu/matmul_blocked.wgsl`, `webgpu/attention_fa2.wgsl` (FA2 forward), `webgpu/train.wgsl` (attention gradients).
- Host setup and deployment: [Memory64](../guides/study_guide.md#4-the-memory64--sharedarraybuffer--memorygrow-race) and [Cloudflare Pages](../guides/study_guide.md#11-astro--cloudflare-pages-deployment).
- Where optimization ends and math begins: [essential-vs-optimization.md](./essential-vs-optimization.md).
