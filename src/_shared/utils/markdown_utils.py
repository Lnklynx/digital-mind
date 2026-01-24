"""Markdown 工具函数"""
import re


def fix_nested_code_fences(content: str) -> str:
    """
    修复嵌套代码块问题。

    当代码块内部包含 ``` 标记时，将外层 fence 升级为更长的 fence，
    确保 Markdown 解析器能正确识别代码块边界。

    例如：
    ```python
    prompt = '''
    ```json
    {"key": "value"}
    ```
    '''
    ```

    会被转换为：
    ````python
    prompt = '''
    ```json
    {"key": "value"}
    ```
    '''
    ````
    """
    lines = content.split('\n')
    result = []
    i = 0

    def is_prose_content(line: str) -> bool:
        """判断是否是普通文本内容（非代码）"""
        if not line:
            return False
        return bool(
            re.match(r'^[A-Z\u4e00-\u9fa5*]', line) or
            re.match(r'^\d+\.\s', line) or
            re.match(r'^[-+]\s', line)
        )

    def find_next_non_empty(start_idx: int) -> str | None:
        """找到下一个非空行"""
        for k in range(start_idx, len(lines)):
            if lines[k].strip():
                return lines[k]
        return None

    while i < len(lines):
        line = lines[i]
        start_match = re.match(r'^(`{3,})(\w*)$', line)

        if start_***REMOVED***
            fence_len = len(start_match.group(1))
            lang = start_match.group(2)
            end_index = -1

            for j in range(i + 1, len(lines)):
                end_match = re.match(r'^(`{3,})$', lines[j])
                if end_match and len(end_match.group(1)) >= fence_len:
                    after_line = lines[j + 1] if j + 1 < len(lines) else None
                    is_valid_end = False

                    if after_line is None:
                        is_valid_end = True
                    elif after_line == '':
                        next_non_empty = find_next_non_empty(j + 2)
                        is_valid_end = next_non_empty is None or is_prose_content(next_non_empty)
                    else:
                        is_valid_end = is_prose_content(after_line)

                    if is_valid_end:
                        end_index = j
                        break

            if end_index == -1:
                for j in range(i + 1, len(lines)):
                    if re.match(r'^(`{3,})$', lines[j]):
                        end_index = j
                        break

            if end_index == -1:
                result.append(line)
                i += 1
            else:
                code_lines = lines[i + 1:end_index]
                code_content = '\n'.join(code_lines)
                inner_fences = re.findall(r'`{3,}', code_content)
                max_inner_len = max((len(f) for f in inner_fences), default=0)

                if max_inner_len >= fence_len:
                    new_fence = '`' * (max_inner_len + 1)
                    result.append(f'{new_fence}{lang}')
                    result.extend(code_lines)
                    result.append(new_fence)
                else:
                    result.append(line)
                    result.extend(code_lines)
                    result.append(lines[end_index])
                i = end_index + 1
        else:
            result.append(line)
            i += 1

    return '\n'.join(result)
