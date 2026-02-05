"""测试实体管理重构"""
import asyncio
from src.agent_core.memory.domain.entity_info import EntityInfo
from src.agent_core.memory.domain.value_objects import EntityLink
from src.agent_core.memory.domain.memory import Memory as DomainMemory


def test_entity_info_creation():
    """测试 EntityInfo 创建"""
    print("测试 EntityInfo 创建...")

    # 正常创建
    info = EntityInfo(
        name="digital-mind",
        entity_type="project",
        relation_type="subject"
    )
    assert info.name == "digital-mind"
    assert info.entity_type == "project"
    assert info.relation_type == "subject"
    print("✓ EntityInfo 创建成功")

    # 测试验证
    try:
        EntityInfo(name="", entity_type="project")
        assert False, "应该抛出 ValueError"
    except ValueError as e:
        assert "name 不能为空" in str(e)
        print("✓ EntityInfo 验证正常")


def test_entity_link_validation():
    """测试 EntityLink 验证"""
    print("\n测试 EntityLink 验证...")

    # 有效的 entity_id
    link = EntityLink(
        entity_id="abc123",
        entity_type="project",
        entity_value="digital-mind"
    )
    assert link.entity_id == "abc123"
    print("✓ EntityLink 创建成功（有效 ID）")

    # 拒绝空 entity_id
    try:
        EntityLink(
            entity_id="",
            entity_type="project",
            entity_value="digital-mind"
        )
        assert False, "应该抛出 ValueError"
    except ValueError as e:
        assert "entity_id不能为空" in str(e)
        print("✓ EntityLink 拒绝空 ID")


def test_domain_memory_with_entity_infos():
    """测试 DomainMemory 使用 EntityInfo"""
    print("\n测试 DomainMemory 使用 EntityInfo...")

    entity_infos = [
        EntityInfo(
            name="digital-mind",
            entity_type="project",
            relation_type="subject"
        ),
        EntityInfo(
            name="FastAPI",
            entity_type="technology",
            relation_type="context"
        )
    ]

    memory = DomainMemory.create(
        user_id="test_user",
        content="用户的项目是 digital-mind，使用 FastAPI",
        memory_type="world",
        confidence=0.9,
        importance=0.8,
        entity_infos=entity_infos
    )

    # 初始时 entities 为空
    assert memory.entities == []
    print("✓ 初始 entities 为空")

    # entity_infos 存储在 metadata 中
    assert "_entity_infos" in memory.metadata
    assert len(memory.metadata["_entity_infos"]) == 2
    print("✓ entity_infos 存储在 metadata 中")


if __name__ == "__main__":
    print("=" * 60)
    print("实体管理重构测试")
    print("=" * 60)

    test_entity_info_creation()
    test_entity_link_validation()
    test_domain_memory_with_entity_infos()

    print("\n" + "=" * 60)
    print("✓ 所有测试通过！")
    print("=" * 60)
