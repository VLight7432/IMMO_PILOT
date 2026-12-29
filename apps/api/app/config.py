from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    expose_reset_tokens: bool = False
    property_completeness_enabled: bool = False
    database_url: str = "sqlite:///./immopilot.db"
    use_remote_database: bool = False
    cors_origins: str = (
        "http://localhost:5173,"
        "https://vlight7432.github.io,"
        "https://immo-pilot-qa-web.vercel.app"
    )
    auth0_domain: str = ""
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "documents"
    document_storage_provider: str = "auto"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_ids: str = ""
    supabase_db_url: str = ""
    supabase_db_password: str = ""
    document_storage_path: str = "./storage/documents"
    max_document_size_bytes: int = 20 * 1024 * 1024
    max_import_size_bytes: int = 10 * 1024 * 1024
    api_session_ttl_seconds: int = 3600
    antivirus_command: str = ""
    # OCR is opt-in. Local adapters are registered in-process; shell commands
    # are never assembled from user input.
    ocr_adapter: str = "none"
    tesseract_executable: str = ""
    ocr_timeout_seconds: int = 30
    map_provider: str = "osm"
    mapbox_access_token: str = ""
    geocoding_provider: str = "osm"
    geocoding_user_agent: str = "IMMO-PILOT/1.0"
    geocoding_timeout_seconds: int = 5
    geocoding_min_interval_seconds: float = 1.0
    geocoding_store_coordinates: bool = False
    backup_restore_tested: bool = False
    rgpd_policy_version: str = ""
    security_contact: str = ""
    sage_client_id: str = ""
    sage_client_secret: str = ""
    sage_redirect_uri: str = ""
    sage_authorization_url: str = ""
    sage_token_url: str = ""
    sage_scopes: str = "openid offline_access"
    sage_sync_enabled: bool = False
    esign_provider: str = "manual"
    esign_api_url: str = ""
    listing_provider: str = "manual"
    listing_api_url: str = ""
    messaging_provider: str = "none"
    messaging_api_url: str = ""
    open_banking_provider: str = "csv"
    open_banking_api_url: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        if self.app_env.lower() in {"production", "prod"} and "*" in origins:
            raise ValueError("CORS wildcard interdit en production avec des credentials.")
        if self.app_env.lower() in {"development", "dev"}:
            for origin in (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:3000",
                "http://127.0.0.1:3000",
            ):
                if origin not in origins:
                    origins.append(origin)
        return origins

settings = Settings()
