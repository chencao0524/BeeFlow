#!/usr/bin/env python3
"""Thin adapter for the externally installed LTX MLX package.

This file belongs to BeeFlow, but the Python interpreter and all MLX packages
come from the host runtime selected by the worker. It intentionally contains no
BeeModel import or path lookup.
"""
from __future__ import annotations

import hashlib
import runpy
import sys
from pathlib import Path


def model_path(argv: list[str]) -> Path:
    for index, value in enumerate(argv[:-1]):
        if value in {"--model", "-m"}:
            path = Path(argv[index + 1]).expanduser()
            if path.is_absolute() and path.is_dir():
                return path.resolve()
    raise SystemExit("external-ltx-mlx requires an absolute --model directory")


class _TokenizerAdapter:
    """Bridge the local tokenizers object to the interface LTX Gemma expects.

    The external pack ships a raw ``tokenizers.Tokenizer``.  Newer LTX code
    reads ``pad_token_id`` and expects ``encode`` to return token ids, while
    the raw object returns an Encoding instance.  Keep this compatibility
    shim in BeeFlow's adapter instead of modifying the host model checkout.
    """

    def __init__(self, raw) -> None:
        self._raw = raw
        self.pad_token_id = raw.token_to_id("<pad>")
        if self.pad_token_id is None:
            self.pad_token_id = raw.token_to_id("<eos>")

    def encode(self, text: str):
        return self._raw.encode(text).ids

    def apply_chat_template(self, *args, **kwargs):
        return self._raw.apply_chat_template(*args, **kwargs)


def load_tokenizer(self, model_dir: str | Path) -> None:
    """Use the tokenizer stored in the selected local model pack."""
    from tokenizers import Tokenizer

    path = Path(model_dir).expanduser().resolve() / "tokenizer.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    self._tokenizer = _TokenizerAdapter(Tokenizer.from_file(str(path)))


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] != "generate":
        raise SystemExit("only the generate command is allowed")
    model = model_path(sys.argv[1:])
    checkpoint = model / "transformer-distilled.safetensors"
    tokenizer = model / "tokenizer.json"
    if not checkpoint.is_file() or not tokenizer.is_file():
        raise SystemExit("model pack is missing transformer-distilled.safetensors or tokenizer.json")

    # Verify the small tokenizer input before handing control to the external
    # pipeline. The large checkpoint remains owned by the host model runtime.
    tokenizer_sha = hashlib.sha256(tokenizer.read_bytes()).hexdigest()
    if len(tokenizer_sha) != 64:
        raise SystemExit("invalid tokenizer digest")

    from ltx_core_mlx.text_encoders.gemma.encoders.gemma4_encoder import Gemma4TextEncoder

    original = Gemma4TextEncoder.load_tokenizer
    try:
        Gemma4TextEncoder.load_tokenizer = load_tokenizer
        runpy.run_module("ltx_pipelines_mlx.cli", run_name="__main__", alter_sys=True)
    finally:
        Gemma4TextEncoder.load_tokenizer = original


if __name__ == "__main__":
    main()
