import os
from pathlib import Path
from typing import Literal

from pydantic import Field, PrivateAttr, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from audio.preprocessing import (
    MAX_CONFIGURABLE_SECONDS,
    MAX_CONFIGURABLE_UPLOAD_MIB,
    MAX_SECONDS,
    MAX_UPLOAD_MIB,
)


DEFAULT_PREDICTION_TIMEOUT_SECONDS = 900
PROJECT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_DIR / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "AI-Based Traditional Music Instrument Recognition"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "music_instrument_db"
    db_user: str = ""
    db_password: SecretStr = SecretStr("")
    database_url: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    audio_storage_dir: Path = Path(__file__).resolve().parents[1] / "data" / "private-audio"
    dataset_storage_dir: Path = Path(__file__).resolve().parents[1] / "data" / "private-dataset"
    mail_mode: Literal["disabled", "local", "smtp"] = "disabled"
    mail_outbox: Path = Path(__file__).resolve().parents[1] / ".local-mail"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_use_ssl: bool = False
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    app_environment: Literal["development", "production"] = "development"
    background_predictions: bool = False
    redis_url: SecretStr = SecretStr("")
    queue_namespace: str = Field(default="raga-studio", pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    upload_rate_limit: int = Field(default=20, gt=0)
    predict_rate_limit: int = Field(default=30, gt=0)
    report_rate_limit: int = Field(default=30, gt=0)
    rate_limit_window_seconds: int = Field(default=60, gt=0)
    max_concurrent_predictions: int = 2
    max_batch_files: int = 10
    # Defaults preserve the previous demo limits; upper bounds enable long-audio support when configured.
    audio_max_upload_mib: int = Field(default=MAX_UPLOAD_MIB, ge=1, le=MAX_CONFIGURABLE_UPLOAD_MIB)
    audio_max_duration_seconds: int = Field(default=MAX_SECONDS, ge=1, le=MAX_CONFIGURABLE_SECONDS)
    audio_prediction_timeout_seconds: int = Field(default=DEFAULT_PREDICTION_TIMEOUT_SECONDS, ge=180, le=7200)

    @property
    def audio_max_bytes(self) -> int:
        return self.audio_max_upload_mib * 1024 * 1024

    @property
    def worker_hard_timeout_seconds(self) -> int:
        return self.audio_prediction_timeout_seconds + 30
    inference_backend: Literal["pytorch", "onnx"] = "pytorch"
    onnx_fallback: bool = True
    onnx_threads: int = Field(default=4, ge=1, le=32)
    onnx_batch_size: int = Field(default=4, ge=1, le=16)
    onnx_optimize: bool = True
    _cloud_file_selected: bool = PrivateAttr(default=False)

    def __init__(self, **values):
        if "_env_file" not in values and (selected := os.getenv("RAGA_ENV_FILE")):
            path = PROJECT_DIR / Path(selected).expanduser()
            if not path.is_file():
                raise ValueError("The file selected by RAGA_ENV_FILE does not exist")
            values["_env_file"] = path
        env_file = values.get("_env_file")
        super().__init__(**values)
        self._cloud_file_selected = isinstance(env_file, (str, Path)) and Path(env_file).name.lower() == ".env.cloud"

    @property
    def cloud_file_selected(self) -> bool:
        return self._cloud_file_selected

    def inference_options(self):
        from ml.pretrained import InferenceOptions

        return InferenceOptions(self.inference_backend, self.onnx_fallback,
                                self.onnx_threads, self.onnx_batch_size, self.onnx_optimize)

    @model_validator(mode="after")
    def validate_queue_security(self):
        url = self.redis_url.get_secret_value()
        if url and not url.startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must use redis:// or rediss://")
        if (self.app_environment == "production" or self.background_predictions) and not url:
            raise ValueError("REDIS_URL is required for background processing or production")
        return self
