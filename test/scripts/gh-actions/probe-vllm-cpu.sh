#!/usr/bin/env bash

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

set -euo pipefail

# Match the v0.31.0 workload from opendatahub-io/kserve#2237.
image=vllm/vllm-openai-cpu@sha256:495c84fe30f3572b83a78100a1e8ba423dbb77fc532ecefebe114e6b77327bd9
probe="$(dirname "$(realpath "$0")")/probe-vllm-cpu.py"

# Each process needs a cold cache. Triton 3.8.0 reuses kernels across CPU features.
run_probe() {
    docker run --rm --init --network none --read-only --tmpfs /tmp:exec --ulimit core=0 \
        --user 1000:1000 -e USER=nonroot -e HOME=/tmp \
        --mount "type=bind,src=$probe,dst=/probe.py,readonly" \
        --entrypoint python3 "$image" -u -X faulthandler /probe.py "$@"
}

echo "Testing $image"
status=0
for kernel in vector sampler; do
    stock=0
    control=0
    echo "Running $kernel"
    run_probe "$kernel" || stock=$?
    run_probe "$kernel" --no-avx512 || control=$?
    echo "kernel=$kernel stock=$stock no-avx512=$control"
    if (( stock != 0 )); then
        status=$stock
    elif (( control != 0 )); then
        status=$control
    fi
done
exit "$status"
