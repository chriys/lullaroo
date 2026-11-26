"""Dependencies injected into every graph node (no hidden globals)."""

from __future__ import annotations

from dataclasses import dataclass

from core.config import Settings
from core.llm import LLMGateway
from memory.store import MemoryStore
from tools.artifacts import ArtifactStore
from tools.images import ImageTool
from tools.tts import TTSTool
from tools.video import VideoTool


@dataclass
class Runtime:
    settings: Settings
    llm: LLMGateway
    store: MemoryStore
    artifacts: ArtifactStore
    tts: TTSTool
    images: ImageTool
    video: VideoTool

    async def aclose(self) -> None:
        await self.tts.close()
