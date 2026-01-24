"""
对象序列化工具模块

提供将Python对象转换为JSON可序列化的格式的功能，
支持处理各种数据类型包括自定义类、数据类、枚举等。
"""

import json
import dataclasses
from datetime import datetime, date
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Union
from uuid import UUID


class ObjectSerializer:
    """通用对象序列化器"""

    @staticmethod
    def serialize(obj: Any, include_private: bool = False) -> Any:
        """
        将Python对象序列化为JSON可序列化的格式

        Args:
            obj: 要序列化的对象
            include_private: 是否包含私有属性（以_开头的属性）

        Returns:
            JSON可序列化的对象
        """
        if obj is None:
            return None

        # 基本类型直接返回
        if isinstance(obj, (str, int, float, bool)):
            return obj

        # 处理列表和元组
        if isinstance(obj, (list, tuple)):
            return [ObjectSerializer.serialize(item, include_private) for item in obj]

        # 处理字典
        if isinstance(obj, dict):
            return {
                ObjectSerializer.serialize(key, include_private):
                ObjectSerializer.serialize(value, include_private)
                for key, value in obj.items()
            }

        # 处理datetime
        if isinstance(obj, datetime):
            return obj.isoformat()

        # 处理date
        if isinstance(obj, date):
            return obj.isoformat()

        # 处理Decimal
        if isinstance(obj, Decimal):
            return float(obj)

        # 处理UUID
        if isinstance(obj, UUID):
            return str(obj)

        # 处理枚举
        if isinstance(obj, Enum):
            return obj.value

        # 处理数据类
        if dataclasses.is_dataclass(obj):
            return ObjectSerializer._serialize_dataclass(obj, include_private)

        # 处理普通对象
        return ObjectSerializer._serialize_object(obj, include_private)

    @staticmethod
    def _serialize_dataclass(obj: Any, include_private: bool = False) -> Dict[str, Any]:
        """序列化数据类"""
        result = {}
        for field in dataclasses.fields(obj):
            if not include_private and field.name.startswith('_'):
                continue
            value = getattr(obj, field.name)
            result[field.name] = ObjectSerializer.serialize(value, include_private)
        return result

    @staticmethod
    def _serialize_object(obj: Any, include_private: bool = False) -> Dict[str, Any]:
        """序列化普通对象"""
        result = {}

        # 尝试获取对象的__dict__
        if hasattr(obj, '__dict__'):
            for key, value in obj.__dict__.items():
                if not include_private and key.startswith('_'):
                    continue
                result[key] = ObjectSerializer.serialize(value, include_private)
        else:
            # 如果没有__dict__，尝试使用dir()获取属性
            for attr in dir(obj):
                if attr.startswith('_') and not include_private:
                    continue
                if attr in ('__class__', '__module__', '__doc__'):
                    continue
                try:
                    value = getattr(obj, attr)
                    # 过滤掉方法和可调用对象
                    if not callable(value):
                        result[attr] = ObjectSerializer.serialize(value, include_private)
                except (AttributeError, TypeError):
                    # 某些属性可能无法访问，跳过
                    pass

        return result


def to_json(obj: Any, include_private: bool = False, **kwargs) -> str:
    """
    将对象转换为JSON字符串

    Args:
        obj: 要序列化的对象
        include_private: 是否包含私有属性
        **kwargs: 传递给json.dumps的其他参数

    Returns:
        JSON字符串
    """
    serialized_obj = ObjectSerializer.serialize(obj, include_private)
    return json.dumps(serialized_obj, **kwargs)


def to_dict(obj: Any, include_private: bool = False) -> Union[Dict, List, Any]:
    """
    将对象转换为字典（或其他JSON可序列化格式）

    Args:
        obj: 要序列化的对象
        include_private: 是否包含私有属性

    Returns:
        字典或其他JSON可序列化格式
    """
    return ObjectSerializer.serialize(obj, include_private)


# 兼容性别名
serialize = to_dict
