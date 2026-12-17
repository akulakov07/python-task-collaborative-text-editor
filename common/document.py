from dataclasses import asdict, dataclass, replace


ROOT_ID = "ROOT"


@dataclass(frozen=True)
class Character:
    id: str
    value: str
    visible: bool = True

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id or self.id == ROOT_ID:
            raise ValueError("Invalid character ID")

        if not isinstance(self.value, str) or len(self.value) != 1:
            raise ValueError("Invalid character value")

        if not isinstance(self.visible, bool):
            raise ValueError("Invalid character visibility")


class Document:
    def __init__(self, characters=()):
        self._characters = list(characters)
        ids = {character.id for character in self._characters}

        if len(ids) != len(self._characters):
            raise ValueError("Duplicate character IDs")

    @classmethod
    def from_text(cls, text):
        characters = [
            Character(f"initial:{index}", value)
            for index, value in enumerate(text, start=1)
        ]
        return cls(characters)

    @classmethod
    def from_snapshot(cls, snapshot):
        characters = [Character(**item) for item in snapshot]
        return cls(characters)

    def insert(self, after_id, character_id, value):
        character = Character(character_id, value)

        if any(item.id == character_id for item in self._characters):
            raise ValueError("Duplicate character ID")

        if after_id == ROOT_ID:
            index = 0
        else:
            index = self._find_index(after_id) + 1

        self._characters.insert(index, character)

    def hide(self, character_id):
        index = self._find_index(character_id)
        character = self._characters[index]
        self._characters[index] = replace(character, visible=False)

    def to_text(self):
        return "".join(
            character.value
            for character in self._characters
            if character.visible
        )

    def to_snapshot(self):
        return [asdict(character) for character in self._characters]

    def get_characters(self):
        return self._characters.copy()

    def copy(self):
        return Document(self._characters)

    def _find_index(self, character_id):
        for index, character in enumerate(self._characters):
            if character.id == character_id:
                return index

        raise ValueError("Character not found")
