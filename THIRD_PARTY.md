# Third-party assets

The ChatPG MIT license covers the project's own code. The Windows ZIP includes the prebuilt frontend and its dependency notices. The setup and voice features obtain the following components separately from their upstream distributions.

- Python runtime and package tooling from [uv](https://github.com/astral-sh/uv).
- [KoboldCpp](https://github.com/LostRuins/koboldcpp/releases), pinned in `scripts/release/setup.ps1`.
- [Qwen2.5-7B-Instruct GGUF](https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF), whose model page lists Apache 2.0.
- Piper voice models. The [Lessac model card](https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/lessac/medium/MODEL_CARD) links to the dataset terms. The [Northern English model card](https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_GB/northern_english_male/medium/MODEL_CARD) documents its sources and model requirements. The release ZIP excludes downloaded voices and their local configuration files.

Python packages are installed from the backend requirements. Their notices are supplied with their own distributions.
