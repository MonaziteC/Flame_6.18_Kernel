// SPDX-License-Identifier: BSD-3-Clause
#pragma once
// Only compiled into the standalone root-only, in-process C2 proof executable.
// Never into the production service; no HIDL registration or public codec trait.
bool flameC2AcceptNativeProof(const char* bootId,const char* kernelRelease,
                              const char* videoNode,const char* profile,const char* proofPath);
bool flameC2PostReleaseReady(const char* bootId,const char* kernelRelease,
                             const char* videoNode,const char* profile);
