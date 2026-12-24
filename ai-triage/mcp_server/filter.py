import re


def sanitize_text(text: str) -> str:
    text = re.sub(r'(://[^:]+:)([^@]+)(@)', r'\1[REDACTED]\3', text)
    text = re.sub(r'(Bearer\s+)[A-Za-z0-9\-._~+/]+=*', r'\1[REDACTED]', text, flags=re.IGNORECASE)
    text = re.sub(r'(password|token|secret|api_key)\s*[:=]\s*\S+', r'\1=[REDACTED]', text, flags=re.IGNORECASE)
    return text
