from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from fastapi_startkit.ai import AIConfig, AISettings
from fastapi_startkit.application import AppSettings
from fastapi_startkit.broadcasting.config import BroadcastingConfig, BroadcastingSettings
from fastapi_startkit.cache.config import CacheConfig, CacheSettings
from fastapi_startkit.config import DefaultAppConfig
from fastapi_startkit.fastapi.config import FastAPIConfig, FastAPISettings
from fastapi_startkit.logging.config.logging import LoggingConfig, LoggingSettings
from fastapi_startkit.mail.config import MailConfig, MailSettings
from fastapi_startkit.notifications.config import NotificationConfig, NotificationSettings
from fastapi_startkit.rate_limiting.config import RateLimiterConfig, RateLimiterSettings
from fastapi_startkit.redis.config import RedisConfig, RedisSettings
from fastapi_startkit.socialite.config import ServicesConfig, ServicesSettings
from fastapi_startkit.storage.config.storage import StorageConfig, StorageSettings
from fastapi_startkit.support.config import ensure_config
from fastapi_startkit.support.providers.provider import Provider
from fastapi_startkit.vite.config.vite import ViteConfig, ViteSettings

PAIRS = [
    (DefaultAppConfig, AppSettings),
    (AIConfig, AISettings),
    (BroadcastingConfig, BroadcastingSettings),
    (CacheConfig, CacheSettings),
    (FastAPIConfig, FastAPISettings),
    (LoggingConfig, LoggingSettings),
    (MailConfig, MailSettings),
    (NotificationConfig, NotificationSettings),
    (RateLimiterConfig, RateLimiterSettings),
    (RedisConfig, RedisSettings),
    (ServicesConfig, ServicesSettings),
    (StorageConfig, StorageSettings),
    (ViteConfig, ViteSettings),
]


@pytest.mark.parametrize(("config", "settings"), PAIRS, ids=lambda value: value.__name__)
def test_framework_config_satisfies_its_protocol(config, settings):
    assert isinstance(config(), settings)


@pytest.mark.parametrize(("config", "settings"), PAIRS, ids=lambda value: value.__name__)
def test_empty_object_is_rejected_listing_missing_members(config, settings):
    with pytest.raises(TypeError, match=f"Owner requires {settings.__name__}; missing attributes: ") as error:
        ensure_config("Owner", SimpleNamespace(), settings)

    first_member = next(iter(vars(config())))
    assert first_member in str(error.value)


@dataclass
class PlainCacheConfig:
    default: str = "array"
    prefix: str = "app"
    stores: dict[str, object] = field(default_factory=dict)
    ttl: int = 60


@dataclass
class PartialCacheConfig:
    default: str = "array"


@dataclass
class UnrelatedConfig:
    colour: str = "red"


class ConfigTestProvider(Provider):
    pass


def make_provider(config):
    return ConfigTestProvider(application=None, config=config)


def test_plain_dataclass_is_merged_over_defaults():
    resolved = make_provider(PlainCacheConfig()).resolve_config(CacheConfig, CacheSettings)

    assert resolved["default"] == "array"
    assert resolved["ttl"] == 60


@pytest.mark.parametrize("config", [PartialCacheConfig(), {"default": "array"}])
def test_partial_config_keeps_provider_defaults(config):
    resolved = make_provider(config).resolve_config(CacheConfig, CacheSettings)

    assert resolved["default"] == "array"
    assert resolved["prefix"] == CacheConfig().prefix


def test_empty_config_uses_defaults():
    resolved = make_provider(None).resolve_config(CacheConfig, CacheSettings)

    assert resolved["default"] == CacheConfig().default


@pytest.mark.parametrize("config", [UnrelatedConfig(), {"colour": "red"}, SimpleNamespace(default="array"), "array"])
def test_wrong_structure_is_rejected_by_provider(config):
    with pytest.raises(TypeError, match="ConfigTestProvider requires CacheSettings"):
        make_provider(config).resolve_config(CacheConfig, CacheSettings)


def test_settings_argument_is_optional():
    resolved = make_provider(UnrelatedConfig()).resolve_config(CacheConfig)

    assert resolved["default"] == CacheConfig().default
