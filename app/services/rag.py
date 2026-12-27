import hashlib
import re
from functools import lru_cache

import httpx

from app.config import DATA, RUNTIME
from app.llm import Unavailable
from app.services.rules import COST

UNKNOWN = "I do not have that information. A team member will get back to you."
PRICE = "The inspection fee is ₹299. Repair cost is unknown until diagnosis. A team member will follow up."
BASE = "https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/"
FILES = {
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    "onnx/model_quint8_avx2.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}


def entries():
    result = {}
    for path in ("faq.md", "prices.md"):
        for chunk in (DATA / path).read_text(encoding="utf8").split("## ")[1:]:
            key, text = chunk.strip().split("\n", 1)
            result[key] = text
    return result


def weights(name):
    path = RUNTIME / "minilm" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == FILES[name]:
        return str(path)
    temp = path.with_suffix(".part")
    # Keep partial weights across interruptions. Verify before loading any model.
    for attempt in range(3):
        start = temp.stat().st_size if temp.exists() else 0
        headers = {"Range": f"bytes={start}-"} if start else {}
        try:
            with httpx.stream(
                "GET", BASE + name, headers=headers, follow_redirects=True, timeout=45
            ) as response:
                if response.status_code == 416:
                    temp.unlink(missing_ok=True)
                    continue
                response.raise_for_status()
                with temp.open("ab" if response.status_code == 206 else "wb") as f:
                    for data in response.iter_bytes():
                        f.write(data)
            break
        except httpx.TransportError:
            if attempt == 2:
                raise
    if not temp.exists() or hashlib.sha256(temp.read_bytes()).hexdigest() != FILES[name]:
        temp.unlink(missing_ok=True)
        raise ValueError("Invalid model download")
    temp.replace(path)
    return str(path)


@lru_cache
def index():
    import chromadb
    import numpy as np
    import onnxruntime as ort
    from chromadb.config import Settings
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(weights("tokenizer.json")).compile()

    model = ort.InferenceSession(
        weights("onnx/model_quint8_avx2.onnx"), providers=["CPUExecutionProvider"]
    )

    def embed(texts):
        tokens = tok.encode_batch(texts)
        ids = np.array([t.ids for t in tokens], dtype=np.int64)
        mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
        inputs = {
            "input_ids": ids,
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(ids),
        }
        hidden = model.run(None, {i.name: inputs[i.name] for i in model.get_inputs()})[0]
        return ((hidden * mask[:, :, None]).sum(1) / mask.sum(1, keepdims=True)).tolist()

    db = chromadb.PersistentClient(
        path=str(RUNTIME / "chroma"), settings=Settings(anonymized_telemetry=False)
    )
    docs = entries()
    version = hashlib.sha256(str(docs).encode()).hexdigest()[:12]
    collection = db.get_or_create_collection(
        "faq-" + version, metadata={"hnsw:space": "cosine"}, embedding_function=None
    )
    if collection.count() != len(docs):
        collection.upsert(
            ids=list(docs),
            documents=list(docs.values()),
            embeddings=embed(list(docs.values())),
        )
    return collection, embed


def retrieve(question):
    collection, embed = index()
    hits = collection.query(query_embeddings=embed([question]), n_results=3)
    return {
        key: text
        for key, text, d in zip(
            hits["ids"][0], hits["documents"][0], hits["distances"][0], strict=True
        )
        if 1 - d >= 0.43
    }


def answer(question, models, language="en", offline=False):
    docs = entries()
    if COST.search(question):
        text = {
            "hi": "जाँच शुल्क ₹299 है। जाँच के बाद ही मरम्मत का खर्च पता चलेगा। टीम आपसे संपर्क करेगी।",
            "mixed": "Inspection fee ₹299 hai. Repair cost diagnosis ke baad pata chalega. Team contact karegi.",
        }.get(language, PRICE)
        return text, ["inspection", "diagnosis"], True
    if offline:
        for pattern, key in [
            ("warranty|वारंटी", "warranty"),
            ("inspection|जाँच", "inspection"),
            ("payment|upi", "payment"),
            ("hours", "hours"),
        ]:
            if re.search(pattern, question, re.I):
                return docs[key], [key], False
    else:
        try:
            sources = retrieve(question)
            if sources:
                a = models.answer(
                    f"Language {language}\nExcerpts {sources}\nQuestion {question}"
                )
                valid = (
                    a.found
                    and a.answer.strip()
                    and a.source_ids
                    and set(a.source_ids) <= sources.keys()
                )
                evidence = " ".join(sources[k] for k in a.source_ids) if valid else ""
                if valid and all(
                    n in re.findall(r"\d+", evidence) for n in re.findall(r"\d+", a.answer)
                ):
                    return a.answer, a.source_ids, False
        except (
            Unavailable,
            RuntimeError,
            ValueError,
            OSError,
            httpx.HTTPError,
            ImportError,
        ):
            pass
    return (
        {
            "hi": "मेरे पास यह जानकारी नहीं है। हमारी टीम आपसे संपर्क करेगी।",
            "mixed": "Yeh jaankari mere paas nahi hai. Team aapse contact karegi.",
        }.get(language, UNKNOWN),
        [],
        True,
    )
