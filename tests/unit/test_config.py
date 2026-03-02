"""配置管理测试"""
import pytest
from _pytest.monkeypatch import MonkeyPatch
from src._infrastructure.config import Settings, MemorySettings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: MonkeyPatch):
    """自动清理环境变量，确保测试隔离"""
    env_vars = [
        "DATABASE_URL", "REDIS_URL", "APP_ENV", "LLM_PROVIDER", "LLM_MODEL",
        "SANDBOX_EXECUTOR_TYPE", "OPENSANDBOX_TIMEOUT", "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY", "QWEN_API_KEY", "OLLAMA_BASE_URL", "OLLAMA_MODEL",
    ]
    for var in env_vars:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("APP_ENV", "testing")


class TestMemorySettings:
    def test_default_values(self):
        settings = MemorySettings()
        assert settings.model == "gpt-5.2"
        assert settings.top_k == 5
        assert settings.confidence_threshold == 0.5
        assert settings.enable_reflection is True

    def test_retriever_weights_default(self):
        settings = MemorySettings()
        assert settings.retriever_weights == {
            "vector": 1.0,
            "keyword": 0.8,
            "entity": 0.6,
        }

    def test_custom_values(self):
        settings = MemorySettings(
            model="gpt-4",
            top_k=10,
            confidence_threshold=0.7,
        )
        assert settings.model == "gpt-4"
        assert settings.top_k == 10
        assert settings.confidence_threshold == 0.7


class TestSettings:
    def test_database_url_from_env(self, monkeypatch: MonkeyPatch):
        monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/testdb")
        settings = Settings()
        assert settings.database.database_url == "postgresql://localhost/testdb"

    def test_llm_provider_from_env(self, monkeypatch: MonkeyPatch):
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        settings = Settings()
        assert settings.llm.llm_provider == "anthropic"

    def test_sandbox_executor_from_env(self, monkeypatch: MonkeyPatch):
        monkeypatch.setenv("SANDBOX_EXECUTOR_TYPE", "docker")
        settings = Settings()
        assert settings.sandbox.sandbox_executor_type == "docker"

    def test_redis_url_from_env(self, monkeypatch: MonkeyPatch):
        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/5")
        settings = Settings()
        assert settings.redis.redis_url == "redis://localhost:6379/5"

    def test_sandbox_defaults(self):
        settings = Settings()
        assert settings.sandbox.sandbox_executor_type == "opensandbox"
        assert settings.sandbox.sandbox_max_containers == 50
        assert settings.sandbox.opensandbox.opensandbox_timeout == 300

    def test_settings_loads_from_env(self, monkeypatch: MonkeyPatch):
        monkeypatch.setenv("DEBUG", "true")
        monkeypatch.setenv("MAX_ITERATIONS", "15")
        settings = Settings()
        assert settings.app.debug is True
        assert settings.llm.max_iterations == 15

    def test_nested_structure(self):
        settings = Settings()
        assert hasattr(settings, "app")
        assert hasattr(settings, "llm")
        assert hasattr(settings, "database")
        assert hasattr(settings, "redis")
        assert hasattr(settings, "sandbox")
        assert hasattr(settings, "storage")
        assert hasattr(settings, "embedding")
        assert hasattr(settings, "memory")
