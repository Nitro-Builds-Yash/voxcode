"""Data classes shared across indexing, retrieval and the agents."""

from pydantic import BaseModel, Field


class CodeChunk(BaseModel):
    """A searchable slice of a source file (a symbol, or a window of lines)."""

    chunk_id: str
    file_path: str  # relative to the repository root, POSIX separators
    language: str
    chunk_type: str  # function | method | class | module | section
    symbol_name: str
    start_line: int
    end_line: int
    content: str
    calls: list[str] = Field(default_factory=list)
    # One LLM-written sentence about what the chunk does (contextual retrieval).
    context: str = ""

    def embedding_text(self) -> str:
        """Text sent to the embedding model: location + kind (+ context) + code."""
        about = f"\n{self.context}" if self.context else ""
        return (
            f"{self.language} {self.chunk_type} {self.symbol_name} in {self.file_path}{about}\n{self.content}"
        )


class RetrievalResult(BaseModel):
    """A chunk returned by search, with the scores that ranked it."""

    chunk_id: str
    file_path: str
    symbol_name: str
    content: str
    start_line: int = 1
    end_line: int = 1
    language: str = ""
    chunk_type: str = ""
    score: float = 0.0
    rerank_score: float | None = None
    source: str = "hybrid"  # bm25 | semantic | hybrid | graph
