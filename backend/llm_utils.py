from typing import Any


def normalize_llm_response(resp: Any) -> str:
    try:
        if resp is None:
            return ""
        if isinstance(resp, str):
            return resp

        content = getattr(resp, "content", None)
        if isinstance(content, str):
            return content

        text = getattr(resp, "text", None)
        if isinstance(text, str):
            return text

        generations = getattr(resp, "generations", None)
        if generations:
            try:
                if isinstance(generations, list) and generations:
                    first = generations[0]
                    if isinstance(first, list) and first:
                        inner = first[0]
                        t = getattr(inner, "text", None) or getattr(inner, "content", None)
                        if isinstance(t, str):
                            return t
                    if isinstance(first, dict):
                        t = first.get("text") or first.get("content")
                        if isinstance(t, str):
                            return t
            except Exception:
                pass

        if isinstance(resp, dict):
            c = resp.get("content")
            if isinstance(c, str):
                return c
            choices = resp.get("choices")
            if isinstance(choices, list) and choices:
                ch0 = choices[0]
                if isinstance(ch0, dict):
                    message = ch0.get("message")
                    if isinstance(message, dict):
                        cont = message.get("content")
                        if isinstance(cont, str):
                            return cont
                    t = ch0.get("text")
                    if isinstance(t, str):
                        return t
            r = resp.get("response")
            if isinstance(r, str):
                return r

        message = getattr(resp, "message", None)
        if isinstance(message, dict):
            cont = message.get("content")
            if isinstance(cont, str):
                return cont

        return str(resp)
    except Exception:
        try:
            return str(resp)
        except Exception:
            return ""
