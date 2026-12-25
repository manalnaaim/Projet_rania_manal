
"""RAG léger : indexe les schémas SQLite dans un Qdrant local partagé."""

import hashlib
from qdrant_client import QdrantClient, models

from config import QDRANT_DIR, QDRANT_COLLECTION
from llm_client import LLMClient


# Une seule instance Qdrant pour toute l'application.
# Tous les DBAgent utilisent ce même client.
_shared_qdrant_client = None


def get_qdrant_client():
    global _shared_qdrant_client

    if _shared_qdrant_client is None:
        _shared_qdrant_client = QdrantClient(path=str(QDRANT_DIR))

    return _shared_qdrant_client


def close_shared_qdrant():
    """Ferme le client partagé une seule fois, à l'arrêt de l'application."""
    global _shared_qdrant_client

    if _shared_qdrant_client is not None:
        _shared_qdrant_client.close()
        _shared_qdrant_client = None


class RAGEngine:
    def __init__(self, llm: LLMClient):
        self.llm = llm
        self.client = get_qdrant_client()
        self.collection = QDRANT_COLLECTION
        self.vector_size = None

    def _ensure_collection(self, vector_size):
        if (
            self.vector_size == vector_size
            and self.client.collection_exists(self.collection)
        ):
            return

        if self.client.collection_exists(self.collection):
            info = self.client.get_collection(self.collection)
            existing_size = info.config.params.vectors.size

            if existing_size != vector_size:
                raise ValueError(
                    f"Dimension des vecteurs incompatible : "
                    f"{existing_size} existante, {vector_size} demandée. "
                    "La collection existante n'a pas été supprimée."
                )

        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE
                )
            )

        self.vector_size = vector_size

    @staticmethod
    def _point_id(db_id, text):
        digest = hashlib.sha256(
            (db_id + text).encode("utf-8")
        ).hexdigest()

        return int(digest[:15], 16)

    def index_schema(self, db_id, schema_text):
        chunks = [
            line.strip()
            for line in schema_text.splitlines()
            if line.strip()
        ]

        if not chunks:
            return 0

        vectors = self.llm.embed(chunks)

        if not vectors:
            return 0

        self._ensure_collection(len(vectors[0]))

        points = []

        for chunk, vector in zip(chunks, vectors):
            points.append(
                models.PointStruct(
                    id=self._point_id(db_id, chunk),
                    vector=vector,
                    payload={
                        "db_id": db_id,
                        "text": chunk,
                        "kind": "schema"
                    }
                )
            )

        self.client.upsert(
            collection_name=self.collection,
            points=points
        )

        return len(points)

    def search(self, db_id, question, limit=6):
        if not self.client.collection_exists(self.collection):
            return []

        vector = self.llm.embed([question])[0]

        self._ensure_collection(len(vector))

        result = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="db_id",
                        match=models.MatchValue(value=db_id)
                    )
                ]
            ),
            limit=limit,
            with_payload=True
        )

        return [
            point.payload.get("text", "")
            for point in result.points
            if point.payload
        ]

    def close(self):
        # Ne pas fermer le client ici :
        # il est partagé par tous les DBAgent.
        pass
