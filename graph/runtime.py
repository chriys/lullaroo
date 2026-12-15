"""Dependencies injected into every graph node (no hidden globals)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from core.config import Settings
from core.keys import UserKeys
from core.llm import LLMGateway
from memory.store import MemoryStore
from tools.artifacts import ArtifactStore
from tools.images import ImageTool
from tools.sfx import SFXTool
from tools.tts import TTSTool
from tools.video import VideoTool


@dataclass
class Runtime:
    settings: Settings
    llm: LLMGateway
    store: MemoryStore
    artifacts: ArtifactStore
    tts: TTSTool
    sfx: SFXTool
    images: ImageTool
    video: VideoTool

    def with_keys(self, keys: UserKeys | None) -> Runtime:
        """A runtime whose provider tools use ``keys`` (shares store and files).

        The caller owns the returned runtime and must ``aclose_keyed()`` it.
        """
        if keys is None:
            return self
        settings = keys.apply(self.settings)
        return replace(
            self,
            settings=settings,
            llm=LLMGateway(settings),
            tts=TTSTool(settings),
            images=ImageTool(settings),
        )

    async def aclose_keyed(self) -> None:
        """Close the clients a ``with_keys`` runtime opened (not shared ones)."""
        await self.tts.close()

    async def aclose(self) -> None:
        await self.tts.close()
        await self.sfx.close()
