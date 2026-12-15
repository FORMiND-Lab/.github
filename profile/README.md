<div align="center">
  <a href="https://formind.netlify.app/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/formind-wordmark-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="assets/formind-wordmark-light.svg">
      <img src="assets/formind-wordmark-light.svg" alt="FORMiND" width="320">
    </picture>
  </a>

  <h3>Formal Methods and Intelligent Design Laboratory</h3>

  <p>
    <a href="https://formind.netlify.app/"><img src="https://img.shields.io/badge/Website-formind.netlify.app-5794BA?style=flat-square&labelColor=191E2B" alt=""></a>
  </p>
</div>

---

## About Us

The **Formal Methods and Intelligent Design Laboratory (FORMiND Lab)** develops formal verification tools for hardware and applies AI to electronic design automation (EDA). We focus on solid, end-to-end advances across the hardware design and verification stack — checking equivalence across algorithmic models, RTL, and gate-level netlists, scaling multi-property bug hunting and arithmetic datapath proofs, and learning how logic circuits behave.

Led by [Dr. Min Li](https://formind.netlify.app/author/li-min-%E6%9D%8E%E6%97%BB/), FORMiND Lab is jointly affiliated with the [National EDA Innovation Center (NCTIEDA)](https://www.nctieda.com/) and the [School of Integrated Circuits at Southeast University](https://ic.seu.edu.cn/), based in Nanjing and Shenzhen, China.

## Open-Source Tools

| Project | Description |
| :--- | :--- |
| [**EquivFusion**](https://github.com/FORMiND-Lab/EquivFusion) | A CIRCT/MLIR-based toolchain unifying equivalence checking from algorithmic models (PyTorch / C++) and RTL to gate-level netlists. *(FSE 2026 Tool Demo)* |
| [**NetX**](https://github.com/FORMiND-Lab/NetX) | An agent infrastructure that helps LLMs understand gate-level hardware circuits — lifting netlists into compact, formally verified behavioral RTL. |
| [**Arisca**](https://github.com/FORMiND-Lab/arisca) | A parameterized Symbolic Computer Algebra (SCA) verification framework for gate-level arithmetic circuits including multipliers, adders, and MAC units. *(with CURE Lab, CUHK)* |

## Research Artifacts & Benchmarks

| Project | Description |
| :--- | :--- |
| [**SECL**](https://github.com/FORMiND-Lab/SECL) | Code, pretrained checkpoints, and paired AIG dataset for learning functional representations of Boolean circuits from SAT-proved signed equivalences. *(IWLS 2026)* |
| [**ReCAP**](https://github.com/FORMiND-Lab/ReCAP) | A research prototype (ABC extension) for multi-property hardware bug hunting via similarity-guided counterexample relaying. *(DATE 2027)* |
| [**BEAM**](https://github.com/FORMiND-Lab/BEAM) | The binary artifact for verifying arithmetic multipliers with symbolic computer algebra and state-aware beam search. *(DATE 2027)* |
| [**Multiplier-Benchmark**](https://github.com/FORMiND-Lab/Multiplier-Benchmark) | A collection of 64×64 arithmetic multiplier benchmarks in AIG format for evaluating logic synthesis and formal verification. *(with CURE Lab, CUHK)* |
| [**CV-FPU-FORMAL**](https://github.com/FORMiND-Lab/CV-FPU-FORMAL) | A unified Verilator co-simulation and formal verification workflow for OpenHW `cvfpu` FP32/FP16 FMA units. |

## Contact

- **Project questions & bug reports**: Please open an issue in the relevant repository.
- **Research collaboration & prospective students**: Contact **Dr. Min Li** at [`min.li@seu.edu.cn`](mailto:min.li@seu.edu.cn).
