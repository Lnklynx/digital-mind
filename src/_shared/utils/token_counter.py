"""Token 计算工具"""
from functools import lru_cache


@lru_cache(maxsize=1)
def _get_tokenizer():
    """获取 tokenizer（懒加载单例）"""
    try:
        import tiktoken
        return tiktoken.get_encoding("cl100k_base")
    except ImportError:
        return None


def count_tokens(text: str) -> int:
    """统计文本的 token 数量

    使用 tiktoken (cl100k_base) 进行准确计算，
    如果 tiktoken 未安装则回退到字符估算。
    """
    if not text:
        return 0

    enc = _get_tokenizer()
    if enc:
        return len(enc.encode(text))

    # 回退：粗略估算（中英混合约 2.5 字符/token）
    return int(len(text) / 2.5)


def count_message_tokens(content: str | None) -> int:
    """统计消息内容的 token 数量"""
    return count_tokens(content or "")
