from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite:///./are.db"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "gemma3:4b"
    anthropic_api_key: str = ""
    # KoboldCpp is the local development default.  Other providers remain
    # selectable per request or through environment configuration.
    llm_provider: str = "koboldcpp"
    llm_base_url: str = ""
    llm_model: str = ""
    openai_api_key: str = ""

    voice_model_dir: str = "models/voice"
    whisper_model_size: str = "small"
    whisper_language: str = "en"
    whisper_no_speech_threshold: float = 0.6
    whisper_compute_type: str = "int8"
    default_voice_preset: str = "en_US-lessac-medium"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
