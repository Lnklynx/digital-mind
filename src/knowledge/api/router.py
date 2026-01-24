from fastapi import APIRouter, Depends, HTTPException

from .schemas import KnowledgeBaseCreate, KnowledgeBaseUpdate
from src.knowledge.application.knowledge_service import KnowledgeBaseService
from src._interfaces.api.dependencies import get_kb_service
from src._shared.kernel.responses import success_response

router = APIRouter(prefix="/knowledge-bases", tags=["Knowledge Base"])


@router.post("/")
async def create_knowledge_base(
    req: KnowledgeBaseCreate,
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """创建一个新的知识库"""
    engine_config_dict = req.engine_config.model_dump() if req.engine_config else {}

    kb = await service.create_knowledge_base(
        name=req.name,
        description=req.description,
        kb_type=req.kb_type,
        engine_config=engine_config_dict,
    )
    return success_response(
        data={
            "kb_uid": kb.kb_uid,
            "name": kb.name,
            "description": kb.description,
            "kb_type": kb.kb_type,
            "engine_config": kb.engine_config,
            "documents_count": 0,
            "created_at": kb.created_at,
            "updated_at": kb.updated_at,
        }
    )


@router.get("/")
async def list_knowledge_bases(
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """获取所有知识库列表"""
    kbs = await service.list_knowledge_bases()
    items = []
    for kb in kbs:
        documents = await service.get_kb_documents(kb.kb_uid)
        items.append(
            {
                "kb_uid": kb.kb_uid,
                "name": kb.name,
                "description": kb.description,
                "kb_type": kb.kb_type,
                "engine_config": kb.engine_config,
                "documents_count": len(documents),
                "created_at": kb.created_at,
                "updated_at": kb.updated_at,
            }
        )
    return success_response(data={"items": items})


@router.get("/{kb_uid}")
async def get_knowledge_base(
    kb_uid: str,
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """获取知识库详情"""
    kb = await service.get_knowledge_base(kb_uid)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    documents = await service.get_kb_documents(kb.kb_uid)
    return success_response(
        data={
            "kb_uid": kb.kb_uid,
            "name": kb.name,
            "description": kb.description,
            "kb_type": kb.kb_type,
            "engine_config": kb.engine_config,
            "documents_count": len(documents),
            "created_at": kb.created_at,
            "updated_at": kb.updated_at,
        }
    )


@router.patch("/{kb_uid}")
async def update_knowledge_base(
    kb_uid: str,
    req: KnowledgeBaseUpdate,
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """更新知识库"""
    data = req.model_dump(exclude_unset=True)
    if "engine_config" in data and data["engine_config"] is not None:
        data["engine_config"] = (
            data["engine_config"].model_dump()
            if hasattr(data["engine_config"], "model_dump")
            else data["engine_config"]
        )

    kb = await service.update_knowledge_base(kb_uid, data)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    documents = await service.get_kb_documents(kb.kb_uid)
    return success_response(
        data={
            "kb_uid": kb.kb_uid,
            "name": kb.name,
            "description": kb.description,
            "kb_type": kb.kb_type,
            "engine_config": kb.engine_config,
            "documents_count": len(documents),
            "created_at": kb.created_at,
            "updated_at": kb.updated_at,
        }
    )


@router.delete("/{kb_uid}")
async def delete_knowledge_base(
    kb_uid: str,
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """删除知识库"""
    success = await service.delete_knowledge_base(kb_uid)
    if not success:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return success_response(message="Knowledge base deleted successfully")
