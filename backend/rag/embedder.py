"""bge-small-en-v1.5 wrapper.

The one easy-to-get-wrong detail lives here and only here: BGE models want an
instruction prefix on the QUERY side ("Represent this sentence for searching
relevant passages: ") and nothing on the document side. Getting that backwards
or applying it to documents quietly costs recall.

Vectors are L2-normalised at encode time so cosine similarity is a plain dot
product everywhere else.

Two backends produce the same vectors (CLS pooling + L2 norm):
* ONNX Runtime (default when installed): no PyTorch. Used to serve. Uses the
  int8-quantised export by default (~4x less memory; cosine >= 0.99 to fp32,
  ~94% top-10 overlap on scheme search). SEVAI_ONNX_PRECISION=fp32 for full precision.
* sentence-transformers / PyTorch: used to build the index on a GPU.
Set SEVAI_EMBEDDER=torch to force the PyTorch backend.
"""
import os

import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 512

_backend = None


class _OnnxBGE:
    def __init__(self):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        self.tok = Tokenizer.from_file(hf_hub_download(MODEL_NAME, "tokenizer.json"))
        self.tok.enable_truncation(MAX_TOKENS)
        self.tok.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        if os.environ.get("SEVAI_ONNX_PRECISION", "int8") == "fp32":
            model_file = hf_hub_download(MODEL_NAME, "onnx/model.onnx")
        else:  # same weights, int8 dynamic quantisation (Transformers.js export)
            model_file = hf_hub_download("Xenova/bge-small-en-v1.5", "onnx/model_quantized.onnx")
        self.sess = ort.InferenceSession(model_file,
                                         sess_options=opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}

    def encode(self, texts, batch_size=32):
        out = []
        for i in range(0, len(texts), batch_size):
            enc = self.tok.encode_batch(texts[i:i + batch_size])
            feed = {
                "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
            }
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
            hidden = self.sess.run(None, feed)[0]          # [batch, tokens, 384]
            cls = hidden[:, 0]
            out.append(cls / np.linalg.norm(cls, axis=1, keepdims=True))
        return np.vstack(out).astype(np.float32)


class _TorchBGE:
    def __init__(self):
        import torch
        from sentence_transformers import SentenceTransformer
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = SentenceTransformer(MODEL_NAME, device=device)

    def encode(self, texts, batch_size=64):
        return self.model.encode(list(texts), batch_size=batch_size, normalize_embeddings=True,
                                 show_progress_bar=len(texts) > 500)


def _load():
    global _backend
    if _backend is None:
        if os.environ.get("SEVAI_EMBEDDER", "onnx") == "onnx":
            try:
                _backend = _OnnxBGE()
            except ImportError:
                _backend = _TorchBGE()
        else:
            _backend = _TorchBGE()
    return _backend


def encode_documents(texts, batch_size=64):
    return _load().encode(list(texts), batch_size=batch_size)


def encode_query(text: str):
    return _load().encode([QUERY_PREFIX + text])[0]
