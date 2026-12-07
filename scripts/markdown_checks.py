"""Shared standard-library Markdown inventory validation."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

def check_document(path: Path, root: Path, text: str) -> list[str]:
    errors = []
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
        if marker:
            chars, rest = marker.groups()
            if fence is None:
                if chars[0] == '`' and '`' in rest:
                    errors.append(f'{path.name}:{number}: invalid code fence')
                fence = (chars[0], len(chars))
            elif chars[0] == fence[0] and len(chars) >= fence[1] and not rest.strip():
                fence = None
            continue
        if fence is not None:
            continue
        targets = re.findall(r'\[[^\]\n]*\]\((<[^>]+>|[^)\n]+)\)', line)
        reference = re.match(r'^ {0,3}\[[^\]]+\]:\s*(<[^>]+>|\S+)', line)
        if reference:
            targets.append(reference.group(1))
        for target in targets:
            target = target[1:-1] if target.startswith('<') else target.split()[0]
            try:
                parsed = urlsplit(target)
                if parsed.scheme or parsed.netloc or target.startswith('#'):
                    continue
                resolved = (path.parent / unquote(parsed.path)).resolve()
                if not resolved.is_relative_to(root) or not resolved.exists():
                    errors.append(f'{path.name}:{number}: invalid local link {target}')
            except ValueError:
                errors.append(f'{path.name}:{number}: invalid link {target}')
    if fence is not None:
        errors.append(f'{path.name}: unclosed code fence')
    return errors
