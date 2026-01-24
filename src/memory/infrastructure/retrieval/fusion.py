"""检索结果融合"""
from __future__ import annotations

from collections import defaultdict

from src._shared.utils.logger import get_logger
from ...types import RetrievalResult

logger = get_logger(__name__)


def reciprocal_rank_fusion(
        results_list: list[list[RetrievalResult]],
        weights: list[float] | None = None,
        k: int = 60,
        top_k: int = 10
) -> list[RetrievalResult]:
    """
    RRF（Reciprocal Rank Fusion）融合多路检索结果
    
    RRF 公式: score = Σ weight_i / (k + rank_i)
    
    Args:
        results_list: 多路检索结果列表
        weights: 各路检索的权重，默认均为 1.0
        k: RRF 常数，控制排名影响程度，默认 60
        top_k: 返回结果数量
        
    Returns:
        融合后的结果列表
    """
    if not results_list:
        return []

    if weights is None:
        weights = [1.0] * len(results_list)

    if len(weights) != len(results_list):
        weights = [1.0] * len(results_list)

    scores: dict[str, float] = defaultdict(float)
    memory_map: dict[str, RetrievalResult] = {}
    source_map: dict[str, list[str]] = defaultdict(list)

    for retriever_idx, results in enumerate(results_list):
        weight = weights[retriever_idx]

        for rank, result in enumerate(results, start=1):
            uid = result.memory_uid
            rrf_score = weight / (k + rank)
            scores[uid] += rrf_score

            if uid not in memory_map:
                memory_map[uid] = result
            else:
                existing = memory_map[uid]
                if result.score > existing.score:
                    memory_map[uid] = result

            source_map[uid].append(result.source)

    sorted_uids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

    fused_results = []
    for uid in sorted_uids[:top_k]:
        result = memory_map[uid]
        fused_results.append(RetrievalResult(
            memory_uid=result.memory_uid,
            content=result.content,
            memory_type=result.memory_type,
            score=scores[uid],
            confidence=result.confidence,
            importance=result.importance,
            source="+".join(sorted(set(source_map[uid]))),
            metadata=result.metadata
        ))

    logger.debug(f"[RRF] 融合 {len(results_list)} 路检索，返回 {len(fused_results)} 条结果")
    return fused_results


def weighted_score_fusion(
        results_list: list[list[RetrievalResult]],
        weights: list[float] | None = None,
        top_k: int = 10
) -> list[RetrievalResult]:
    """
    加权分数融合
    
    score = Σ weight_i * score_i
    
    适用于分数已标准化的场景
    """
    if not results_list:
        return []

    if weights is None:
        weights = [1.0] * len(results_list)

    total_weight = sum(weights)
    weights = [w / total_weight for w in weights]

    scores: dict[str, float] = defaultdict(float)
    memory_map: dict[str, RetrievalResult] = {}
    source_map: dict[str, list[str]] = defaultdict(list)

    for retriever_idx, results in enumerate(results_list):
        weight = weights[retriever_idx]

        for result in results:
            uid = result.memory_uid
            scores[uid] += weight * result.score

            if uid not in memory_map:
                memory_map[uid] = result

            source_map[uid].append(result.source)

    sorted_uids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

    fused_results = []
    for uid in sorted_uids[:top_k]:
        result = memory_map[uid]
        fused_results.append(RetrievalResult(
            memory_uid=result.memory_uid,
            content=result.content,
            memory_type=result.memory_type,
            score=scores[uid],
            confidence=result.confidence,
            importance=result.importance,
            source="+".join(sorted(set(source_map[uid]))),
            metadata=result.metadata
        ))

    return fused_results
