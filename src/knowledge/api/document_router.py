from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form

from src.knowledge.application.knowledge_service import KnowledgeBaseService
from src._interfaces.api.dependencies import get_kb_service
from src._shared.kernel.responses import success_response
from src.knowledge.infrastructure.external.document_loader import DocumentLoader

router = APIRouter(tags=["Knowledge Base Documents"])


@router.get("/documents/{document_uid}", summary="获取文档详情")
async def get_document_detail(
        document_uid: str,
        service: KnowledgeBaseService = Depends(get_kb_service),
):
    """根据 document_uid 获取文档详情（包括内容、分块、元数据）"""
    doc = await service.get_document(document_uid)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    chunks = await service.get_document_chunks(doc.id)

    return success_response(
        data={
            "document_uid": doc.document_uid,
            "name": doc.name,
            "source_type": doc.source_type,
            "source": doc.source,
            "status": doc.status,
            "version": doc.version,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "content": doc.content or "",
            "extra": doc.extra or {},
            "chunks": [
                {
                    "chunk_uid": c.chunk_uid,
                    "chunk_index": c.chunk_index,
                    "content": c.content,
                    "modality": c.modality,
                    "extra": c.extra,
                }
                for c in chunks
            ],
        }
    )


@router.post("/knowledge-bases/{kb_uid}/documents", summary="上传文档到知识库")
async def upload_document_to_kb(
        kb_uid: str,
        name: str = Form(..., description="文档名称"),
        source_type: str = Form(..., description="来源类型：file/url/text"),
        content: Optional[str] = Form(None, description="文本内容（source_type=text时必填）"),
        url: Optional[str] = Form(None, description="URL链接（source_type=url时必填）"),
        file: Optional[UploadFile] = File(None, description="文件（source_type=file时必填）"),
        service: KnowledgeBaseService = Depends(get_kb_service),
):
    """上传并处理文档"""
    # 1. 验证 KB 是否存在
    kb = await service.get_knowledge_base(kb_uid)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge Base not found")

    # 2. 解析内容
    doc_content = ""
    source_ref = ""

    try:
        if source_type == "file":
            if not file:
                raise HTTPException(
                    status_code=400, detail="File is required for source_type='file'"
                )
            filename = file.filename or name
            source_ref = filename
            file_content = await file.read()
            doc_content = DocumentLoader.load_from_file_object(file_content, filename)

        elif source_type == "url":
            if not url:
                raise HTTPException(
                    status_code=400, detail="URL is required for source_type='url'"
                )
            source_ref = url
            doc_content = DocumentLoader.load_from_url(url)

        elif source_type == "text":
            if not content:
                raise HTTPException(
                    status_code=400, detail="Content is required for source_type='text'"
                )
            source_ref = "text_input"
            doc_content = content
        else:
            raise HTTPException(
                status_code=400, detail=f"Unsupported source_type: {source_type}"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=400, detail=f"Failed to load document content: {str(e)}"
        )

    # 3. 调用 Service 处理流程
    try:
        doc, chunks_count = await service.process_and_add_document(
            kb_uid=kb_uid,
            name=name,
            source_type=source_type,
            content=doc_content,
            source=source_ref,
        )

        return success_response(
            data={
                "document_uid": doc.document_uid,
                "name": doc.name,
                "chunks_count": chunks_count,
                "kb_uid": kb_uid,
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to process document: {str(e)}"
        )


@router.get("/knowledge-bases/{kb_uid}/documents", summary="获取知识库下的文档列表")
async def list_kb_documents(
        kb_uid: str,
        service: KnowledgeBaseService = Depends(get_kb_service),
):
    docs = await service.get_kb_documents(kb_uid)
    return success_response(
        data={
            "items": [
                {
                    "document_uid": d.document_uid,
                    "name": d.name,
                    "source_type": d.source_type,
                    "status": d.status,
                    "created_at": d.created_at,
                    "chunk_count": 0,
                }
                for d in docs
            ]
        }
    )


@router.delete(
    "/knowledge-bases/{kb_uid}/documents/{document_uid}", summary="从知识库移除文档"
)
async def delete_document_from_kb(
        kb_uid: str,
        document_uid: str,
        service: KnowledgeBaseService = Depends(get_kb_service),
):
    # 验证 KB 是否匹配
    docs = await service.get_kb_documents(kb_uid)
    if not any(d.document_uid == document_uid for d in docs):
        raise HTTPException(
            status_code=404, detail="Document not found in this Knowledge Base"
        )

    success = await service.delete_document(document_uid)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete document")

    return success_response(message="Document deleted successfully")
