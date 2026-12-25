"""Runs inside Unsloth's own Python, not Helo's, without network. Loads one embedding model and turns texts into vectors.

Reads one JSON request per line from stdin, {"texts": [...]}, and writes {"vectors": [[...], ...]} per line.
Never prints any part of a text: errors are reported by type only.
"""

import json
import os
import sys


def main() -> None:
    folder = sys.argv[1]  # the model's own files, checked by Helo
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # anything libraries print goes to stderr, which Helo throws away

    def send(message: dict) -> None:
        answers.write(json.dumps(message) + "\n")
        answers.flush()

    try:
        import torch
        from sentence_transformers import SentenceTransformer

        # Never an NVIDIA card: its memory is separate and small, and the reading model fills it.
        device = "mps" if torch.backends.mps.is_available() else "cpu"
        model = SentenceTransformer(folder, device=device, local_files_only=True)
    except BaseException as e:
        send({"error": f"The embedding model could not be loaded ({type(e).__name__})."})
        return
    send({"ready": True, "dimensions": model.get_sentence_embedding_dimension()})
    for line in sys.stdin:
        try:
            texts = json.loads(line)["texts"]
            vectors = model.encode(texts, batch_size=8, normalize_embeddings=True, convert_to_numpy=True)
            send({"vectors": [[round(float(x), 6) for x in v] for v in vectors]})
        except Exception as e:
            send({"error": f"The embedding model could not answer ({type(e).__name__})."})


if __name__ == "__main__":
    main()
