# Copyright 2026 The KServe Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Check the Triton CPU target in the xKS vLLM image (triton-lang/triton-cpu#349)."""

import argparse

import torch
import triton
import triton.language as tl
from triton._C.libtriton import cpu


@triton.jit
def double_values(src, dst, size: tl.constexpr):
    indices = tl.arange(0, size)
    tl.store(dst + indices, tl.load(src + indices) * 2)


def disable_avx512():
    # Limit the workaround in vllm-project/vllm#74007 to this control process.
    set_host_target = cpu.llvm.set_host_target

    def set_target(module):
        set_host_target(module)
        for function in list(module.get_functions()):
            if not function.is_declaration():
                function.add_fn_target_feature("-avx512f")

    cpu.llvm.set_host_target = set_target


def check_sampler():
    from vllm.v1.worker.gpu.sample.gumbel import gumbel_sample

    # Replay the CPU V2 dummy sampler's shapes, strides and dtypes from OPT-125M.
    logits = torch.zeros((128, 50304), dtype=torch.float16)[:, :50272]
    logits[:, 47] = 1000
    print("Calling vLLM gumbel_sample", flush=True)
    sampled = gumbel_sample(
        logits,
        torch.arange(128, dtype=torch.int32),
        torch.ones(128),
        torch.zeros(128, dtype=torch.int64),
        torch.zeros(128, dtype=torch.int64),
        apply_temperature=False,
        is_drafting=False,
    )
    torch.testing.assert_close(sampled, torch.full_like(sampled, 47))
    print("Verified all 128 sampled tokens", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", choices=["vector", "sampler"])
    parser.add_argument("--no-avx512", action="store_true")
    args = parser.parse_args()
    features = cpu.llvm.get_cpu_features()
    print(
        f"triton={triton.__version__} cpu={cpu.llvm.get_cpu_name()} "
        f"avx512f={'avx512f' in features} disable_avx512={args.no_avx512}",
        flush=True,
    )
    if args.no_avx512:
        disable_avx512()
    if args.kernel == "sampler":
        check_sampler()
        return
    src = torch.arange(1024, dtype=torch.float32)
    dst = torch.empty_like(src)
    kernel = double_values.warmup(src, dst, size=1024, grid=(1,))
    print(f"zmm={'zmm' in kernel.asm['asm']}", flush=True)
    double_values[(1,)](src, dst, size=1024)
    torch.testing.assert_close(dst, src * 2, rtol=0, atol=0)
    print("Verified 1024 results")


if __name__ == "__main__":
    main()
