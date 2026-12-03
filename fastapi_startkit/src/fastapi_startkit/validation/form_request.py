from __future__ import annotations

import inspect
from dataclasses import dataclass
from collections.abc import Awaitable, Iterator, Mapping, Sequence, Set
from types import NoneType, UnionType
from typing import TYPE_CHECKING, Annotated, Any, ClassVar, Self, Union, get_args, get_origin
from weakref import finalize

from inflection import underscore
from pydantic import (
    AliasChoices,
    AliasPath,
    BaseModel,
    GetCoreSchemaHandler,
    ModelWrapValidatorHandler,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import CoreSchema, core_schema

from fastapi_startkit.exceptions import AuthorizationException, ValidationException
from fastapi_startkit.validation.field import Field, coerced_values
from fastapi_startkit.validation.message_bag import MessageBag
from fastapi_startkit.validation.rules import resolve
from fastapi_startkit.validation.validator import Validator

if TYPE_CHECKING:
    from fastapi.dependencies.models import Dependant
    from fastapi.routing import APIRoute
    from pydantic.fields import FieldInfo
    from starlette.datastructures import FormData, QueryParams
    from starlette.requests import Request

REQUEST_PARAMETER = "__validated_request"
RECORDED = "fastapi_startkit.validation.recorded"
PENDING_ERRORS = "fastapi_startkit.validation.errors"
VALIDATED_KEY = "__validated_key__"
QUERY_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "DELETE"})
TEXT_TYPES = (str, bytes, bytearray)
MULTIPART = "multipart/form-data"
ABSENT: Any = object()


def is_sequence(annotation: Any) -> bool:
    origin = get_origin(annotation) or annotation
    if origin is Annotated:
        return is_sequence(get_args(annotation)[0])
    if origin in (Union, UnionType):
        return any(is_sequence(argument) for argument in get_args(annotation))
    return isinstance(origin, type) and issubclass(origin, (Sequence, Set)) and not issubclass(origin, TEXT_TYPES)


def declares_upload(annotation: Any, upload: type) -> bool:
    if isinstance(annotation, type) and issubclass(annotation, upload):
        return True
    return any(declares_upload(argument, upload) for argument in get_args(annotation))


def alias_keys(alias: str | AliasPath | AliasChoices | None) -> Iterator[str]:
    if isinstance(alias, str):
        yield alias
    elif isinstance(alias, AliasPath) and len(alias.path) == 1 and isinstance(alias.path[0], str):
        yield alias.path[0]
    elif isinstance(alias, AliasChoices):
        for choice in alias.choices:
            yield from alias_keys(choice)


def defaults_to_none(info: FieldInfo) -> bool:
    return info.is_required() and any(
        isinstance(metadata, Field) and metadata.defaults_to_none() for metadata in info.metadata
    )


def filled_input(model: type[BaseModel], data: Mapping[str, Any]) -> dict[str, Any]:
    filled = dict(data)
    for name, info in model.model_fields.items():
        key = info.alias or name
        if key in filled:
            filled[key] = filled_value(info.annotation, filled[key])
        elif defaults_to_none(info):
            filled[key] = None
    return filled


def filled_value(annotation: Any, value: Any) -> Any:
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return filled_input(annotation, value) if isinstance(value, Mapping) else value
    if origin is Annotated:
        return filled_value(arguments[0], value)
    if origin in (Union, UnionType):
        members = [argument for argument in arguments if argument is not NoneType]
        return filled_value(members[0], value) if len(members) == 1 else value
    if isinstance(value, (list, tuple)) and is_sequence(annotation) and arguments:
        return [filled_value(arguments[0], item) for item in value]
    if isinstance(value, Mapping) and isinstance(origin, type) and issubclass(origin, Mapping) and len(arguments) == 2:
        return {key: filled_value(arguments[1], item) for key, item in value.items()}
    return value


