"""The policy corpus: the Markdown files in ai/policies, split into one chunk per "## " section.

One section is one rule, small enough to embed and to cite as "Policy title, section". The corpus hash
changes whenever any text changes, so the search index knows when to rebuild itself.
"""

# 1. policy.py: prepares the policy documents
# It reads the 6 policy files and cuts them into 22 small sections called chunks. It does not use AI.

# Chunk (a class, not a method). One policy section. It holds doc_id (file name), doc_title (policy
#   name), section (heading) and content (the rule's text).

# embed_text. Prepares one chunk for the finder model by joining the policy name, heading and text, with
#   the label search_document: in front. The model expects this label. It takes no parameters and returns
#   one text.

# load_chunks. Opens every .md file in the policies folder and cuts it at each ##  heading. It takes
#   directory, the folder to read, which is ai/policies by default. It returns a list of Chunk objects,
#   22 in our case.

# topics. Makes the list of policy names used to filter a search. It takes chunks and returns a
#   dictionary of file name and title, such as {"tagging": "Resource Tagging Policy"}.

# corpus_hash. Makes the fingerprint that shows whether a policy has changed. It takes chunks and
#   embed_model (the finder model's name) and returns a text of 64 characters.

import hashlib
from dataclasses import dataclass
from pathlib import Path

POLICY_DIR = Path(__file__).parent / "policies"


@dataclass(frozen=True)
class Chunk:
    doc_id: str       # file name without .md, e.g. "tagging"
    doc_title: str    # the file's "# " heading
    section: str      # the "## " heading
    content: str

    @property
    def embed_text(self) -> str:
        # nomic-embed-text is trained with these task prefixes (documents vs. queries).
        return f"search_document: {self.doc_title} - {self.section}\n{self.content}"


def load_chunks(directory: Path = POLICY_DIR) -> list[Chunk]:
    chunks = []
    for path in sorted(directory.glob("*.md")):
        head, *sections = path.read_text(encoding="utf-8").split("\n## ")
        title = head.lstrip("# ").strip()
        for part in sections:
            section, _, body = part.partition("\n")
            chunks.append(Chunk(path.stem, title, section.strip(), " ".join(body.split())))
    return chunks


def topics(chunks: list[Chunk]) -> dict[str, str]:
    """doc_id -> document title, in file order: the values the search can be filtered by."""
    return {c.doc_id: c.doc_title for c in chunks}


def corpus_hash(chunks: list[Chunk], embed_model: str) -> str:
    text = embed_model + "".join(f"|{c.doc_id}|{c.section}|{c.content}" for c in chunks)
    return hashlib.sha256(text.encode()).hexdigest()
