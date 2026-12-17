import unittest
from dataclasses import FrozenInstanceError

from common.document import ROOT_ID, Character, Document


class CharacterTests(unittest.TestCase):
    def test_create_character(self):
        character = Character("user:1", "А")

        self.assertEqual(character.id, "user:1")
        self.assertEqual(character.value, "А")
        self.assertTrue(character.visible)

    def test_invalid_id(self):
        for character_id in ("", ROOT_ID, None, 123):
            with self.subTest(character_id=character_id):
                with self.assertRaises(ValueError):
                    Character(character_id, "A")

    def test_invalid_value(self):
        for value in ("", "AB", None, 123):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Character("user:1", value)

    def test_invalid_visibility(self):
        for visible in (None, 0, 1, "True"):
            with self.subTest(visible=visible):
                with self.assertRaises(ValueError):
                    Character("user:1", "A", visible)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.document = Document.from_text("ABC")

    def test_empty_document(self):
        self.assertEqual(Document().to_text(), "")
        self.assertEqual(Document.from_text("").to_snapshot(), [])

    def test_from_text(self):
        document = Document.from_text("АА\n Б")

        self.assertEqual(document.to_text(), "АА\n Б")
        self.assertEqual(
            document.get_characters(),
            [
                Character("initial:1", "А"),
                Character("initial:2", "А"),
                Character("initial:3", "\n"),
                Character("initial:4", " "),
                Character("initial:5", "Б"),
            ],
        )

    def test_duplicate_ids(self):
        characters = [
            Character("user:1", "A"),
            Character("user:1", "B"),
        ]

        with self.assertRaises(ValueError):
            Document(characters)

    def test_insert_at_beginning(self):
        self.document.insert(ROOT_ID, "user:1", "X")

        self.assertEqual(self.document.to_text(), "XABC")

    def test_insert_in_middle(self):
        self.document.insert("initial:1", "user:1", "X")

        self.assertEqual(self.document.to_text(), "AXBC")

    def test_insert_at_end(self):
        self.document.insert("initial:3", "user:1", "X")

        self.assertEqual(self.document.to_text(), "ABCX")

    def test_insert_into_empty_document(self):
        document = Document()
        document.insert(ROOT_ID, "user:1", "X")

        self.assertEqual(document.to_text(), "X")

    def test_insert_after_hidden_character(self):
        self.document.hide("initial:2")
        self.document.insert("initial:2", "user:1", "X")

        self.assertEqual(self.document.to_text(), "AXC")
        self.assertEqual(
            self.document.get_characters()[2],
            Character("user:1", "X"),
        )

    def test_insert_after_same_character(self):
        self.document.insert("initial:1", "user1:1", "X")
        self.document.insert("initial:1", "user2:1", "Y")

        self.assertEqual(self.document.to_text(), "AYXBC")

    def test_insert_duplicate_id(self):
        with self.assertRaises(ValueError):
            self.document.insert(ROOT_ID, "initial:1", "X")

        self.assertEqual(self.document.to_text(), "ABC")

    def test_insert_after_unknown_character(self):
        with self.assertRaises(ValueError):
            self.document.insert("unknown", "user:1", "X")

        self.assertEqual(self.document.to_text(), "ABC")

    def test_hide_character(self):
        self.document.hide("initial:2")

        self.assertEqual(self.document.to_text(), "AC")
        self.assertEqual(
            self.document.get_characters(),
            [
                Character("initial:1", "A"),
                Character("initial:2", "B", False),
                Character("initial:3", "C"),
            ],
        )

    def test_hide_character_twice(self):
        self.document.hide("initial:2")
        snapshot = self.document.to_snapshot()
        self.document.hide("initial:2")

        self.assertEqual(self.document.to_snapshot(), snapshot)

    def test_hide_unknown_character(self):
        with self.assertRaises(ValueError):
            self.document.hide("unknown")

        self.assertEqual(self.document.to_text(), "ABC")

    def test_to_snapshot(self):
        self.document.hide("initial:2")

        self.assertEqual(
            self.document.to_snapshot(),
            [
                {"id": "initial:1", "value": "A", "visible": True},
                {"id": "initial:2", "value": "B", "visible": False},
                {"id": "initial:3", "value": "C", "visible": True},
            ],
        )

    def test_from_snapshot(self):
        self.document.hide("initial:2")
        self.document.insert("initial:2", "user:1", "X")
        snapshot = self.document.to_snapshot()

        restored = Document.from_snapshot(snapshot)

        self.assertEqual(restored.to_snapshot(), snapshot)
        self.assertEqual(restored.to_text(), "AXC")

    def test_get_characters_returns_copy(self):
        characters = self.document.get_characters()
        characters.clear()

        self.assertEqual(self.document.to_text(), "ABC")

    def test_copy(self):
        self.document.hide("initial:2")
        copied = self.document.copy()

        self.assertEqual(copied.to_snapshot(), self.document.to_snapshot())

        copied.hide("initial:1")
        copied.insert(ROOT_ID, "user:1", "X")

        self.assertEqual(copied.to_text(), "XC")
        self.assertEqual(self.document.to_text(), "AC")
