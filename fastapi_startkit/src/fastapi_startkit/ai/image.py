"""Image generation API — text-to-image and image editing via a pluggable provider."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Optional

from dotty_dict import Dotty

if TYPE_CHECKING:
    from .document import Document
    from .image_factory import ImageFactory

try:
    from fastapi_startkit.storage.storage import Storage
except Exception:  # pragma: no cover
    Storage = None  # type: ignore[assignment,misc]

try:
    from fastapi_startkit import Config
except Exception:  # pragma: no cover
    Config = None  # type: ignore[assignment,misc]


def _read(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, (Mapping, Dotty)):
        return obj.get(key, default)
    return getattr(obj, key, default)


class ImageResponse:
    """Returned by :meth:`Image.generate`.

    Holds raw PNG bytes and provides async helpers to persist the image to
    any configured storage disk::

        image = await Image.of("A donut on a counter").generate()

        path = await image.store()                    # auto-named, private disk
        path = await image.storeAs("result.png")      # named, private disk
        path = await image.storePublicly()            # auto-named, public disk
        path = await image.storePubliclyAs("result.png")
    """

    def __init__(self, data: bytes, fmt: str = "png"):
        self._data = data
        self._fmt = fmt

    @property
    def data(self) -> bytes:
        """Raw image bytes."""
        return self._data

    def _auto_filename(self) -> str:
        return f"{uuid.uuid4()}.{self._fmt}"

    async def store(self) -> str:
        """Save to the default private disk with an auto-generated filename."""
        return await self._save(self._auto_filename(), disk="local")

    async def storeAs(self, name: str) -> str:
        """Save to the default private disk with a custom filename."""
        return await self._save(name, disk="local")

    async def storePublicly(self) -> str:
        """Save to the public disk with an auto-generated filename."""
        return await self._save(self._auto_filename(), disk="public")

    async def storePubliclyAs(self, name: str) -> str:
        """Save to the public disk with a custom filename."""
        return await self._save(name, disk="public")

    async def _save(self, name: str, disk: str = "local") -> str:
        return await asyncio.to_thread(self._save_sync, name, disk)

    def _save_sync(self, name: str, disk: str) -> str:
        """Try the Storage facade first; fall back to a temp file."""
        if Storage is not None:
            try:
                Storage.disk(disk).put(name, self._data)
                return name
            except Exception:
                pass
        import os
        import tempfile

        path = os.path.join(tempfile.gettempdir(), name)
        with open(path, "wb") as f:
            f.write(self._data)
        return path


class Image:
    """Fluent builder for image generation and editing.

    The active backend is selected from :attr:`~fastapi_startkit.ai.AIConfig.default_image`
    (env: ``AI_IMAGE_PROVIDER``). Defaults to OpenAI DALL-E.

    Usage — text to image::

        image = await Image.of("A donut on a counter").generate()

    Usage — edit with :class:`~fastapi_startkit.ai.Document` attachments::

        from fastapi_startkit.ai import Document

        image = await (
            Image.of("Make this impressionist")
            .attachments([await Document.from_url("https://example.com/photo.jpg")])
            .landscape()
            .generate()
        )
    """

    _LANDSCAPE_SIZE = "1792x1024"
    _PORTRAIT_SIZE = "1024x1792"
    _SQUARE_SIZE = "1024x1024"

    def __init__(self, prompt: str, config: Any = None):
        self._prompt = prompt
        self._attachments: list[Document] = []
        self._size: str = self._SQUARE_SIZE
        self._model: str | None = None
        self._provider: str | None = None
        self._quality: str = "standard"
        self._config: Any = config

    @classmethod
    def of(cls, prompt: str, config: Any = None) -> "Image":
        """Create an :class:`Image` builder with the given prompt."""
        return cls(prompt, config=config)

    def attachments(self, docs: list) -> "Image":
        """Attach :class:`~fastapi_startkit.ai.Document` objects for an editing request."""
        self._attachments = list(docs)
        return self

    def landscape(self) -> "Image":
        """Use landscape size (1792×1024). DALL-E 3 only."""
        self._size = self._LANDSCAPE_SIZE
        return self

    def portrait(self) -> "Image":
        """Use portrait size (1024×1792). DALL-E 3 only."""
        self._size = self._PORTRAIT_SIZE
        return self

    def square(self) -> "Image":
        """Use square size (1024×1024)."""
        self._size = self._SQUARE_SIZE
        return self

    def model(self, name: str) -> "Image":
        self._model = name
        return self

    def provider(self, name: str) -> "Image":
        self._provider = name
        return self

    def quality(self, q: str) -> "Image":
        """Set quality — ``'standard'`` or ``'hd'`` (DALL-E 3 only)."""
        self._quality = q
        return self

    async def generate(self) -> ImageResponse:
        """Call the configured image provider and return an :class:`ImageResponse`."""
        provider = self._resolve_provider()

        if self._attachments:
            image_bytes = await provider.edit(
                prompt=self._prompt,
                image_bytes=self._attachments[0].to_bytes(),
                size=self._size,
            )
        else:
            image_bytes = await provider.generate(
                prompt=self._prompt,
                size=self._size,
                model=self._resolve_model(),
                quality=self._quality,
            )

        return ImageResponse(data=image_bytes, fmt="png")

    def _get_ai_config(self) -> Any:
        if self._config is not None:
            return self._config
        try:
            return Config.get("ai") if Config is not None else None  # type: ignore[union-attr]
        except Exception:
            return None

    def _resolve_provider_name(self, ai_config: Any = None) -> str:
        if self._provider:
            return self._provider
        if ai_config is None:
            ai_config = self._get_ai_config()
        default_image = _read(ai_config, "default_image")
        if isinstance(default_image, str) and default_image:
            return default_image
        return "openai"

    @staticmethod
    def _configured_default_image_model(ai_config: Any, provider_name: str) -> str | None:
        providers = _read(ai_config, "providers")
        provider_cfg = _read(providers, provider_name)
        models = _read(provider_cfg, "models")
        default_model = _read(models, "default_image")
        if isinstance(default_model, str) and default_model:
            return default_model
        return None

    def _resolve_model(self) -> str:
        if self._model:
            return self._model
        ai_config = self._get_ai_config()
        provider_name = self._resolve_provider_name(ai_config)
        default_model = self._configured_default_image_model(ai_config, provider_name)
        if default_model:
            return default_model
        from .config.default import AIConfig  # noqa: PLC0415

        fallback_model = self._configured_default_image_model(AIConfig(), provider_name)
        if fallback_model:
            return fallback_model
        return ""

    def _resolve_provider(self) -> "ImageFactory":
        from .image_factory import (  # noqa: PLC0415
            GoogleImageFactory,
            MetaImageFactory,
            OpenAIImageFactory,
            StabilityImageFactory,
        )

        ai_config = self._get_ai_config()
        provider_name = self._resolve_provider_name(ai_config)
        api_key: Optional[str] = None
        base_url: Optional[str] = None
        google_key: Optional[str] = None
        meta_key: Optional[str] = None
        meta_url: Optional[str] = None

        providers = _read(ai_config, "providers")
        openai_cfg = _read(providers, "openai")
        if openai_cfg is not None:
            api_key = _read(openai_cfg, "key") or None
            base_url = _read(openai_cfg, "url") or None
        google_cfg = _read(providers, "google")
        if google_cfg is not None:
            google_key = _read(google_cfg, "key") or None
        meta_cfg = _read(providers, "meta")
        if meta_cfg is not None:
            meta_key = _read(meta_cfg, "key") or None
            meta_url = _read(meta_cfg, "url") or None

        if provider_name == "openai":
            return OpenAIImageFactory(api_key=api_key, base_url=base_url)
        if provider_name == "google":
            return GoogleImageFactory(api_key=google_key)
        if provider_name == "meta":
            return MetaImageFactory(
                api_key=meta_key,
                base_url=meta_url,
                default_model=self._resolve_model(),
            )
        if provider_name == "stability":
            return StabilityImageFactory()
        raise ValueError(f"Unknown image provider: {provider_name!r}. Use 'openai', 'google', 'meta', or 'stability'.")
