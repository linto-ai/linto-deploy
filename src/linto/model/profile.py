"""Profile configuration model."""

from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class DeploymentBackend(str, Enum):
    """Deployment backend type."""

    COMPOSE = "compose"
    SWARM = "swarm"
    K3S = "k3s"


class TLSMode(str, Enum):
    """TLS mode for deployment."""

    OFF = "off"
    MKCERT = "mkcert"
    ACME = "acme"
    CUSTOM = "custom"


class StreamingSTTVariant(str, Enum):
    """Streaming STT model variants."""

    WHISPER = "whisper"
    KALDI_FRENCH = "kaldi-french"
    NEMO_FRENCH = "nemo-french"
    NEMO_ENGLISH = "nemo-english"
    NEMO_TDT_V3 = "nemo-tdt-v3"
    KYUTAI = "kyutai"


class GPUArchitecture(str, Enum):
    """GPU architecture for Kyutai."""

    HOPPER = "hopper"  # H100
    ADA = "ada"  # RTX 40xx
    AMPERE = "ampere"  # RTX 30xx, A100


class GPUMode(str, Enum):
    """GPU sharing mode for Kubernetes deployments."""

    NONE = "none"  # No GPU
    EXCLUSIVE = "exclusive"  # 1 GPU per pod
    TIME_SLICING = "time-slicing"  # Share GPU via time-slicing
    TIMESLICING = "timeslicing"  # Alias for time-slicing (backwards compat)


class VllmInstance(BaseModel):
    """A vLLM GPU inference server instance."""

    name: str
    enabled: bool = True
    image: str = "vllm/vllm-openai:nightly"
    model: str = ""
    model_cache_path: str = ""  # Per-instance hostPath for HuggingFace cache
    extra_args: list[str] = []
    extra_pip_packages: str = ""  # e.g. "soundfile soxr librosa" for Voxtral
    gpu_memory_utilization: float = 0.90
    node_selector: dict[str, str] = {}
    tolerations: list[dict] = []
    replicas: int = 1
    resources: dict | None = None  # k8s resources; None → renderer default
    hugging_face_token: str = ""  # for gated model downloads (e.g. Voxtral realtime)
    # NVIDIA MPS (Multi-Process Service): share ONE GPU between concurrent vLLM
    # processes (e.g. voxtral + translategemma on the L40S) with real parallelism
    # (kernels from both run on different SMs) instead of time-slicing (separate
    # CUDA contexts the GPU alternates between + context-switch cost). Renders
    # CUDA_MPS_PIPE_DIRECTORY + a hostPath mount of the pipe dir into the pod;
    # requires the host MPS control daemon (gpu role nvidia-mps.service) on the node.
    mps_enabled: bool = False
    mps_pipe_dir: str = "/tmp/nvidia-mps"


