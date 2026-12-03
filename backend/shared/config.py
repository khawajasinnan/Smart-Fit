"""Settings shared by every SmartFit backend service.

Values come from environment variables (docker compose / Kubernetes) or, in
local development, from the single .env at the repository root. Each service
only reads the fields it needs; unknown variables are ignored.
"""

from pathlib import Path

from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _repo_root_env() -> Path | None:
    # backend/shared/config.py -> parents[2] is the repository root. Inside a
    # container the path is shorter and there is no .env file — that's fine,
    # pydantic-settings simply skips a missing env_file.
    parents = Path(__file__).resolve().parents
    return parents[2] / ".env" if len(parents) > 2 else None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_repo_root_env(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── General ──
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "*"
    debug: bool = True

    # ── Supabase ──
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_jwt_secret: str = ""  # optional: legacy HS256 projects only
    # Service-role key: backend services only (Storage uploads, catalog and
    # config writes). Never shipped to the Flutter app.
    supabase_service_key: str = ""
    storage_bucket_tryon: str = "tryon-results"  # private bucket
    storage_bucket_hairstyle: str = "hairstyle-previews"  # private bucket
    signed_url_ttl_seconds: int = 3600

    # ── Gateway ──
    auth_required: bool = False
    admin_emails: str = "smartfit.pk1@gmail.com"
    max_body_bytes: int = 25_000_000
    proxy_timeout_seconds: float = 85.0
    rate_limit_chat_per_min: int = 20
    rate_limit_recommend_per_min: int = 10
    rate_limit_cv_per_min: int = 6
    rate_limit_default_per_min: int = 60
    rate_limit_face_check_per_min: int = 150  # camera frames while lining up (~2 a second)
    rate_limit_hairstyle_per_min: int = 10
    cv_analysis_url: str = "http://cv-analysis:8001"
    recommendation_url: str = "http://recommendation:8002"
    chat_orchestrator_url: str = "http://chat-orchestrator:8004"
    tryon_url: str = "http://tryon:8005"
    hairstyle_url: str = "http://hairstyle:8006"
    scoring_url: str = "http://scoring:8007"

    # ── Recommendation / scraper ──
    scraper_url: str = "http://scraper:8003"
    scraper_timeout_seconds: float = 75.0
    scrape_request_timeout: float = 30.0
    # Whole live search, all brands: whatever answered by then is returned.
    # Must stay below scraper_timeout_seconds (recommendation -> scraper).
    scrape_deadline_seconds: float = 45.0
    max_products_per_brand: int = 10
    max_total_products: int = 30
    # Re-check price and stock on the store before showing a product (spec §23.12).
    live_check_enabled: bool = True
    # Spec §23.25: LightGBM ranks + Random Forest validates the recommendations
    # (falls back to the rule ranking when false or when the models aren't trained).
    learned_ranking_enabled: bool = True
    # Spec §23.26: automatic learning from real users. Every AUTO_RETRAIN_HOURS
    # the services check for new feedback; with at least AUTO_RETRAIN_MIN_FEEDBACK
    # new reactions they retrain, and a new model replaces the current one only
    # if it is at least as good on held-out real feedback. 0 hours = off.
    auto_retrain_hours: float = 24.0
    auto_retrain_min_feedback: int = 50
    auto_retrain_min_look_ratings: int = 20
    # What the learned ranker showed each signed-in user (model inputs only),
    # joined with their loves / "not for me" to make real training rows.
    impression_logging_enabled: bool = True
    impression_retention_days: int = 180

    # ── Chat orchestrator (Gemini; LLM_API_KEY is accepted as an alias) ──
    gemini_api_key: str = Field("", validation_alias=AliasChoices("GEMINI_API_KEY", "LLM_API_KEY"))
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: float = 55.0
    # 2 Dec 2026 (the user's choice): NVIDIA's Nemotron Super VL answers the stylist chat first and Gemini
    # takes over only when NVIDIA fails (down, limit, timeout). Thinking off: 2.6 s instead of 23 s per
    # reply, same tags. NVIDIA_API_KEY lives in the root .env only, never in the app.
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_chat_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    nvidia_thinking: bool = False
    nvidia_timeout_seconds: float = 45.0
    # the same vision model looks at every finished try-on picture and warns about visible faults
    nvidia_tryon_review: bool = True
    nvidia_review_timeout_seconds: float = 30.0
    # a picture the check finds faulty is drawn once more (another seed); the better one is shown
    tryon_ai_retry: bool = True
    # the hairstyle suggestions are picked by the same NVIDIA vision model, from the rules' order (2 Dec 2026)
    hairstyle_ai_stylist: bool = True
    # Qwen-Image-Edit-2511 draws the hairstyles (services/hairstyle/qwen_hair_app.py, one H100 per style);
    # HairFast draws any it misses. Its cold start is ~110 s, so it gets most of the GPU time budget.
    hairstyle_qwen: bool = True
    hairstyle_qwen_app: str = "smartfit-qwenhair"
    hairstyle_qwen_timeout_seconds: float = 250.0  # a cold start: ~110 s loading + drawing

    # ── CV analysis ──
    cv_allowed_image_hosts: str = ""  # comma-separated; the Supabase host is always allowed
    cv_max_image_bytes: int = 8_000_000
    cv_max_image_side: int = 1600

    # ── Models / Hugging Face ──
    huggingface_token: str = ""  # only for gated downloads; never logged

    # ── Try-on (the only GPU service) ──
    # IDM-VTON, chosen by the baseline comparison (spec §8.1, §23.8;
    # docs/evaluation/tryon_model_selection.md). The service refuses to load
    # a model while this is empty.
    tryon_model_name: Literal["", "idm-vton"] = ""
    tryon_lora_adapter_path: str = ""
    lora_weights_enabled: bool = False
    gpu_device: str = "cuda:0"
    max_concurrent_tryon_jobs: int = 1
    # Where try-on images are generated: "modal" = the GPU app in
    # services/tryon/modal_app.py (deployed with `modal deploy`), "mock" = TEST
    # MODE placeholder images for building the app without a GPU, "" = off
    # (the service answers 503 "not connected yet").
    tryon_backend: Literal["", "modal", "mock"] = ""
    tryon_modal_app: str = "smartfit-tryon"
    tryon_modal_class: str = "TryOn"
    # The 3D turn of a finished try-on (services/tryon/spin3d.py, 2 Dec 2026): LHM on the GPU app
    # services/tryon/spin360_app.py deployed as this name; follows TRYON_BACKEND (modal / mock / off).
    spin3d_enabled: bool = True
    # 2 Dec 2026: PSHuman (services/tryon/pshuman_app.py) replaced LHM ("smartfit-spin3d"): truer pose, shape and
    # print all round, chosen by the user after a side-by-side test
    spin3d_modal_app: str = "smartfit-pshuman"
    # Hairstyle previews (spec §23.27): "modal" = HairFastGAN on the GPU app in
    # services/hairstyle/modal_app.py (real hair transfer, the user's own hair
    # replaced); "" = the CPU 2D overlay only.
    hairstyle_backend: Literal["", "modal"] = ""
    # 3 Dec 2026, the user: "use a simple api key for hairstyle ... don't use modal credits". Which engine
    # draws the hairstyle previews: "auto" = LightX when LIGHTX_API_KEY is set (else the 2D overlay);
    # "modal" = our own GPU apps (Qwen + HairFast, costs Modal credits); "overlay" = the 2D overlay only.
    # 3 Dec 2026: "modal" (Qwen) by default again: the user's LightX key answered 403 (credits used up)
    hairstyle_engine: Literal["auto", "lightx", "modal", "overlay"] = "modal"
    lightx_api_key: str = ""
    hairstyle_modal_app: str = "smartfit-hairstyle"
    hairstyle_modal_class: str = "HairFast"
    # a cold GPU (the first request after a quiet spell) loads HairFast in ~2 min before drawing
    # (24 Nov 2026: 150 s fell back to the 2D overlay on the first "Complete your look")
    hairstyle_gpu_timeout_seconds: float = 330.0
    # Categories that use the DressCode LoRA adapter (spec §23.20); the rest use the base model.
    tryon_lora_categories: str = "upper,lower,dress"
    tryon_lora_version: str = "dresscode-v1"
    # 25 Nov 2026: 40 (was 30): finer collars and folds, a gharara's knee gathers came out; about +10 s
    tryon_steps: int = 40
    tryon_seed: int = 42
    tryon_seconds_per_view: int = (
        30  # shown to the user as the estimate (measured 13 Nov: ~21 s per side on an A10G, plus transfer)
    )
    tryon_mock_delay_seconds: float = 4.0
    tryon_job_ttl_seconds: int = 7200
    rate_limit_tryon_per_min: int = 4

    # ── Scraper ──
    scraper_user_agent: str = "SmartFitFYP/1.0 (academic project)"
    scraper_rate_limit_seconds: float = 2.0
    catalog_max_products: int = 600  # per brand per refresh: its newest in-stock adult clothing
    # Scheduled catalog refresh in the scraper service (0 = off; tests set 0).
    catalog_refresh_hours: float = 6.0
    catalog_refresh_start_delay_seconds: float = 120.0
    # Where the stores are read from: "local" = this machine, "modal" = the
    # cloud runner in services/scraper/modal_app.py (same polite rules; used
    # because Shopify rate-limits the developer's home IP, 13 Nov 2026).
    scraper_backend: Literal["local", "modal"] = "local"
    scraper_modal_app: str = "smartfit-scraper"
    # Remembers when the last scheduled refresh started, so restarting the
    # services doesn't start a new full refresh every time.
    catalog_refresh_state_path: str = str(Path(__file__).resolve().parents[1] / "data" / "catalog_refresh_state.json")

    # ── Catalog + recommendation (FashionCLIP) ──
    # Where the catalog lives: "auto" = Supabase when SUPABASE_SERVICE_KEY is
    # set, else the local snapshot; "snapshot"/"supabase" force one.
    catalog_store: Literal["auto", "supabase", "snapshot"] = "auto"
    # Local catalog snapshot, used when Supabase service access isn't configured.
    catalog_snapshot_path: str = str(Path(__file__).resolve().parents[1] / "data" / "catalog.jsonl")
    # 2 Dec 2026: the recommendation service's last good catalog on disk, read at start-up so a request
    # that arrives while the 29k-product catalog is still loading is answered from it (Home showed
    # "0 products" after every restart). Empty = off (tests).
    catalog_warm_cache_path: str = str(Path(__file__).resolve().parents[1] / "data" / "catalog_warm.json.gz")
    embedding_cache_path: str = str(
        Path(__file__).resolve().parents[1] / "services" / "recommendation" / "cache" / "embeddings.parquet"
    )
    fashionclip_model: str = "hf-hub:Marqo/marqo-fashionCLIP"
    # Load FashionCLIP + sync the catalog index at start-up (off in tests).
    fashionclip_autoload: bool = True
    # Compare FashionCLIP ordering after app results are sent; never changes the live ranking.
    fashionclip_app_shadow_enabled: bool = True
    # Brands whose product images FashionCLIP embeds (comma-separated keys; empty = all). 1 Dec 2026: all
    # (scripts/index_catalog_images.py did the first ~29k pictures; a sync then only adds new ones).
    fashionclip_retailers: str = ""
    # How much FashionCLIP's picture match counts in the app's ranking (services/recommendation/
    # visual_match.py): 0 = off (the learned models alone), 1 = pictures alone.
    fashionclip_ranking_weight: float = 0.3
    # The contact email on the public /privacy and /data-deletion pages (gateway/routers/legal_router.py);
    # empty = no contact line.
    support_email: str = ""
    recommend_top_n: int = 10

    @field_validator("debug", mode="before")
    @classmethod
    def parse_debug_mode(cls, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"release", "prod", "production", "false", "0", "no", "off"}:
                return False
            if normalized in {"debug", "dev", "development", "true", "1", "yes", "on"}:
                return True
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]


settings = Settings()
