import chromadb
from src._infrastructure.config import get_settings

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class VectorStore:
    """向量数据库封装（ChromaDB）

    全局单例，只负责管理与 ChromaDB 的连接。
    collection_name 由业务方在每次调用时传入，不耦合在构建阶段。
    """

    DEFAULT_COLLECTION_NAME = "common"

    def __init__(self, host: str = "localhost", port: int = 8000):
        self.client = chromadb.HttpClient(host=host, port=port)
        self._collections: dict = {}

    def _get_collection(self, collection_name: str):
        """从缓存取 collection，不存在则 get_or_create"""
        if collection_name not in self._collections:
            logger.info(f"[VectorStore] 初始化集合: {collection_name}")
            self._collections[collection_name] = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"}
            )
        return self._collections[collection_name]

    def create_collection(self, collection_name: str):
        """强制创建/刷新集合缓存"""
        logger.info(f"[VectorStore] 创建/获取集合: {collection_name}")
        col = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        self._collections[collection_name] = col
        logger.info(f"[VectorStore] 集合 '{collection_name}' 当前包含 {col.count()} 个向量")

    def delete_collection(self, collection_name: str):
        """删除集合并清除缓存"""
        logger.info(f"[VectorStore] 删除集合: {collection_name}")
        self.client.delete_collection(name=collection_name)
        self._collections.pop(collection_name, None)

    def add_documents(
            self,
            ids: list[str],
            embeddings: list[list[float]],
            documents: list[str],
            metadatas: list[dict] | None = None,
            *,
            collection_name: str,
    ):
        self._get_collection(collection_name).add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas or []
        )

    def search(
            self,
            query_embedding: list[float],
            collection_name: str,
            top_k: int = 5,
            where: dict | None = None,
    ) -> dict:
        col = self._get_collection(collection_name)
        logger.info(f"[VectorStore] 向量检索 | collection: {collection_name} | top_k: {top_k} | where: {where}")
        try:
            query_kwargs = {
                "query_embeddings": [query_embedding],
                "n_results": top_k,
            }
            # ChromaDB 不接受空字典
            if where:
                query_kwargs["where"] = where

            results = col.query(**query_kwargs)
            doc_count = len(results.get("documents", [[]])[0]) if results.get("documents") else 0
            logger.info(f"[VectorStore] 检索完成 | 返回 {doc_count} 个结果")
            return results
        except Exception as e:
            logger.error(f"[VectorStore] 检索失败: {e}")
            raise

    def search_by_metadata(
            self,
            collection_name: str,
            top_k: int = 5,
            where: dict | None = None,
    ) -> dict:
        col = self._get_collection(collection_name)
        logger.info(f"[VectorStore] 元数据查询 | collection: {collection_name} | top_k: {top_k} | where: {where}")
        try:
            if not where:
                results = col.get(limit=top_k)
            else:
                results = col.get(where=where, limit=top_k)

            doc_count = len(results.get("documents", [])) if results.get("documents") else 0
            logger.info(f"[VectorStore] 元数据查询完成 | 返回 {doc_count} 个结果")
            return {
                "documents": [results.get("documents", [])],
                "distances": [[]],
                "metadatas": [results.get("metadatas", [])],
                "ids": [results.get("ids", [])],
            }
        except Exception as e:
            logger.error(f"[VectorStore] 元数据查询失败: {e}")
            raise

    def delete_by_document_id(self, document_id: str, collection_name: str):
        logger.info(f"[VectorStore] 删除文档向量 | document_id: {document_id} | collection: {collection_name}")
        self._get_collection(collection_name).delete(where={"document_id": {"$eq": document_id}})

    def update_documents(
            self,
            ids: list[str],
            collection_name: str,
            embeddings: list[list[float]] | None = None,
            documents: list[str] | None = None,
            metadatas: list[dict] | None = None,
    ):
        col = self._get_collection(collection_name)
        update_kwargs: dict = {"ids": ids}
        if embeddings is not None:
            update_kwargs["embeddings"] = embeddings
        if documents is not None:
            update_kwargs["documents"] = documents
        if metadatas is not None:
            update_kwargs["metadatas"] = metadatas
        col.update(**update_kwargs)

    def delete_by_ids(self, ids: list[str], collection_name: str):
        self._get_collection(collection_name).delete(ids=ids)

    def delete_by_where(self, where: dict, collection_name: str):
        self._get_collection(collection_name).delete(where=where)

    def get_collection_info(self, collection_name: str) -> dict:
        try:
            col = self.client.get_collection(name=collection_name)
            return {"name": collection_name, "count": col.count()}
        except Exception:
            return {"name": collection_name, "count": 0}

    def list_collections(self) -> list[dict]:
        try:
            return [{"name": col.name, "count": col.count()} for col in self.client.list_collections()]
        except Exception as e:
            logger.error(f"[VectorStore] 列出集合失败: {e}")
            return []

    def persist(self):
        pass


# ========== 全局单例 ==========
_settings = get_settings()
vector_store = VectorStore(host=_settings.vector_store.chroma_host, port=_settings.vector_store.chroma_port)
