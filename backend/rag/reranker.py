"""Cross-encoder reranking (ONNX Runtime, int8).

A cross-encoder reads the query and a candidate together and outputs one
relevance score: slower than comparing embeddings, much better at telling a
truly relevant scheme from one that merely shares words. Used on the top ~40
hybrid candidates only.

Models (int8 ONNX exports, no PyTorch needed):
  minilm   cross-encoder/ms-marco-MiniLM-L-6-v2   ~23 MB
  bge      BAAI/bge-reranker-base                 ~280 MB
"""
import numpy as np

MODELS = {
    "minilm": "Xenova/ms-marco-MiniLM-L-6-v2",
    "bge": "Xenova/bge-reranker-base",
}
MAX_TOKENS = 320
_cache = {}


class CrossEncoder:
    def __init__(self, name="minilm"):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        repo = MODELS[name]
        self.tok = Tokenizer.from_file(hf_hub_download(repo, "tokenizer.json"))
        self.tok.enable_truncation(MAX_TOKENS)
        self.tok.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        self.sess = ort.InferenceSession(hf_hub_download(repo, "onnx/model_quantized.onnx"),
                                         sess_options=opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}

    def scores(self, query, docs, batch_size=16):
        out = []
        for i in range(0, len(docs), batch_size):
            enc = self.tok.encode_batch([(query, d) for d in docs[i:i + batch_size]])
            feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64)}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
            logits = self.sess.run(None, feed)[0]
            out.extend(np.asarray(logits).reshape(len(enc), -1)[:, 0].tolist())
        return out


def get(name="minilm"):
    if name not in _cache:
        _cache[name] = CrossEncoder(name)
    return _cache[name]


def rerank(query, hits, name="minilm", text_of=lambda h: h.get("text") or h.get("name", ""), k=10):
    """Reorder hits (dicts) by cross-encoder score; returns the top k."""
    if not hits:
        return []
    s = get(name).scores(query, [text_of(h)[:1500] for h in hits])
    order = sorted(range(len(hits)), key=lambda i: -s[i])
    return [hits[i] for i in order[:k]]