def nested_instances(value: Any, path: str) -> Iterator[tuple[str, BaseModel]]:
    if isinstance(value, BaseModel):
        yield path, value
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from nested_instances(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from nested_instances(item, f"{path}.{index}")


def rule_targets(
    model: type[BaseModel], data: Mapping[str, Any], prefix: str = ""
) -> Iterator[tuple[str, str, Field, Mapping[str, Any]]]:
    for name, info in model.model_fields.items():
        path = f"{prefix}{name}"
        for metadata in info.metadata:
            if isinstance(metadata, Field):
                yield path, name, metadata, data
        for nested_path, instance in nested_instances(data.get(name), path):
            yield from rule_targets(type(instance), dict(instance), f"{nested_path}.")


class FormRequest(BaseModel):
    @classmethod
    def rule_fields(cls) -> Iterator[tuple[str, Field]]:
        for name, info in cls.model_fields.items():
            for metadata in info.metadata:
                if isinstance(metadata, Field):
                    yield name, metadata

    stop_on_first_failure: ClassVar[bool] = False

    @classmethod
    def authorize(cls, validator: Validator) -> bool | Awaitable[bool]:
        return True

    @classmethod
    def prepare_for_validation(cls, validator: Validator) -> None | Awaitable[None]:
        return None

    @classmethod
    def after(cls, validator: Validator) -> None | Awaitable[None]:
        return None

    @field_validator("*", mode="after")
    @classmethod
    def record_value(cls, value: Any, info: ValidationInfo) -> Any:
        values = coerced_values.get()
        if values is not None:
            values[str(info.field_name)] = value
        return value

    @model_validator(mode="wrap")
    @classmethod
    def record_values(cls, data: Any, handler: ModelWrapValidatorHandler[Self], info: ValidationInfo) -> Self:
        values: dict[str, Any] = {}
        token = coerced_values.set(values)
        try:
            return handler(data)
        finally:
            coerced_values.reset(token)
            if isinstance(info.context, dict):
                info.context[RECORDED] = values

    @classmethod
    async def validate_input(
        cls, data: Any, context: Mapping[str, Any] | None = None, request: Request | None = None
    ) -> Self:
        validator = Validator({}, context or {}, request)
        if not await resolve(cls.authorize(validator)):
            raise AuthorizationException("This action is unauthorized.")
        validator.data = dict(cls.as_mapping(data))
        await resolve(cls.prepare_for_validation(validator))
        instance, failed = cls.parse(validator)
        await cls.apply_rules(validator, failed)
        await resolve(cls.after(validator))
        if validator.fails() or instance is None:
            raise ValidationException(validator.errors)
        return instance

    @classmethod
    def query_fields(cls) -> dict[str, FieldInfo]:
        config = cls.model_config
        by_name = bool(config.get("validate_by_name") or config.get("populate_by_name"))
        by_alias = config.get("validate_by_alias", True)
        fields: dict[str, FieldInfo] = {}
        for name, info in cls.model_fields.items():
            aliases = list(alias_keys(info.validation_alias)) if by_alias else []
            fields.update(dict.fromkeys([*aliases, *([name] if by_name or not aliases else [])], info))
        return fields

    @classmethod
    def query_input(cls, params: QueryParams | FormData) -> dict[str, Any]:
        fields = cls.query_fields()
        return {
            key: params.getlist(key) if is_sequence(fields[key].annotation) else params[key]
            for key in params.keys()
            if key in fields
        }

    @classmethod
    def request_input(cls, params: QueryParams, body: Any = ABSENT) -> Any:
        if body is ABSENT:
            return cls.query_input(params)
        if isinstance(body, Mapping):
            return {**cls.query_input(params), **body}
        return body

    @classmethod
    def as_mapping(cls, data: Any) -> Mapping[str, Any]:
        if isinstance(data, Mapping):
            return data
        try:
            return dict(cls.model_validate(data))
        except ValidationError as error:
            raise ValidationException(MessageBag.from_errors(error.errors(include_url=False))) from None

    @classmethod
    def parse(cls, validator: Validator) -> tuple[Self | None, set[str]]:
        data = validator.data
        recorded: dict[str, Any] = {}
        try:
            instance = cls.model_validate(cls.fill_missing(data), context=recorded)
        except ValidationError as error:
            errors = error.errors(include_url=False)
            validator.errors.merge(MessageBag.from_errors(errors))
            validator.data = {**validator.context, **cls.partial_data(data, recorded.get(RECORDED, {}))}
            return None, {str(error["loc"][0]) for error in errors if error["loc"]}
        validator.data = {**validator.context, **cls.partial_data(data, dict(instance))}
        return instance, set()

    @classmethod
    def fill_missing(cls, data: Mapping[str, Any]) -> Mapping[str, Any]:
        return filled_input(cls, data)

    @classmethod
    def partial_data(cls, data: Mapping[str, Any], values: dict[str, Any]) -> dict[str, Any]:
        defaults = {
            name: info.get_default(call_default_factory=True)
            for name, info in cls.model_fields.items()
            if not info.is_required()
        }
        return {**defaults, **data, **values}

    @classmethod
    async def apply_rules(cls, validator: Validator, failed: set[str]) -> None:
        for path, name, field, data in rule_targets(cls, validator.data):
            if cls.stop_on_first_failure and validator.fails():
                return
            if path.partition(".")[0] in failed:
                continue
            message = await field.check(name, data.get(name), data)
            if message is not None:
                validator.errors.add(path, message)


class RawInput:
    def __init__(self, model: type[FormRequest]) -> None:
        self.model = model

    def __get_pydantic_core_schema__(self, source_type: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        return core_schema.no_info_plain_validator_function(
            lambda value: value, json_schema_input_schema=handler.generate_schema(self.model)
        )


def declared(dependant: Dependant, attribute: str) -> list[Any]:
    return [
        *getattr(dependant, attribute),
        *(item for sub in dependant.dependencies for item in declared(sub, attribute)),
    ]


def validated_calls(dependant: Dependant) -> list[Any]:
    calls = [call for sub in dependant.dependencies for call in validated_calls(sub)]
    return [*calls, dependant.call] if hasattr(dependant.call, VALIDATED_KEY) else calls


@dataclass(frozen=True)
class RouteValidation:
    path_params: list[Any]
    embedded: bool
    last: Any

    @classmethod
    def of(cls, dependant: Dependant) -> RouteValidation:
        body_params = declared(dependant, "body_params")
        embedded = len({param.name for param in body_params}) > 1 or any(
            getattr(param.field_info, "embed", False) for param in body_params
        )
        calls = validated_calls(dependant)
        return cls(declared(dependant, "path_params"), embedded, calls[-1] if calls else None)


routes: dict[int, RouteValidation] = {}


def route_validation(route: APIRoute) -> RouteValidation:
    key = id(route)
    if key not in routes:
        routes[key] = RouteValidation.of(route.dependant)
        finalize(route, routes.pop, key, None)
    return routes[key]


def matched_route(request: Request) -> RouteValidation | None:
    from fastapi.routing import APIRoute

    route = request.scope.get("route")
    return route_validation(route) if isinstance(route, APIRoute) else None


def typed_path_params(request: Request) -> dict[str, Any] | None:
    from fastapi.dependencies.utils import request_params_to_args

    route = matched_route(request)
    if route is None:
        return dict(request.path_params)
    values, errors = request_params_to_args(route.path_params, request.path_params)
    return None if errors else {**request.path_params, **values}


def is_multipart(request: Request) -> bool:
    return request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == MULTIPART


def pending_errors(request: Request) -> MessageBag:
    return request.scope.setdefault(PENDING_ERRORS, MessageBag())


def validated_dependency(model: type[FormRequest]) -> Any:
    from fastapi import Body, Request
    from starlette.datastructures import UploadFile

    key = underscore(model.__name__)
    accepts_uploads = any(declares_upload(info.annotation, UploadFile) for info in model.model_fields.values())

    async def dependency(**parameters: Any) -> Any:
        request = parameters[REQUEST_PARAMETER]
        context = typed_path_params(request)
        if context is None:
            return None
        route = matched_route(request)
        form = accepts_uploads and is_multipart(request)
        embedded = route is not None and route.embedded and not form
        errors = pending_errors(request)
        raw = await request.body()
        instance = None
        if not raw and request.method not in QUERY_METHODS:
            errors.add(key if embedded else "", "Field required")
        else:
            body = parameters[key] if raw and not (embedded and parameters[key] is None) else ABSENT
            if raw and form:
                form_data = await request.form()
                request.scope["fastapi_middleware_astack"].push_async_callback(form_data.close)
                body = model.query_input(form_data)
            try:
                instance = await model.validate_input(model.request_input(request.query_params, body), context, request)
            except ValidationException as error:
                errors.merge(error.bag, prefix=key if embedded else None)
        if errors.any() and (route is None or route.last is dependency):
            raise ValidationException(errors)
        return instance

    setattr(dependency, VALIDATED_KEY, key)
    setattr(
        dependency,
        "__signature__",
        inspect.Signature(
            [
                inspect.Parameter(REQUEST_PARAMETER, inspect.Parameter.KEYWORD_ONLY, annotation=Request),
                inspect.Parameter(
                    key,
                    inspect.Parameter.KEYWORD_ONLY,
                    default=None,
                    annotation=Annotated[Any, RawInput(model), Body()],
                ),
            ]
        ),
    )
    return dependency


if TYPE_CHECKING:
    type Validated[T: FormRequest] = Annotated[T, ...]
else:

    class Validated:
        def __class_getitem__(cls, model: type[FormRequest]) -> Any:
            try:
                from fastapi import Depends
            except ImportError as error:
                raise ImportError(
                    "Validated[...] requires FastAPI. Install it with: uv add 'fastapi-startkit[fastapi]'"
                ) from error

            return Annotated[model, Depends(validated_dependency(model))]
