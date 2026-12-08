"""Explorer identity."""
from src.api import CharacterDefinition


class Character:
    def __init__(self, agent_id: str) -> None:
        data = CharacterDefinition(agent_id)
        self._agent_id = data.agent_id

    @property
    def agent_id(self) -> str:
        return self._agent_id
