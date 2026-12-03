"""LLM 공급자(provider) 추상화.

agent.py 는 complete_json(system, user, model) 만 부르고, 어떤 회사 API 인지는 모른다.
모델 이름으로 공급자를 찾으므로 공급자를 늘려도 agent.py 는 그대로 둔다.

공급자 추가 방법
- GPT: PROVIDERS 의 openai 주석을 풀고 .env 에 OPENAI_API_KEY 를 넣는다. (Solar 와 같은 API 형식)
- Claude: Anthropic Messages API 는 형식이 달라 LLMProvider 를 구현한 클래스를 새로 만들어 등록한다. (TODO)
"""
from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod

import requests


class LLMError(Exception):
    pass


class LLMProvider(ABC):
    def __init__(self, name: str, api_key_env: str, models: list[str]):
        self.name = name
        self.api_key_env = api_key_env
        self.models = models

    def api_key(self) -> str | None:
        return os.getenv(self.api_key_env) or None

    def is_configured(self) -> bool:
        return self.api_key() is not None

    @abstractmethod
    def complete_json(self, system: str, user: str, model: str, temperature: float = 0.2) -> dict:
        """system/user 메시지를 보내고 모델이 돌려준 JSON 객체를 dict 로 반환한다."""


class OpenAICompatibleProvider(LLMProvider):
    """/chat/completions 형식 API (Upstage Solar, OpenAI GPT)."""

    def __init__(self, name: str, base_url: str, api_key_env: str, models: list[str], json_mode: bool = True):
        super().__init__(name, api_key_env, models)
        self.base_url = base_url.rstrip("/")
        self.json_mode = json_mode

    def complete_json(self, system: str, user: str, model: str, temperature: float = 0.2) -> dict:
        key = self.api_key()
        if not key:
            raise LLMError(f".env 에 {self.api_key_env} 가 없습니다.")
        body: dict = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        }
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            res = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=body,
                timeout=90,
            )
            res.raise_for_status()
            return json.loads(res.json()["choices"][0]["message"]["content"])
        except requests.RequestException as e:
            raise LLMError(f"{self.name} 호출 실패: {e}") from e
        except (KeyError, IndexError, ValueError) as e:
            raise LLMError(f"{self.name} 응답을 해석하지 못했습니다.") from e


PROVIDERS: list[LLMProvider] = [
    OpenAICompatibleProvider("upstage", "https://api.upstage.ai/v1", "UPSTAGE_API_KEY", ["solar-pro-4", "solar-mini-4"]),
    # OpenAICompatibleProvider("openai", "https://api.openai.com/v1", "OPENAI_API_KEY", ["<gpt 모델 이름>"]),
]

DEFAULT_MODEL = "solar-pro-4"


def available_models() -> list[str]:
    """키가 설정된 공급자의 모델 목록 (기본 모델이 맨 앞)."""
    models = [m for p in PROVIDERS if p.is_configured() for m in p.models]
    if DEFAULT_MODEL in models:
        models.remove(DEFAULT_MODEL)
        models.insert(0, DEFAULT_MODEL)
    return models


def get_provider(model: str) -> LLMProvider:
    for p in PROVIDERS:
        if model in p.models:
            if not p.is_configured():
                raise LLMError(f".env 에 {p.api_key_env} 가 없습니다.")
            return p
    raise LLMError(f"지원하지 않는 모델입니다: {model}")


def complete_json(system: str, user: str, model: str, temperature: float = 0.2) -> dict:
    return get_provider(model).complete_json(system, user, model, temperature)
