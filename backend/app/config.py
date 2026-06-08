from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite:///./are.db"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "gemma3:4b"
    anthropic_api_key: str = ""
    llm_provider: str = "ollama"
    llm_base_url: str = ""
    llm_model: str = ""
    openai_api_key: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
