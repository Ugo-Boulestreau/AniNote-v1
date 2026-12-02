"""Documents simples pour les scénarios qui ne testent pas la mise en forme."""


def plain_note(text: str) -> dict:
    return {"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": line}] if line else []}
        for line in text.split("\n")
    ]}
