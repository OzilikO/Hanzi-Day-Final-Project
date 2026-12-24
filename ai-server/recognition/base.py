"""What every object recognition model in HanziDay must provide.

Each model is a subclass of Recognizer. The rest of the server only talks to
this interface, so models can be swapped and compared on the same photos.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from PIL import Image


@dataclass(frozen=True)
class Box:
    """Where an object is in the photo, in pixels from the top-left corner."""

    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Detection:
    """One object a model found: its English label, confidence (0-1) and place."""

    label: str
    score: float
    box: Box | None = None  # None for models that only classify the whole photo


class Recognizer(ABC):
    """An object recognition model."""

    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description

    @abstractmethod
    def detect(self, image: Image.Image) -> list[Detection]:
        """Find the objects in an RGB photo, best first."""

    def info(self) -> dict:
        return {"name": self.name, "description": self.description}
