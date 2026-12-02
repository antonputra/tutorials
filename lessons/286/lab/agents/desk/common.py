"""What stage 7's agents share: the model, and a few small helpers."""
import json
import os
import urllib.request

from langchain_openai import ChatOpenAI


def make_model(agent: str) -> ChatOpenAI:
    """A chat model on any OpenAI-compatible endpoint: the scripted stand-in, or a free local model on Ollama.

    A run changes the three variables, not the code. The extra header only names the caller in the scripted
    model's log; it is not sent when FAKE_MODEL_CONTROL is empty (a real model).
    """
    extra = {"default_headers": {"X-Lab-Agent": agent}} if os.environ.get("FAKE_MODEL_CONTROL") else {}
    return ChatOpenAI(model=os.environ["MODEL_NAME"], base_url=os.environ["MODEL_BASE_URL"],
                      api_key=os.environ["MODEL_API_KEY"], use_responses_api=False, temperature=0,
                      timeout=600, **extra)


def model_label() -> str:
    name = os.environ.get("MODEL_NAME", "")
    if name.startswith("scripted"):
        return f"{name}: the SCRIPTED stand-in (a few rules, not a model)"
    return f"{name}: a free local model on Ollama"


def control(tag: str, delay_ms: int = 0, fresh: bool = True) -> None:
    """Tell the scripted model which folder to log this run's requests in. Nothing happens with a real model."""
    url = os.environ.get("FAKE_MODEL_CONTROL")
    if not url:
        return
    request = urllib.request.Request(url, data=json.dumps({"tag": tag, "delay_ms": delay_ms, "fresh": fresh}).encode(),
                                     headers={"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=10).read()
