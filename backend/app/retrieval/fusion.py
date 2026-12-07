from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

RRF_K = 60


@dataclass(frozen=True)
class FusedRank:
    chunk_id: UUID
    score: float
    semantic_rank: int | None
    lexical_rank: int | None


def reciprocal_rank_fusion(
    semantic: Sequence[UUID], lexical: Sequence[UUID]
) -> list[FusedRank]:
    semantic_ranks = {
        chunk_id: rank for rank, chunk_id in enumerate(dict.fromkeys(semantic), 1)
    }
    lexical_ranks = {
        chunk_id: rank for rank, chunk_id in enumerate(dict.fromkeys(lexical), 1)
    }
    ranks = []
    for chunk_id in semantic_ranks.keys() | lexical_ranks.keys():
        dense = semantic_ranks.get(chunk_id)
        sparse = lexical_ranks.get(chunk_id)
        score = sum(1 / (RRF_K + rank) for rank in (dense, sparse) if rank is not None)
        ranks.append(FusedRank(chunk_id, score, dense, sparse))
    return sorted(ranks, key=lambda hit: (-hit.score, hit.chunk_id))
