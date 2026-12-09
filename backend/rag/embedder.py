"""bge-small-en-v1.5 wrapper.

The one easy-to-get-wrong detail lives here and only here: BGE models want an
instruction prefix on the QUERY side ("Represent this sentence for searching
relevant passages: ") and nothing on the document side. Getting that backwards
or applying it to documents quietly costs recall.

Vectors are L2-normalised at encode time so cosine similarity is a plain dot
product everywhere else.
"""

MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_model = None


def _load():
    global _model
    if _model is None:
        import torch
        from sentence_transformers import SentenceTransformer
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _model = SentenceTransformer(MODEL_NAME, device=device)
    return _model


def encode_documents(texts, batch_size=64):
    return _load().encode(
        list(texts), batch_size=batch_size, normalize_embeddings=True,
        show_progress_bar=len(texts) > 500,
    )


def encode_query(text: str):
    return _load().encode([QUERY_PREFIX + text], normalize_embeddings=True)[0]
