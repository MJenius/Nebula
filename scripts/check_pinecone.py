"""Live Pinecone smoke check; excluded from normal CI because it requires credentials."""

import os

from dotenv import load_dotenv
from pinecone import Pinecone


load_dotenv()
api_key = os.getenv("PINECONE_API_KEY")
index_name = os.getenv("PINECONE_INDEX_NAME") or "nebula-index"
namespace = os.getenv("CATALOG_VERSION") or "v1"
dimension = int(os.getenv("EMBEDDING_DIMENSION") or "384")
if not api_key:
    raise RuntimeError("PINECONE_API_KEY is required")

index = Pinecone(api_key=api_key).Index(index_name)
stats = index.describe_index_stats()
namespaces = getattr(stats, "namespaces", None) or stats.get("namespaces", {})
namespace_stats = namespaces.get(namespace, {})
count = int(
    getattr(namespace_stats, "vector_count", None)
    or namespace_stats.get("vector_count", 0)
)
if count <= 0:
    raise RuntimeError(f"Catalog namespace {namespace!r} contains no vectors")

results = index.query(
    vector=[0.1] * dimension,
    top_k=3,
    include_metadata=True,
    namespace=namespace,
)
print(f"index={index_name} namespace={namespace} vectors={count} dimension={dimension}")
for match in results.matches:
    print(f"{match.id}: {match.metadata.get('title', 'Unknown')}")