class ProfileConfig(BaseModel):
    """Configuration for a deployment profile."""

    name: str = Field(default="dev", min_length=1, max_length=32)
    domain: str = Field(default="localhost")

    # Embedded kubeconfig for cluster access
    kubeconfig: dict | None = Field(default=None)
    image_tag: str = Field(default="latest-unstable")
    # Individual service tags (overrides image_tag for specific services)
    service_tags: dict[str, str] = Field(default_factory=dict)
    # Full per-service image override "registry/repo:tag" (overrides repository+tag,
    # e.g. to deploy a feature-branch image from a private registry on a staging env)
    service_images: dict[str, str] = Field(default_factory=dict)
    # Private image registry for service_images (used to create an imagePullSecret)
    registry_url: str | None = Field(default=None)
    registry_user: str | None = Field(default=None)
    registry_password: str | None = Field(default=None)
    tls_mode: TLSMode = Field(default=TLSMode.MKCERT)

    # Deployment backend
    backend: DeploymentBackend = Field(default=DeploymentBackend.COMPOSE)

    # GPU mode (for Kubernetes)
    gpu_mode: GPUMode = Field(default=GPUMode.NONE)

    # Service toggles
    studio_enabled: bool = Field(default=True)
    studio_api_replicas: int = Field(default=4, ge=1)
    studio_frontend_env: dict[str, str] = Field(default_factory=dict)
    # CronJob running studio-tasks (deletion of expired media). Runs use the API key
    # (system administrator) or, without one, the super administrator account.
    studio_tasks_enabled: bool = Field(default=False)
    studio_tasks_schedule: str = Field(default="0 * * * *")
    studio_tasks_api_key: str | None = Field(default=None)
    # Vue 3 collaborative editor (Hocuspocus). Loads the EditorHandler component in
    # studio-api + a dedicated /ws/editor ingress to the API. Off by default; only
    # turn on with a studio image that ships @hocuspocus/server (e.g. staging/vue3).
    collaborative_editor_enabled: bool = Field(default=False)
    stt_enabled: bool = Field(default=True)

    # STT settings
    security_level: str = Field(default="0")
    # Optional confidentiality level for the secondary NeMo/Parakeet model.
    # Falls back to security_level when unset, so a cluster only diverges the
    # two models' levels when it explicitly opts in (e.g. staging's gating demo).
    nemo_security_level: str | None = Field(default=None)
    # Whisper decoding hints. None keeps the chart defaults (LINAGORA vocabulary),
    # "" disables the hint (safe with linto-stt >= 2.1.1, which drops empty prompts).
    whisper_prompt: str | None = Field(default=None)
    whisper_hotwords: str | None = Field(default=None)
    # Name of the Whisper transcription service shown in Studio, per locale
    # ({"fr": ..., "en": ...}). None keeps "Whisper Large V3".
    whisper_display_name: dict[str, str] | None = Field(default=None)

    # Nemotron diarization (NVIDIA Nemotron 3 Diarization, up to 8 speakers, GPU Ampere or
    # newer). Runs next to pyannote: transcription services route to Nemotron and fall back
    # to pyannote above 7 speakers, on saturation or failure. pyannote then keeps one
    # worker (first GPU). Requires stt_enabled and a GPU. Off by default.
    nemotron_diarization_enabled: bool = Field(default=False)
    # Live diarization over websocket on the Nemotron workers (client: the Transcriber of
    # linto-studio-plugins). Requires nemotron_diarization_enabled. Off by default.
    nemotron_live_enabled: bool = Field(default=False)
    nemotron_live_max_sessions: int = Field(default=16)
    nemotron_live_token: str | None = Field(default=None)

    # Speaker identification (Qdrant voiceprint store + studio-api/frontend wiring).
    # Requires stt_enabled (diarization is the embedding service). Off by default.
    speaker_identification_enabled: bool = Field(default=False)
    speaker_id_api_token: str | None = Field(default=None)
    speaker_id_consent_version: str | None = Field(default=None)

    # Per-service image override "registry/repo:tag" (overrides repository+tag,
    # e.g. to deploy a feature-branch image from a private registry on staging).
    # Consumed by the staging CI/CD image-override + imagePullSecret logic.
    service_images: dict[str, str] = Field(default_factory=dict)
    # Private image registry for service_images (used to create an imagePullSecret)
    registry_url: str | None = Field(default=None)
    registry_user: str | None = Field(default=None)
    registry_password: str | None = Field(default=None)

    # Live Session
    live_session_enabled: bool = Field(default=False)
    streaming_stt_variants: list[StreamingSTTVariant] = Field(default_factory=list)
    kyutai_gpu_architecture: GPUArchitecture | None = Field(default=None)
    session_transcriber_replicas: int = Field(default=4, ge=1)
    bot_service_replicas: int = Field(default=1, ge=1)
    # Native Visio bot (La Suite Meet live captions)
    visio_bot_service_enabled: bool = Field(default=False)
    visio_bot_service_replicas: int = Field(default=1, ge=1)
    visio_bot_livekit_allowed_hosts: list[str] = Field(default_factory=list)

    # Translator (external translation service)
    translator_enabled: bool = Field(default=False)
    translator_name: str | None = Field(default="gemma")
    translator_provider: str | None = Field(default="translategemma")
    translator_endpoint: str | None = Field(default=None)
    translator_model: str | None = Field(default="Infomaniak-AI/vllm-translategemma-4b-it")
    # Live subtitling: refresh cadence (ms) of the in-progress sentence for the
    # redesigned translator. 0 = finals/punctuation only; N>0 = live tail.
    translator_tail_live_ms: int = Field(default=0)
    # Subtitle banner pacing (chars/second). 0 = off; N>0 = drip partials at
    # reading speed and hold finals until the display catches up. Combine with
    # translator_tail_live_ms > 0 for the low-latency tail mode.
    translator_banner_cps: int = Field(default=0)
    # One translator Deployment per instance: name (DNS label, 52 chars max) -> env overriding the common one.
    translator_instances: dict[str, dict[str, str]] = Field(default_factory=dict)

    # vLLM GPU inference servers (linto-vllm chart; e.g. the BM-hosted Voxtral/TranslateGemma)
    vllm_instances: list[VllmInstance] = Field(default_factory=list)
    # High-capacity vLLM on a dedicated node (e.g. L40S). Deployed as a SEPARATE Helm
    # release (linto-vllm-hc) so redeploying it never shares blast radius with the BM
    # vLLM (vllm_instances). See charts/linto-vllm-hc.
    vllm_hc_instances: list[VllmInstance] = Field(default_factory=list)

    # LLM
    llm_enabled: bool = Field(default=False)
    llm_chat_service_id: str | None = Field(default=None)
    openai_api_base: str | None = Field(default=None)
    openai_api_token: str | None = Field(default=None)
    vllm_enabled: bool = Field(default=False)

    # ACME TLS
    acme_email: str | None = Field(default=None)

    # Custom TLS certs
    custom_cert_path: str | None = Field(default=None)
    custom_key_path: str | None = Field(default=None)

    # Secrets (auto-generated if not provided)
    redis_password: str | None = Field(default=None)
    jwt_secret: str | None = Field(default=None)
    jwt_refresh_secret: str | None = Field(default=None)
    super_admin_email: str = Field(default="admin@linto.local")
    super_admin_password: str | None = Field(default=None)

    # Session secrets
    session_postgres_password: str | None = Field(default=None)
    session_crypt_key: str | None = Field(default=None)

    # LLM secrets
    llm_postgres_password: str | None = Field(default=None)
    llm_redis_password: str | None = Field(default=None)

    # K3S-specific settings
    k3s_namespace: str = Field(default="linto")
    k3s_storage_class: str | None = Field(default=None)
    k3s_install_cert_manager: bool = Field(default=False)
    k3s_tls_secret_name: str = Field(default="linto-tls")
    k3s_database_host_path: str | None = Field(default=None)
    k3s_files_host_path: str | None = Field(default=None)
    k3s_database_node_selector: dict[str, str] | None = Field(default=None)

    # GPU settings (for multi-GPU setups)
    gpu_count: int = Field(default=1, ge=1)
    gpu_slices_per_gpu: int = Field(default=4, ge=1)  # For time-slicing mode

    # K3S additional settings
    k3s_database_node_role: str | None = Field(default=None)  # Node label for database placement

    # Dedicated GPU node for STT/whisper/diarization workers. When set (e.g.
    # "stt"), the GPU worker deployments get nodeSelector {linto.ai/gpu-role:
    # <role>} + a toleration for taint linto.ai/dedicated=<role>:NoSchedule, so
    # the GPU node carries ONLY GPU workloads and CPU/live pods (e.g. the SRT
    # transcriber, whose UDP packets die crossing the overlay) never land there.
    # Mirrors the bm3=asr / bm4=translation / gpu-2=vllm-l40s dedicated scheme.
    stt_gpu_node_role: str | None = Field(default=None)

    # Monitoring
    monitoring_enabled: bool = Field(default=False)  # Prometheus + Grafana stack

    # LLM additional secrets
    llm_encryption_key: str | None = Field(default=None)
    llm_admin_username: str = Field(default="admin")
    llm_admin_password: str | None = Field(default=None)

    # SMTP Configuration
    smtp_enabled: bool = Field(default=False)
    smtp_host: str | None = Field(default=None)
    smtp_port: int = Field(default=465)
    smtp_secure: bool = Field(default=True)
    smtp_require_tls: bool = Field(default=True)
    smtp_auth: str | None = Field(default=None)
    smtp_password: str | None = Field(default=None)
    smtp_no_reply_email: str | None = Field(default=None)

    # Google OIDC
    oidc_google_enabled: bool = Field(default=False)
    oidc_google_client_id: str | None = Field(default=None)
    oidc_google_client_secret: str | None = Field(default=None)

    # GitHub OIDC
    oidc_github_enabled: bool = Field(default=False)
    oidc_github_client_id: str | None = Field(default=None)
    oidc_github_client_secret: str | None = Field(default=None)

    # Native OIDC (Linagora)
    oidc_native_type: str | None = Field(default=None)  # "linagora" or "eu"
    oidc_native_client_id: str | None = Field(default=None)
    oidc_native_client_secret: str | None = Field(default=None)
    oidc_native_url: str | None = Field(default=None)
    oidc_native_scope: str = Field(default="openid,email,profile")
    # Key encrypting the OIDC auth cookie and the organizations' own SSO secrets.
    # None = the image default (shared, insecure). Never change it once organizations
    # have configured their SSO: their stored secrets would no longer decrypt.
    sso_encryption_key: str | None = Field(default=None)

    # Studio organization defaults — comma-separated subset of upload/summary/session.
    # None = let the image .envdefault apply (currently "upload,summary,session").
    organization_default_permissions: str | None = Field(default=None)

    # Extra CORS origins for studio-api, on top of <scheme>://<domain> (e.g. mobile apps:
    # "https://localhost", "capacitor://localhost"). Matched exactly by studio-api (scheme + host + port).
    studio_cors_extra_origins: list[str] = Field(default_factory=list)

    # SaaS mode: studio-api runs the private lintoai/studio-api-saas image with the
    # CloudService component, the frontend switches to VUE_APP_MODE=cloud. Off by default.
    saas_enabled: bool = Field(default=False)
    # Plan of an organization without a subscription. None = the plugin default (free plan).
    saas_default_plan_key: str | None = Field(default=None)
    # "live" needs both Stripe secrets; "fake" accepts unsigned webhooks, never for production.
    stripe_mode: str = Field(default="live")
    stripe_secret_key: str | None = Field(default=None)
    stripe_webhook_secret: str | None = Field(default=None)
    # Docker Hub account pulling the private SaaS image (read-only access token)
    dockerhub_user: str | None = Field(default=None)
    dockerhub_token: str | None = Field(default=None)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate profile name: alphanumeric and hyphens only."""
        import re

        if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9-]*$", v):
            msg = "Profile name must be alphanumeric with optional hyphens"
            raise ValueError(msg)
        return v

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, v: str) -> str:
        """Validate domain is a valid hostname or localhost."""
        import re

        if v == "localhost":
            return v
        # Simple hostname validation (RFC 952/1123 compliant)
        hostname_pattern = (
            r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
            r"(\.[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$"
        )
        if not re.match(hostname_pattern, v):
            msg = "Invalid hostname format"
            raise ValueError(msg)
        return v

    @field_validator("super_admin_email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        import re

        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        if not re.match(email_pattern, v):
            msg = "Invalid email format"
            raise ValueError(msg)
        return v

    @field_validator("super_admin_password")
    @classmethod
    def validate_password(cls, v: str | None) -> str | None:
        """Validate password minimum length when provided."""
        if v is not None and len(v) < 8:
            msg = "Password must be at least 8 characters"
            raise ValueError(msg)
        return v

    @field_validator("translator_instances")
    @classmethod
    def validate_translator_instances(cls, v: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        """Validate translator instance names: translator-<name> must fit a 63-character label value."""
        import re

        for name in v:
            if not re.fullmatch(r"[a-z0-9]([-a-z0-9]{0,50}[a-z0-9])?", name):
                msg = f"Translator instance name {name!r} must be a DNS label of at most 52 characters"
                raise ValueError(msg)
        return v

    @model_validator(mode="after")
    def validate_profile(self) -> "ProfileConfig":
        """Validate profile configuration constraints."""
        # At least one service must be enabled
        if not self.studio_enabled and not self.stt_enabled and not self.live_session_enabled and not self.llm_enabled:
            msg = "At least one service must be enabled (Studio, STT, Live Session, or LLM)"
            raise ValueError(msg)

        # Kyutai requires GPU architecture
        if self.live_session_enabled and StreamingSTTVariant.KYUTAI in self.streaming_stt_variants:
            if self.kyutai_gpu_architecture is None:
                msg = "Kyutai streaming STT requires kyutai_gpu_architecture to be set"
                raise ValueError(msg)

        # Note: openai_api_base and openai_api_token are optional for LLM Gateway v2
        # (they're configured directly in Helm values if needed for external APIs)

        # ACME requires email
        if self.tls_mode == TLSMode.ACME and not self.acme_email:
            msg = "ACME TLS mode requires acme_email"
            raise ValueError(msg)

        # Custom TLS requires cert and key paths
        if self.tls_mode == TLSMode.CUSTOM:
            if not self.custom_cert_path or not self.custom_key_path:
                msg = "Custom TLS mode requires custom_cert_path and custom_key_path"
                raise ValueError(msg)

        # SMTP validation
        if self.smtp_enabled:
            if not self.smtp_host:
                msg = "SMTP host is required when SMTP is enabled"
                raise ValueError(msg)
            if not self.smtp_auth:
                msg = "SMTP auth user is required when SMTP is enabled"
                raise ValueError(msg)
            if not self.smtp_no_reply_email:
                msg = "No-reply email is required when SMTP is enabled"
                raise ValueError(msg)

        # Google OIDC validation
        if self.oidc_google_enabled:
            if not self.oidc_google_client_id:
                msg = "Google client ID is required when Google OIDC is enabled"
                raise ValueError(msg)
            if not self.oidc_google_client_secret:
                msg = "Google client secret is required when Google OIDC is enabled"
                raise ValueError(msg)

        # GitHub OIDC validation
        if self.oidc_github_enabled:
            if not self.oidc_github_client_id:
                msg = "GitHub client ID is required when GitHub OIDC is enabled"
                raise ValueError(msg)
            if not self.oidc_github_client_secret:
                msg = "GitHub client secret is required when GitHub OIDC is enabled"
                raise ValueError(msg)

        # Native OIDC validation
        if self.oidc_native_type:
            if self.oidc_native_type not in ["linagora", "eu"]:
                msg = "Native OIDC type must be 'linagora' or 'eu'"
                raise ValueError(msg)
            if not self.oidc_native_client_id:
                msg = "Native OIDC client ID is required when type is set"
                raise ValueError(msg)
            if not self.oidc_native_client_secret:
                msg = "Native OIDC client secret is required when type is set"
                raise ValueError(msg)
            if not self.oidc_native_url:
                msg = "Native OIDC URL is required when type is set"
                raise ValueError(msg)

        # SaaS validation
        if self.saas_enabled:
            if self.stripe_mode not in ["live", "fake"]:
                msg = "Stripe mode must be 'live' or 'fake'"
                raise ValueError(msg)
            if self.stripe_mode == "live":
                if not self.stripe_secret_key:
                    msg = "Stripe secret key is required when SaaS is enabled in live mode"
                    raise ValueError(msg)
                if not self.stripe_webhook_secret:
                    msg = "Stripe webhook secret is required when SaaS is enabled in live mode"
                    raise ValueError(msg)

        return self
