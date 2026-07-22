"""Learning package."""

__all__ = ["LearningService"]


def __getattr__(name: str):
    if name == "LearningService":
        from assistant.learning.service import LearningService

        return LearningService
    raise AttributeError(name)
