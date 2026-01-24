import base64
import io
from pathlib import Path

from src.knowledge.infrastructure.external.web_fetcher import BrowserLikeFetcher


class DocumentLoader:
    """文档加载器：支持多种来源"""

    @staticmethod
    def load_from_url(url: str) -> str:
        """从 URL 加载网页内容"""
        try:
            # 使用浏览器模拟抓取工具获取 HTML
            html = BrowserLikeFetcher.fetch(url)

            # 简单的 HTML 文本提取
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            text = soup.get_text(separator="\n", strip=True)
            return text
        except Exception as e:
            raise ValueError(f"Failed to load URL: {str(e)}")

    @staticmethod
    def load_from_file(file_path: str) -> str:
        """从文件加载内容"""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        suffix = path.suffix.lower()

        if suffix == ".txt":
            return path.read_text(encoding="utf-8")
        elif suffix == ".md":
            return path.read_text(encoding="utf-8")
        elif suffix == ".pdf":
            return DocumentLoader._load_pdf(file_path)
        elif suffix == ".docx":
            return DocumentLoader._load_docx(file_path)
        else:
            raise ValueError(f"Unsupported file type: {suffix}")

    @staticmethod
    def _load_pdf(file_path: str) -> str:
        """从 PDF 文件路径加载文本"""
        try:
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            return text
        except Exception as e:
            raise ValueError(f"Failed to parse PDF: {str(e)}")

    @staticmethod
    def _load_pdf_from_bytes(data: bytes) -> str:
        """从 PDF 字节数据加载文本"""
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            return text
        except Exception as e:
            raise ValueError(f"Failed to parse PDF: {str(e)}")

    @staticmethod
    def _load_docx(file_path: str) -> str:
        """从 Word 文档文件路径加载文本"""
        try:
            from docx import Document
            doc = Document(file_path)
            text = ""
            for para in doc.paragraphs:
                text += para.text + "\n"
            return text
        except Exception as e:
            raise ValueError(f"Failed to parse DOCX: {str(e)}")

    @staticmethod
    def _load_docx_from_bytes(data: bytes) -> str:
        """从 Word 文档字节数据加载文本"""
        try:
            from docx import Document
            doc = Document(io.BytesIO(data))
            text = ""
            for para in doc.paragraphs:
                text += para.text + "\n"
            return text
        except Exception as e:
            raise ValueError(f"Failed to parse DOCX: {str(e)}")

    @staticmethod
    def load_from_file_object(file_data: bytes, filename: str) -> str:
        """从文件字节数据加载内容"""
        suffix = Path(filename).suffix.lower()

        if suffix == ".txt" or suffix == ".md":
            return file_data.decode("utf-8")
        elif suffix == ".pdf":
            return DocumentLoader._load_pdf_from_bytes(file_data)
        elif suffix == ".docx":
            return DocumentLoader._load_docx_from_bytes(file_data)
        else:
            raise ValueError(f"Unsupported file type: {suffix}")

    @staticmethod
    def load_from_base64(base64_content: str, filename: str | None = None) -> str:
        """从 base64 编码的文件内容加载文本（保留以兼容旧版本）"""
        if not base64_content.startswith("data:"):
            raise ValueError("Invalid base64 data URL format")

        try:
            header, encoded = base64_content.split(",", 1)
        except ValueError:
            raise ValueError("Invalid base64 data URL format: missing comma separator")

        try:
            file_data = base64.b64decode(encoded)
        except Exception as e:
            raise ValueError(f"Failed to decode base64 content: {str(e)}")

        if filename:
            suffix = Path(filename).suffix.lower()
        else:
            try:
                mime_part = header.split(";")[0]
                if ":" in mime_part:
                    mime_type = mime_part.split(":")[1]
                else:
                    mime_type = mime_part
                suffix_map = {
                    "application/pdf": ".pdf",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
                    "text/plain": ".txt",
                    "text/markdown": ".md",
                }
                suffix = suffix_map.get(mime_type, "")
            except Exception:
                suffix = ""

        if suffix == ".txt" or suffix == ".md":
            return file_data.decode("utf-8")
        elif suffix == ".pdf":
            return DocumentLoader._load_pdf_from_bytes(file_data)
        elif suffix == ".docx":
            return DocumentLoader._load_docx_from_bytes(file_data)
        else:
            raise ValueError(f"Unsupported file type: {suffix or 'unknown'}. Please provide filename or ensure MIME type is correct.")

    @staticmethod
    def load(source: str, source_type: str = "text", filename: str | None = None) -> str:
        """通用加载方法"""
        if source_type == "url":
            return DocumentLoader.load_from_url(source)
        elif source_type == "file":
            if source.startswith("data:"):
                return DocumentLoader.load_from_base64(source, filename)
            else:
                return DocumentLoader.load_from_file(source)
        elif source_type == "text":
            return source
        else:
            raise ValueError(f"Unsupported source type: {source_type}")
