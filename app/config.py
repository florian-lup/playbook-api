from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    perplexity_api_key: str
    supabase_url: str = ""
    auth_disabled: bool = False
    # The overlay calls this API from the Vite dev server and, once bundled,
    # from the Tauri webview. A wildcard origin is rejected when credentials
    # are allowed, so the origins are listed.
    cors_origins: list[str] = [
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "http://tauri.localhost",
        "https://tauri.localhost",
        "tauri://localhost",
    ]
    rate_limit: str = "5/minute"


settings = Settings()  # type: ignore[call-arg]
