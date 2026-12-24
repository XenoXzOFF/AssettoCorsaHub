"""Lecture et modification ciblée de extra_cfg.yml.

Les options proposées sont celles réellement présentes dans le fichier, que
AssettoServer génère lui-même selon sa version. Une modification remplace
uniquement le texte de la valeur : commentaires, clés inconnues et documents
de plugins (« --- !NomConfiguration ») restent intacts.
"""

from __future__ import annotations

import json
import math
import re

import yaml

from app.core.errors import PanelError

_TYPES = {
    "tag:yaml.org,2002:bool": "bool",
    "tag:yaml.org,2002:int": "number",
    "tag:yaml.org,2002:float": "number",
    "tag:yaml.org,2002:null": "null",
}
_PLAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_./-]*")


class YamlError(PanelError):
    """Contenu YAML invalide, avec la ligne en cause si elle est connue."""

    code = "invalid_yaml"
    status = 422

    def __init__(self, message: str, line: int | None = None) -> None:
        super().__init__(f"Ligne {line} : {message}" if line else message)
        self.line = line


def _check_duplicates(node: yaml.Node, seen: set[int]) -> None:
    if id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, yaml.MappingNode):
        keys: set[str] = set()
        for key, value in node.value:
            if isinstance(key, yaml.ScalarNode):
                if key.value in keys:
                    line = key.start_mark.line + 1
                    raise YamlError(f"la clé « {key.value} » est en double.", line)
                keys.add(key.value)
            _check_duplicates(value, seen)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            _check_duplicates(item, seen)


def parse_documents(text: str) -> list[yaml.Node]:
    """Analyse la syntaxe sans construire d'objet Python."""
    try:
        documents = [node for node in yaml.compose_all(text, Loader=yaml.SafeLoader) if node]
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark or exc.context_mark
        line = mark.line + 1 if mark else None
        raise YamlError(f"syntaxe YAML invalide ({exc.problem or exc.context}).", line) from exc
    except (yaml.YAMLError, RecursionError) as exc:
        raise YamlError("Le fichier contient des caractères ou une structure invalides.") from exc
    for document in documents:
        _check_duplicates(document, set())
    return documents


def validate_yaml(text: str) -> None:
    """Refuse un fichier que AssettoServer ne pourrait pas lire."""
    documents = parse_documents(text)
    if documents and not isinstance(documents[0], yaml.MappingNode):
        raise YamlError("Le premier document doit contenir des lignes « Clé: valeur ».")


def _description(lines: list[str], line: int) -> str:
    """Commentaire placé juste au-dessus d'une clé."""
    comments: list[str] = []
    index = line - 1
    while index >= 0 and lines[index].strip().startswith("#"):
        comments.insert(0, lines[index].strip().lstrip("# "))
        index -= 1
    return " ".join(comments)


def _scalars(node: yaml.Node, prefix: str = "") -> dict[str, tuple[yaml.Node, yaml.ScalarNode]]:
    """Associe chaque chemin « A.B » à ses nœuds clé et valeur."""
    found = {}
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            path = f"{prefix}{key.value}"
            if isinstance(value, yaml.ScalarNode):
                found[path] = (key, value)
            elif isinstance(value, yaml.MappingNode) and prefix.count(".") < 4:
                found.update(_scalars(value, f"{path}."))
    return found


def list_options(text: str) -> list[dict]:
    """Options simples du document principal, prêtes pour un formulaire."""
    documents = parse_documents(text)
    if not documents:
        return []
    lines = text.splitlines()
    options = []
    for path, (key, node) in _scalars(documents[0]).items():
        kind = _TYPES.get(node.tag, "string")
        value: object = node.value
        if kind == "bool":
            value = node.value.lower() in ("true", "yes", "on")
        elif kind == "null":
            value = ""
        options.append(
            {
                "path": path,
                "group": path.rpartition(".")[0],
                "name": path.rpartition(".")[2],
                "type": "string" if kind == "null" else kind,
                "value": value,
                "description": _description(lines, key.start_mark.line),
            }
        )
    return options


def _format(kind: str, value: object, path: str) -> str:
    """Écrit une valeur en respectant le type déjà présent dans le fichier."""
    if kind == "bool":
        if not isinstance(value, bool):
            raise YamlError(f"{path} attend vrai ou faux.")
        return "true" if value else "false"
    if kind == "number":
        try:
            if isinstance(value, bool):
                raise ValueError
            number = float(str(value).strip().replace(",", "."))
        except ValueError as exc:
            raise YamlError(f"{path} attend un nombre.") from exc
        if not math.isfinite(number):
            raise YamlError(f"{path} attend un nombre fini.")
        return str(int(number)) if number.is_integer() else repr(number)
    text = "" if value is None else str(value)
    if kind == "null" and not text:
        return ""
    resolver = yaml.SafeLoader("")
    plain = _PLAIN.fullmatch(text) and (
        resolver.resolve(yaml.ScalarNode, text, (True, False)) == "tag:yaml.org,2002:str"
    )
    # Une chaîne JSON est aussi une chaîne YAML entre guillemets valide.
    return text if plain else json.dumps(text, ensure_ascii=False)


def update_options(text: str, changes: dict[str, object]) -> str:
    """Applique des modifications ; toute option absente du fichier est refusée."""
    documents = parse_documents(text)
    known = _scalars(documents[0]) if documents else {}
    replacements = []
    for path, value in changes.items():
        if path not in known:
            raise YamlError(f"L'option {path} n'existe pas dans cette version d'AssettoServer.")
        node = known[path][1]
        kind = _TYPES.get(node.tag, "string")
        formatted = _format(kind, value, path)
        start, end = node.start_mark.index, node.end_mark.index
        if start == end and formatted and text[start - 1 : start] == ":":
            formatted = f" {formatted}"
        replacements.append((start, end, formatted))
    # De la fin vers le début, pour que les positions restent valables.
    for start, end, formatted in sorted(replacements, reverse=True):
        text = text[:start] + formatted + text[end:]
    validate_yaml(text)
    return text
